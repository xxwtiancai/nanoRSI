"""Objective scoring: the only numbers in the loop, and they come from tests, not from
a model's opinion.

The evaluator is a workspace command (NANORSI_EVAL_REQUEST json → NANORSI_EVAL_RESULT
json {n_passed, n_criteria, all_pass}); for a real benchmark it is the benchmark's own
verifier. A command runner may fuse the run and its verification and leave the result
as `score.json` in the rollout directory. Train and val may be scored freely. The test
split is scored only after a freeze and only once per label and task, and nothing in
the loop reads it to decide anything. A missing or malformed result is ungraded, never
zero — and so is a rollout the model endpoint failed to complete: an outage of the
endpoint is not a score for the harness that was running."""
from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

from .agent import MODEL_FAILED


class EvalError(RuntimeError):
    pass


def parse_score(data: object) -> dict | None:
    """{n_passed, n_criteria, all_pass} with criteria > 0 and 0 <= passed <= criteria, else None."""
    if not isinstance(data, dict):
        return None
    passed, criteria = data.get("n_passed"), data.get("n_criteria")
    if (isinstance(passed, bool) or not isinstance(passed, int)
            or isinstance(criteria, bool) or not isinstance(criteria, int)
            or criteria <= 0 or passed < 0 or passed > criteria):
        return None
    all_pass = data.get("all_pass", passed == criteria)
    if not isinstance(all_pass, bool):
        return None
    return {"n_passed": passed, "n_criteria": criteria, "all_pass": all_pass}


def passed(rows: list[dict]) -> float:
    """Sum of rewards over graded rows: passed criteria divided by criteria of each task."""
    return sum(row["reward"] for row in rows if row["graded"])


def evaluate(session, tasks: list[dict], tree: dict, label: str, split: str) -> list[dict]:
    """Roll out and score every task under `tree` as `label`, in task order. Rows already in the ledger
    under this label are reused (a resumed run never redoes finished work); the test split is scored once."""
    done = {row["task"]: row for row in session.ledger.events()
            if row.get("event") == "scored" and row.get("label") == label and row.get("split") == split}
    if split == "test":
        if not session.ledger.frozen():
            raise EvalError("the test split is scored only after `nanorsi freeze`")
        if done:
            raise EvalError(f"{label!r} is already scored on the test split; it is scored once")
    pending = [task for task in tasks if task["task_id"] not in done]
    fresh = {row["task"]: row for row in session.map(lambda task: _one(session, task, tree, label, split), pending)}
    return [done.get(task["task_id"]) or fresh[task["task_id"]] for task in tasks]


def _one(session, task: dict, tree: dict, label: str, split: str) -> dict:
    started = time.monotonic()
    run_dir = session.workspace / ".nanorsi" / "runs" / label / task["task_id"].replace("/", "__")
    rollout = session.rollout(task, tree, label, run_dir)
    score = None if rollout.error.startswith(MODEL_FAILED) else _score(session.config, session.workspace, task, label, split, run_dir)
    row = {"task": task["task_id"], "label": label, "split": split, "rollout": rollout.record(), "score": score,
           "graded": score is not None, "reward": (score["n_passed"] / score["n_criteria"]) if score else None,
           "seconds": round(time.monotonic() - started, 1)}
    session._record("scored", **row)
    return row


def _score(config, workspace, task, label, split, run_dir: Path) -> dict | None:
    result_path = run_dir / "score.json"
    if result_path.is_file():  # a fused runner already verified the run
        return _read(result_path)
    if not config.eval_command:
        return None  # a fused runner left no score: this rollout is ungraded (config.py keeps the agent runner gradable)
    request = run_dir / "eval-request.json"
    request.write_text(json.dumps({"task": task, "label": label, "split": split, "run_dir": str(run_dir),
                                   "sandbox_dir": str(run_dir / "sandbox"), "harness_dir": str(run_dir / "harness")},
                                  ensure_ascii=False, indent=1), encoding="utf-8")
    env = {**os.environ, "NANORSI_EVAL_REQUEST": str(request), "NANORSI_EVAL_RESULT": str(result_path)}
    try:
        proc = subprocess.run(config.eval_command, cwd=str(workspace), env=env, capture_output=True, text=True,
                              timeout=config.runner.timeout_s)
        (run_dir / "eval.log").write_text(proc.stdout[-20000:] + "\n--stderr--\n" + proc.stderr[-20000:], encoding="utf-8")
        return _read(result_path)
    except (subprocess.TimeoutExpired, OSError, ValueError):
        return None


def _read(result_path: Path) -> dict | None:
    try:
        return parse_score(json.loads(result_path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None
