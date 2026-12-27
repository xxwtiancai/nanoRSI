"""Append-only, hash-chained run ledger: every reservation, trial, search-role call,
edit verdict and round is an event; nothing is ever rewritten."""
from __future__ import annotations

import json
import threading
import time
from hashlib import sha256
from pathlib import Path


class LedgerError(RuntimeError):
    pass


def _digest(previous: str, payload: dict) -> str:
    body = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return sha256((previous + body).encode("utf-8")).hexdigest()


class Ledger:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._tail = None  # (next seq, previous digest); the file is read in full only once per process
        self._lock = threading.Lock()  # concurrent rollouts append from several threads; the chain must stay serial

    def _last(self) -> tuple[int, str]:
        if self._tail is None:
            rows = self.events()
            self._tail = (len(rows), rows[-1]["digest"]) if rows else (0, "")
        return self._tail

    def events(self) -> list[dict]:
        if not self.path.is_file():
            return []
        rows = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
        return rows

    def append(self, event: str, **fields) -> dict:
        reserved = {"seq", "ts", "event", "digest"} & set(fields)
        if reserved:
            raise LedgerError(f"ledger field(s) reserved for the chain: {sorted(reserved)}")
        with self._lock:
            seq, previous = self._last()
            payload = {"seq": seq, "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": event, **fields}
            record = {**payload, "digest": _digest(previous, payload)}
            with self.path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
            self._tail = (seq + 1, record["digest"])
        return record

    def verify(self) -> int:
        previous = ""
        for index, row in enumerate(self.events()):
            digest = row.pop("digest", None)
            if row.get("seq") != index or digest != _digest(previous, row):
                raise LedgerError(f"ledger broken at seq {index}")
            previous = digest
        return index + 1 if self.path.is_file() and self.events() else 0

    def count(self, event: str, **match) -> int:
        return sum(1 for row in self.events() if row.get("event") == event
                   and all(row.get(key) == value for key, value in match.items()))

    def usage(self, rows: list[dict] | None = None) -> dict:
        """Counts are by *initiation* (reserved events), so concurrent charges cannot both pass a limit."""
        totals = {"search_calls": 0, "rollouts": 0, "input_tokens": 0, "output_tokens": 0}
        for row in (self.events() if rows is None else rows):
            use = row.get("usage") or (row.get("rollout") or {}).get("usage") or {}  # a search call's, or a trial's
            totals["input_tokens"] += int(use.get("input_tokens") or 0)
            totals["output_tokens"] += int(use.get("output_tokens") or 0)
            if row.get("event") == "reserved":
                if row.get("kind") == "rollout":
                    totals["rollouts"] += 1
                else:
                    totals["search_calls"] += 1
        return totals

    def frozen(self) -> bool:
        return self.count("freeze") > 0
