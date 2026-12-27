"""Workspace evaluator: runs the task's own check script against the rollout's sandbox.

Protocol: NANORSI_EVAL_REQUEST (json: task, run_dir, sandbox_dir) -> NANORSI_EVAL_RESULT
(json: n_passed, n_criteria, all_pass). A check that produces no verdict leaves the task
ungraded — never zero."""
import json
import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    request = json.loads(Path(os.environ["NANORSI_EVAL_REQUEST"]).read_text(encoding="utf-8"))
    check = Path("tasks") / request["task"]["task_id"] / "check.py"
    result = Path(os.environ["NANORSI_EVAL_RESULT"])
    try:
        proc = subprocess.run([sys.executable, str(check), request["sandbox_dir"]], capture_output=True, check=False,
                              text=True, timeout=120)
        checks = json.loads(proc.stdout.strip().splitlines()[-1])["checks"] if proc.stdout.strip() else []
    except (OSError, subprocess.TimeoutExpired, ValueError, IndexError, KeyError):
        checks = []
    if not checks:
        result.write_text(json.dumps({"error": "the check script produced no verdict"}), encoding="utf-8")
        return 0
    passed = sum(1 for _name, ok in checks if ok)
    result.write_text(json.dumps({"n_passed": passed, "n_criteria": len(checks), "all_pass": passed == len(checks),
                                  "checks": checks}), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
