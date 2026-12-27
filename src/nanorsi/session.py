"""Reserve one unit before dispatching a rollout or a search role. Only the reservation serializes."""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import analyze, runner
from .ledger import Ledger
from .model import BudgetExhausted, ModelError, SearchFailed
from .runner import Rollout


class Session:
    """One workspace's ledger, model and budget, shared by everything that spends either."""

    def __init__(self, config, model, workspace: Path):
        self.config, self.model, self.workspace = config, model, Path(workspace)
        self._budget_lock = threading.Lock()
        self.ledger = Ledger(self.workspace / ".nanorsi" / "ledger.jsonl")
        self.task_ids: list[str] = []  # the evolve set: the critic refuses a proposal that names one of its tasks
        self.brief = analyze.briefs(self.workspace / config.briefs)

    def state(self, *parts: str) -> Path:
        return self.workspace.joinpath(".nanorsi", *parts)

    def _reserve(self, kind: str, **fields) -> None:
        with self._budget_lock:
            self._charge(kind)
            self._record("reserved", kind=kind, **fields)

    def _charge(self, kind: str) -> None:
        rows = self.ledger.events()
        use = self.ledger.usage(rows)
        limit = {"rollout": self.config.budget.max_rollouts, "call": self.config.budget.max_calls}[kind]
        used = use["rollouts"] if kind == "rollout" else use["search_calls"]
        if used >= limit:
            raise BudgetExhausted(f"the {kind} budget is spent: {used} of {limit}")
        seconds = self.config.budget.max_seconds
        if seconds and rows:
            started = time.mktime(time.strptime(rows[0]["ts"], "%Y-%m-%dT%H:%M:%S"))
            if time.time() - started > seconds:
                raise BudgetExhausted(f"the time budget is spent: more than {seconds} s since the first ledger event")

    def _record(self, event: str, **fields) -> dict:
        return self.ledger.append(event, **fields)

    def rollout(self, task: dict, tree: dict, job: str, run_dir: Path) -> Rollout:
        self._reserve("rollout", job=job, task=task["task_id"])
        return runner.run(self.config, self.model, self.workspace, task, tree, job, run_dir)

    def search(self, role: str, work, **fields):
        """One search-role invocation under the call budget; what it spent is recorded however it ended."""
        self._reserve("call", role=role)
        usage, error = {}, ""
        try:
            result = work()
            usage = result[1] if isinstance(result, tuple) and len(result) > 1 else {}
            return result
        except ModelError as failure:
            error = str(failure)
            raise SearchFailed(f"the {role} could not finish: {failure}") from failure
        finally:
            self._record("search", role=role, usage=usage, error=error, **fields)

    def map(self, work, items: list) -> list:
        if self.config.runner.workers <= 1 or len(items) <= 1:
            return [work(item) for item in items]
        with ThreadPoolExecutor(self.config.runner.workers) as pool:
            return list(pool.map(work, items))
