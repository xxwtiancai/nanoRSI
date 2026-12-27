"""Grade Harbor jobs of the reference agent — Harbor's own Terminus-2, unchanged — the way the
nanoRSI runner grades its own trials.

    python terminus2_grade.py <job dir> [<job dir> ...] --split split.json --only test --out terminus2-test.json

A trial that passed is graded whatever else its logs say: its tests ran to the end. A trial that did
not pass is graded only when all four hold: the task's verifier produced a reward; the verifier
itself could run (its own bootstrap did not fail); the host did not go to sleep while the agent
worked; and the agent did not end in a model-endpoint error — an endpoint that refused the request
is not a score for the agent that was asking. An agent that used its whole time budget is graded,
on the state of the container at the deadline. Jobs are read in the order given and the first
graded trial of a task stands: nothing is drawn again for a better result. With `--split` and `--only`,
the tasks kept are those of that split (a job may carry tasks of another split). Standard library only."""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNNER = HERE.parents[1] / "benchmarks" / "terminal_bench" / "runner.py"
ENDPOINT_ERRORS = ("RateLimitError", "InternalServerError", "APIConnectionError", "AuthenticationError",
                   "ServiceUnavailableError", "APITimeoutError", "Connection error")


def runner():
    spec = importlib.util.spec_from_file_location("tb_runner", RUNNER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def grade(jobs: list[Path], runner_module) -> dict:
    graded: dict[str, dict] = {}
    for job in jobs:
        for path in sorted(job.glob("*/*/result.json")):  # <job>/<job-name>/<task>__<id>/result.json
            result = json.loads(path.read_text(encoding="utf-8"))
            task = result["task_name"]
            if task in graded and graded[task]["reward"] is not None:
                continue
            exception = result.get("exception_info") or {}
            reward = ((result.get("verifier_result") or {}).get("rewards") or {}).get("reward")
            infra = runner_module.infra_failure(path.parent)
            endpoint = exception.get("exception_type") in ENDPOINT_ERRORS or "Connection error" in (exception.get("exception_message") or "")
            if reward is not None and (reward >= 1.0 or (not infra and not endpoint)):
                graded[task] = {"reward": reward}
            else:
                graded[task] = {"reward": None, "reason": infra or " ".join(
                    part for part in (exception.get("exception_type"), (exception.get("exception_message") or "")[:90]) if part)
                    or "verifier produced no reward"}
    return graded


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("jobs", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--split", type=Path, help="the split file; with --only, keep only that split's tasks")
    parser.add_argument("--only", choices=["test", "holdout"])
    args = parser.parse_args()
    graded = grade(args.jobs, runner())
    if args.split and args.only:
        names = {f"terminal-bench/{task}" for task in json.loads(args.split.read_text(encoding="utf-8"))["splits"][args.only]}
        graded = {task: row for task, row in graded.items() if task in names}
    args.out.write_text(json.dumps(dict(sorted(graded.items())), indent=1) + "\n", encoding="utf-8")
    for task, row in graded.items():
        print(f"{task}: {'reward ' + str(row['reward']) if row['reward'] is not None else 'ungraded — ' + row['reason']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
