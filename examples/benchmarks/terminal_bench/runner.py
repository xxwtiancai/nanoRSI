"""nanoRSI command runner for Terminal-Bench.

Protocol: NANORSI_REQUEST {task, harness_dir, output_dir, label} -> one Harbor trial of
`NanoAgent` on that task under that harness -> NANORSI_RESULT, plus `score.json` fused
from Harbor's own verifier. Run and scoring cannot be split here: the tests must execute
in the container the agent just used. A trial whose verifier could not run for
infrastructure reasons is left ungraded — it is never scored zero.

The workspace is the current directory (nanoRSI runs the command there)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[2] / "src"  # the nanorsi package, for the Harbor process
RESULT_FILE = "nano-result.json"
INFRA_MARKERS = (
    "failed to download https://github.com/astral-sh/uv",
    "failed to download https://astral.sh/uv",
    "uvx: command not found",
    "/root/.local/bin/env: No such file or directory",
    "Could not get lock /var/lib/dpkg",
    "Temporary failure resolving",
)


def _trial_root(jobs: Path) -> Path | None:
    results = sorted(jobs.glob("*/*/result.json"))  # <jobs>/trial/<task>__<id>/result.json
    return results[0].parent if results else None


def _infra_failure(trial: Path) -> str:
    for name in ("verifier/test-stdout.txt", "agent/oracle.txt"):
        path = trial / name
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace")
            hit = next((marker for marker in INFRA_MARKERS if marker in text), "")
            if hit:
                return hit
    return ""


def _collect(run_dir: Path, jobs: Path, seconds: float) -> int:
    trial = _trial_root(jobs)
    if trial is None:
        _write(run_dir, result={"ok": False, "finished": False, "trajectory": "", "usage": {}, "error": "harbor produced no trial"})
        return 0
    result = json.loads((trial / "result.json").read_text(encoding="utf-8"))
    own = trial / "agent" / RESULT_FILE
    own = json.loads(own.read_text(encoding="utf-8")) if own.is_file() else {}
    trajectory = trial / "agent" / "trajectory.md"
    exception = result.get("exception_info") or {}
    error = " ".join(part for part in (own.get("error"), exception.get("exception_message")) if part)
    infra = _infra_failure(trial)
    reward = ((result.get("verifier_result") or {}).get("rewards") or {}).get("reward")
    _write(run_dir, result={"ok": not error and not exception, "finished": bool(own.get("finished")),
                            "trajectory": trajectory.read_text(encoding="utf-8", errors="replace") if trajectory.is_file() else "",
                            "usage": own.get("usage") or {}, "error": error[:400], "steps": int(own.get("steps") or 0),
                            "seconds": round(seconds, 1)})
    if reward is not None and not infra:
        _write(run_dir, score={"n_passed": int(reward >= 1.0), "n_criteria": 1, "all_pass": reward >= 1.0, "reward": reward})
    elif infra:
        (run_dir / "infra-failure.txt").write_text(infra, encoding="utf-8")
    return 0


def _write(run_dir: Path, result: dict | None = None, score: dict | None = None) -> None:
    if result is not None:
        (run_dir / "result.json").write_text(json.dumps(result), encoding="utf-8")
    if score is not None:
        (run_dir / "score.json").write_text(json.dumps(score), encoding="utf-8")


def main() -> int:
    request = json.loads(Path(os.environ["NANORSI_REQUEST"]).read_text(encoding="utf-8"))
    run_dir, task = Path(request["output_dir"]), request["task"]
    extra = task["extra"]
    budget = int(extra["agent_timeout_s"])
    env = {**os.environ, "PYTHONPATH": f"{HERE}{os.pathsep}{SOURCE}", "NANORSI_HARNESS_DIR": str(request["harness_dir"]),
           "NANORSI_WORKSPACE": str(Path.cwd()), "NANORSI_TASK_DIR": extra["task_dir"],
           "NANORSI_AGENT_TIMEOUT": str(budget - 30), "HARBOR_TELEMETRY": "off"}
    command = [os.environ.get("NANORSI_HARBOR", "harbor"), "run", "-p", extra["task_dir"], "-a", "harbor_agent:NanoAgent",
               "-c", str(Path.cwd() / "harbor_config.yaml"), "-o", str(run_dir / "harbor"), "--job-name", "trial", "-n", "1"]
    started = time.monotonic()
    try:
        proc = subprocess.run(command, cwd=str(HERE), env=env, capture_output=True, text=True, timeout=budget + 2400)
        (run_dir / "harbor.log").write_text(proc.stdout[-20000:] + "\n--stderr--\n" + proc.stderr[-20000:], encoding="utf-8")
    except subprocess.TimeoutExpired as failure:
        (run_dir / "harbor.log").write_text(str(failure)[:4000], encoding="utf-8")
        _write(run_dir, result={"ok": False, "finished": False, "trajectory": "", "usage": {}, "error": "harbor timed out"})
        return 0
    return _collect(run_dir, run_dir / "harbor", time.monotonic() - started)


if __name__ == "__main__":
    sys.exit(main())
