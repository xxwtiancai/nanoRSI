"""The loop: evidence → diagnosis → children → objective validation → keep the best.

One harness per generation serves the whole task set. Each generation runs the parent
on the train split, has the improver diagnose the failures and prescribe children,
then scores the parent and every valid child on the val split in the same session. A
child is adopted only if it passes strictly more val tasks than its parent on the
tasks graded for both; otherwise the generation stalls and the parent stands. In
`recursive` mode the improver also rewrites itself from the generation record; in
`iterative` mode it never changes, which is the control that measures what the
recursion adds. Every rollout, score, improver call and decision is a ledger event."""
from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

from . import harness, improve, runner, scoring
from .model import ModelError
from .tasks import by_split

ARCHIVE = ".nanorsi/archive"
TRANSCRIPTS = ".nanorsi/improver"  # what each improver call read and answered


class BudgetExhausted(RuntimeError):
    pass


class Session:
    """One workspace run: shared budget, ledger and worker pool."""

    def __init__(self, config, model, workspace: Path, ledger):
        self.config, self.model, self.workspace, self.ledger = config, model, Path(workspace), ledger
        self.task_ids: list[str] = []
        self.started = time.monotonic()
        self._lock = threading.Lock()  # ledger appends and budget checks are atomic; rollouts run outside it

    def _charge(self, kind: str):
        """Reserve budget atomically: with concurrent rollouts, reservations are what the limit bounds."""
        with self._lock:
            used = self.ledger.usage()
            spent = used["rollouts"] if kind == "rollout" else used["improver_calls"]
            limit = self.config.budget.max_rollouts if kind == "rollout" else self.config.budget.max_improver_calls
            seconds = self.config.budget.max_seconds
            if spent >= limit or (seconds and time.monotonic() - self.started > seconds):
                self.ledger.append("budget_exhausted", kind=kind, used=used)
                raise BudgetExhausted(f"{kind} budget {limit} reached" if spent >= limit else f"time budget {seconds}s reached")
            self.ledger.append("reserved", kind=kind)

    def _record(self, event, **fields):
        with self._lock:
            return self.ledger.append(event, **fields)

    def rollout(self, task, tree, label, run_dir) -> runner.Rollout:
        self._charge("rollout")
        result = runner.run(self.config, self.model, self.workspace, task, tree, label, run_dir)
        self._record("rollout", **result.record())
        return result

    def improver(self, name: str, call, **fields) -> tuple:
        """One improver call under budget: (result, error). A failed call is ledgered, never raised.
        `call(transcript_path)` receives the file its whole exchange is filed in."""
        self._charge("improver")
        transcript = self.workspace / TRANSCRIPTS / f"{self.ledger.usage()['improver_calls']:03d}-{name}.md"
        result, usage, error = None, {}, ""
        try:
            result, usage = call(transcript)
        except (ModelError, harness.HarnessError, ValueError, KeyError, TypeError) as failure:
            error = f"{type(failure).__name__}: {failure}"[:400]
        self._record("improver", name=name, usage=usage, error=error,
                     transcript=str(transcript.relative_to(self.workspace)), **fields)
        return result, error

    def map(self, fn, items):
        """Run independent rollouts concurrently, results in input order."""
        workers = min(self.config.runner.workers, len(items))
        if workers <= 1:
            return [fn(item) for item in items]
        with ThreadPoolExecutor(max_workers=workers) as pool:
            return list(pool.map(fn, items))

    def evaluate(self, tasks: list[dict], tree: dict, label: str, split: str) -> list[dict]:
        return scoring.evaluate(self, tasks, tree, label, split)


def standing(session: Session, seed: dict) -> tuple[str, dict]:
    """The harness that stands now: the seed, or the last accepted child."""
    return _parent(session, _history(session.ledger), seed)


def evolve(session: Session, tasks: list[dict], seed: dict, notify=None) -> dict:
    """Advance the workspace through its generations. Resumable: finished work is never redone."""
    config = session.config
    session.task_ids = [task["task_id"] for task in tasks]
    history = _history(session.ledger)
    parent_label, parent = standing(session, seed)
    if not session.ledger.count("scored", label="seed/val", split="val"):
        session.evaluate(by_split(tasks, "val"), parent, "seed/val", "val")
    for generation in range(len(history) + 1, config.experiment.generations + 1):
        record = _generation(session, tasks, parent, parent_label, generation, history)
        tree = record.pop("tree")
        history.append(record)
        if notify:
            notify(record)
        if record["decision"] == "accept":
            parent_label, parent = record["chosen"], tree
    return {"final_label": parent_label, "final": parent, "generations": history}


def _generation(session: Session, tasks: list[dict], parent: dict, parent_label: str, generation: int, history: list) -> dict:
    # A generation interrupted and resumed gets a new attempt prefix, so a re-prescribed child never
    # inherits the scored rows of the child it replaces. Evidence and parent labels are tied to the
    # parent's tree and are safely reused.
    attempt = session.ledger.count("generation_started", generation=generation) + 1
    session.ledger.append("generation_started", generation=generation, attempt=attempt, parent=parent_label)
    prefix = f"g{generation}" if attempt == 1 else f"g{generation}/a{attempt}"
    train, val = by_split(tasks, "train"), by_split(tasks, "val")
    evidence = session.evaluate(train, parent, f"g{generation}/evidence", "train") + _val_rows(session, parent_label)
    families, diagnose_error = improve.diagnose(session, parent, evidence)
    prescriber, self_record = parent, None
    if session.config.experiment.mode == "recursive" and history:
        self_record, _error = improve.self_edit(session, parent, history)
        prescriber = self_record["tree"] if self_record else parent
    children = _children(session, prescriber, families or [], history, prefix)
    valid = [child for child in children if not child["error"]]
    rows = {child["index"]: session.evaluate(val, child["tree"], f"{prefix}/c{child['index']}", "val") for child in valid}
    own = session.evaluate(val, parent, f"g{generation}/parent", "val") if valid else []  # nothing to compare against
    for child in valid:
        child["val_passed"], child["parent_passed"], child["graded_n"] = _compare(own, rows[child["index"]])
        child["adopted"] = child["val_passed"] > child["parent_passed"]
    record = {"generation": generation, "mode": session.config.experiment.mode, "parent": parent_label,
              "families": [family["name"] for family in families or []], "diagnose_error": diagnose_error,
              "self_edit": {key: self_record[key] for key in ("files", "rationale")} if self_record else None,
              "children": [{key: value for key, value in child.items() if key != "tree"} for child in children],
              "decision": "stall", "chosen": None, "tree": parent}
    best = max(valid, key=lambda child: child["val_passed"] - child["parent_passed"], default=None)
    if best is not None and best["adopted"]:
        record.update(decision="accept", chosen=f"{prefix}/c{best['index']}", tree=best["tree"])
    session.ledger.append("generation", **{key: value for key, value in record.items() if key != "tree"})
    return record


def _val_rows(session: Session, parent_label: str) -> list[dict]:
    """The parent's own validation rollouts, already paid for. A small train split can be all passes while
    validation still fails; those failures are evidence too. Test rollouts never are."""
    label = "seed/val" if parent_label == "seed" else parent_label
    return [{**row} for row in session.ledger.events()
            if row.get("event") == "scored" and row.get("split") == "val" and row.get("label") == label]


def _children(session: Session, tree: dict, families: list[dict], history: list, prefix: str) -> list[dict]:
    """One prescription per failure family; an invalid one is kept in the record and never evaluated."""
    children = []
    for index, family in enumerate(families[:session.config.experiment.children], 1):
        child, error = improve.prescribe(session, tree, family, history)
        row = {"index": index, "error": error}
        if child:
            row.update({key: child[key] for key in ("family", "hypothesis", "expected", "files", "usage")})
            row["tree"] = child["tree"]
            harness.write_tree(child["tree"], session.workspace / ARCHIVE / prefix / f"c{index}")
        children.append(row)
    return children


def _compare(parent_rows: list[dict], child_rows: list[dict]) -> tuple[float, float, int]:
    """(child passed, parent passed, graded n) over the tasks graded for both in the same session."""
    parent_by_task = {row["task"]: row for row in parent_rows if row["graded"]}
    common = [row for row in child_rows if row["graded"] and row["task"] in parent_by_task]
    return (sum(row["reward"] for row in common),
            sum(parent_by_task[row["task"]]["reward"] for row in common), len(common))


def _history(ledger) -> list[dict]:
    return [{**row} for row in ledger.events() if row.get("event") == "generation"]


def _parent(session: Session, history: list[dict], seed: dict) -> tuple[str, dict]:
    """The standing harness: the seed, or the last accepted child restored from the archive."""
    accepted = [row for row in history if row.get("decision") == "accept"]
    if not accepted:
        return "seed", seed
    generation, child = accepted[-1]["chosen"].split("/", 1)
    return accepted[-1]["chosen"], harness.read_tree(session.workspace / ARCHIVE / generation / child)


def tree_digest(tree: dict) -> str:
    return sha256(json.dumps(tree, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]
