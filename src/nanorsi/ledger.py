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
        self._tail: tuple[int, str] | None = None  # next seq and previous digest for this writer
        self._lock = threading.Lock()  # concurrent rollouts append from several threads; the chain must stay serial

    def events(self) -> list[dict]:
        if not self.path.is_file():
            return []
        lines = self.path.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines if line.strip()]

    def append(self, event: str, **fields) -> dict:
        reserved = {"seq", "ts", "event", "digest"} & set(fields)
        if reserved:
            raise LedgerError(f"ledger field(s) reserved for the chain: {sorted(reserved)}")
        with self._lock:
            if self._tail is None:
                rows = self.events()
                self._tail = (len(rows), rows[-1]["digest"] if rows else "")
            seq, previous = self._tail
            payload = {"seq": seq, "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": event, **fields}
            record = {**payload, "digest": _digest(previous, payload)}
            with self.path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
            self._tail = (seq + 1, record["digest"])
        return record

    def verify(self, rows: list[dict] | None = None) -> int:
        rows = self.events() if rows is None else rows
        expected = ""
        for index, row in enumerate(rows):
            expected = _digest(expected, {k: v for k, v in row.items() if k != "digest"})
            if row.get("seq") != index or row.get("digest") != expected:
                raise LedgerError(f"ledger broken at seq {index}")
        return len(rows)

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
                counter = "rollouts" if row.get("kind") == "rollout" else "search_calls"
                totals[counter] += 1
        return totals

    def frozen(self) -> bool:
        return self.count("freeze") > 0
