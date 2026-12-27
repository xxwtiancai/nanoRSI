"""Measure each task k times. Retry missing verdicts and exclude them from the score."""
from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

from .runner import CRASHED, MODEL_FAILED


class EvalError(RuntimeError):
    pass

@dataclass
class TaskResult:
    rewards: list[float] = field(default_factory=list)  # graded trials, in trial order
    tokens: list[float] = field(default_factory=list)   # policy tokens of each graded trial
    missing: int = 0                                    # trials with no verdict: an infrastructure fault, not a score

@dataclass
class EvalResult:
    job: str
    harness: str
    k: int
    split: str
    per_task: dict[str, TaskResult]

    @property
    def n_expected(self) -> int:
        return self.k * len(self.per_task)

    @property
    def missing(self) -> int:
        return sum(result.missing for result in self.per_task.values())

    @property
    def S(self) -> float:
        """Mean reward over graded trials (the paper's estimate, with missing trials left out)."""
        rewards = [reward for result in self.per_task.values() for reward in result.rewards]
        return sum(rewards) / len(rewards) if rewards else 0.0

    @property
    def C(self) -> float:
        """Mean policy tokens over graded trials."""
        tokens = [token for result in self.per_task.values() for token in result.tokens]
        return sum(tokens) / len(tokens) if tokens and all(tokens) else 0.0

    def invalid(self, max_missing_frac: float) -> bool:
        return self.missing == self.n_expected or self.missing > max_missing_frac * self.n_expected

    def to_json(self) -> dict:
        return {"job": self.job, "harness": self.harness, "k": self.k, "split": self.split,
                "per_task": {name: {"rewards": r.rewards, "tokens": r.tokens, "missing": r.missing}
                             for name, r in self.per_task.items()}}

    @classmethod
    def from_json(cls, data: dict) -> EvalResult:
        return cls(data["job"], data["harness"], int(data["k"]), data["split"],
                   {name: TaskResult(list(r["rewards"]), list(r["tokens"]), int(r["missing"]))
                    for name, r in data["per_task"].items()})

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_json(), indent=1), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> EvalResult:
        return cls.from_json(json.loads(Path(path).read_text(encoding="utf-8")))

def relative_cost_change(cost: float, base: float) -> float:
    return (cost - base) / base if base and cost else 0.0  # missing token usage cannot earn a saving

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
    return {"n_passed": passed, "n_criteria": criteria, "all_pass": all_pass} if isinstance(all_pass, bool) else None

def trials(session, job: str, split: str) -> dict[tuple[str, int], dict]:
    """Latest attempt per trial, including retries, in the ledger."""
    return {(row["task"], row["trial"]): row for row in session.ledger.events()
            if row.get("event") == "scored" and row.get("job") == job and row.get("split") == split}

def evaluate(session, tree: dict[str, str], label: str, tasks: dict[str, dict], ids: list[str], k: int,
             job: str, split: str, retries: int = 1) -> EvalResult:
    """k trials per task under one harness tree, in parallel. A graded trial already in the ledger
    under this job and split is reused — a resumed run never redoes finished work — and one that
    got no verdict is run again, up to `retries` times. `job` names the measurement, `label` the
    harness tree that was measured."""
    if split != "train" and not session.ledger.frozen():
        raise EvalError(f"the {split} split is scored only after `nanorsi freeze`")
    if split != "train" and session.ledger.count("eval", job=job, split=split):
        raise EvalError(f"{job!r} is already scored on the {split} split; it is scored once")
    done = trials(session, job, split)
    ran = False
    for _attempt in range(retries + 1):
        pending = [(task_id, trial) for task_id in ids for trial in range(k)
                   if not (task_id, trial) in done or not done[(task_id, trial)].get("graded")]
        if not pending:
            break
        ran = True
        done.update({(row["task"], row["trial"]): row for row in session.map(
            lambda pair: _trial(session, tree, label, tasks[pair[0]], pair[1], job, split), pending)})
    result = collect(job, label, k, split, list(done.values()))
    if split != "train" and result.invalid(session.config.evolve.max_missing_frac):
        raise EvalError(f"{label} on {split}: {result.missing}/{result.n_expected} ungraded. "
                        "Check the evaluator and model, then resume to retry only missing trials.")
    if ran or not session.ledger.count("eval", job=job, split=split):
        session._record("eval", job=job, harness=label, split=split, S=round(result.S, 6), C=round(result.C, 1),
                        expected=result.n_expected, missing=result.missing, tasks=len(ids), k=k)
    result.save(path_of(session.workspace, job, split))
    return result

def path_of(workspace: Path, job: str, split: str) -> Path:
    return Path(workspace) / ".nanorsi" / "evals" / f"{job}.{split}.json"

def _trial(session, tree, label, task, trial, job, split) -> dict:
    task_id = task["task_id"]
    # A retry or resumed trial must never reuse an earlier attempt's sandbox or score.
    run_dir = session.state("evals", job, f"{task_id.replace('/', '__')}#{trial}-{uuid4().hex}")
    rollout = session.rollout(task, tree, job, run_dir)
    ungraded = rollout.infra_failure or rollout.error.startswith(MODEL_FAILED)
    score = None if ungraded else _score(session, task, job, split, run_dir, rollout.error)
    row = {"job": job, "harness": label, "task": task_id, "trial": trial, "split": split, "rollout": rollout.record(),
           "score": score, "graded": score is not None,
           "reward": (score["n_passed"] / score["n_criteria"]) if score else None}
    session._record("scored", **row)
    return row

def _score(session, task, job, split, run_dir: Path, error: str) -> dict | None:
    if error.startswith(CRASHED):
        return {"n_passed": 0, "n_criteria": 1, "all_pass": False}  # the candidate's own code failed: nothing to verify
    result_path = run_dir / "score.json"
    config = session.config
    if config.runner.kind == "command" and result_path.is_file():
        return _read(result_path)
    if not config.eval_command:
        return None  # a fused runner left no score: this trial is ungraded
    request = run_dir / "eval-request.json"
    request.write_text(json.dumps({"task": task, "label": job, "split": split, "run_dir": str(run_dir),
                                   "sandbox_dir": str(run_dir / "sandbox"), "harness_dir": str(run_dir / "harness")},
                                  ensure_ascii=False, indent=1), encoding="utf-8")
    env = {**os.environ, "NANORSI_EVAL_REQUEST": str(request), "NANORSI_EVAL_RESULT": str(result_path)}
    try:
        result_path.unlink(missing_ok=True)  # only a verifier verdict counts for the local agent
        proc = subprocess.run(config.eval_command, cwd=str(session.workspace), env=env, capture_output=True,
                              check=False, text=True, timeout=config.runner.timeout_s)
        (run_dir / "eval.log").write_text(proc.stdout[-20000:] + "\n--stderr--\n" + proc.stderr[-20000:], encoding="utf-8")
        return _read(result_path)
    except (subprocess.TimeoutExpired, OSError, ValueError):
        return None

def _read(result_path: Path) -> dict | None:
    try:
        return parse_score(json.loads(result_path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None

def collect(job: str, label: str, k: int, split: str, rows: list[dict]) -> EvalResult:
    per_task: dict[str, TaskResult] = {}
    for row in sorted(rows, key=lambda row: (row["task"], row["trial"])):
        result = per_task.setdefault(row["task"], TaskResult())
        if row.get("graded"):
            usage = (row.get("rollout") or {}).get("usage") or {}
            result.rewards.append(row["reward"])
            result.tokens.append(int(usage.get("input_tokens") or 0) + int(usage.get("output_tokens") or 0))
        else:
            result.missing += 1
    return EvalResult(job, label, k, split, per_task)
