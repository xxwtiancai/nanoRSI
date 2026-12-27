"""nanoRSI command runner for Terminal-Bench.

Protocol: NANORSI_REQUEST {task, harness_dir, output_dir, label} -> one Harbor trial of
`NanoAgent` on that task under that harness -> NANORSI_RESULT, plus `score.json` fused
from Harbor's own verifier. Run and scoring cannot be split here: the tests must execute
in the container the agent just used. A trial whose verifier could not run for
infrastructure reasons, whose tests could not fetch a package they needed, or whose host
went to sleep while the agent worked, is left ungraded — it is never scored zero — and
gets one fresh trial. A graded trial is never
repeated, so the retry cannot shop for a better result. A trial that passed is graded
whatever else its logs say: its tests ran to the end.

The workspace is the current directory (nanoRSI runs the command there)."""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[2] / "src"  # the nanorsi package, for the Harbor process
RESULT_FILE = "nano-result.json"
ATTEMPTS = 2
HOST_SLEPT = "host slept during the trial"
UPLOAD_TIMED_OUT = "harness upload timed out"
INFRA_MARKERS = (
    HOST_SLEPT,
    UPLOAD_TIMED_OUT,
    "failed to download https://github.com/astral-sh/uv",
    "failed to download https://astral.sh/uv",
    "uvx: command not found",
    "/root/.local/bin/env: No such file or directory",
    "Could not get lock /var/lib/dpkg",
    "Temporary failure resolving",
)
TESTS_STARTED = "test session starts"  # pytest's banner: what follows it is the tests' own output
VERIFIER_CHARS = 12_000
APT_FETCH_FAILURES = ("E: Failed to fetch", "E: Unable to fetch some archives")


def bounded(command: str, timeout_s: int) -> str:
    """The same command, ended by the container itself after `timeout_s`: exit code 124, as on a local shell.
    A command that hangs must not hold the rollout until the whole agent budget is gone."""
    return f"timeout -k 5 {int(timeout_s)} bash -c {shlex.quote(command)}"


class HostSlept(RuntimeError):
    pass


class Awake:
    """Wall clock minus monotonic clock. The two agree while the machine runs; the monotonic clock does not
    tick while it is asleep, so a sleep between two calls to `gap()` shows as a jump of that size."""

    def __init__(self):
        self.offset = time.time() - time.monotonic()

    def gap(self) -> float:
        return (time.time() - time.monotonic()) - self.offset

    def slept(self) -> str:
        """The marker text if the host slept since this was created, else an empty string."""
        gap = self.gap()
        return f"{HOST_SLEPT} ({gap:.0f} s)" if gap > 30 else ""


def uv_seed(cache: Path | None = None) -> str:
    """The one uv version cached on this host (`seed_uv.py`), or an empty string: the adapter then repeats the installer."""
    folders = [folder for folder in sorted((cache or Path.home() / ".cache" / "nanorsi").glob("uv/*/"))
               if (folder / "uv").is_file()]
    return str(folders[0]) if len(folders) == 1 else ""


def trial_root(jobs: Path) -> Path | None:
    results = sorted(jobs.glob("*/*/result.json"))  # <jobs>/trial/<task>__<id>/result.json
    return results[0].parent if results else None


def infra_failure(trial: Path) -> str:
    """The marker that shows the verifier itself could not run or the host slept mid-trial, or an empty string."""
    for name in ("verifier/test-stdout.txt", "agent/oracle.txt", f"agent/{RESULT_FILE}"):
        path = trial / name
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace")
            hit = next((marker for marker in INFRA_MARKERS if marker in text), "")
            if hit:
                return hit
    return ""


def tests_fetch_failure(text: str) -> str:
    """The apt marker if a package fetch failed inside the tests themselves, or an empty string. In the test script's
    preamble a failed fetch costs nothing — the uv it installs is seeded and the tests still run — and a failure
    in front of a genuine zero must not void it. Once the tests have started, they needed a package the network
    did not deliver, and a zero then measures the network: the first v0.7 pilot graded one such trial against
    the harness (git-multibranch, `expect` under `set -e`, a 502 from the mirror)."""
    start = text.find(TESTS_STARTED)
    return next((marker for marker in APT_FETCH_FAILURES if start >= 0 and marker in text[start:]), "")


def verifier_excerpt(text: str) -> str:
    """Recover pytest error lines when a warnings section pushes them out of the analyst's window."""
    tail = text[-VERIFIER_CHARS:]
    start = text.rfind(TESTS_STARTED)
    if start < 0 or len(text) - start <= VERIFIER_CHARS:
        return tail
    summary = re.search(r"^=+ short test summary info =+$", tail, re.MULTILINE)
    if not summary:
        return tail
    omitted = text[start:-VERIFIER_CHARS]
    failures = re.search(r"^=+ (?:FAILURES|ERRORS) =+$", omitted, re.MULTILINE)
    warnings = re.search(r"^=+ warnings summary =+$", omitted, re.MULTILINE)
    if not (failures and warnings):
        return tail
    # Keep diagnostic lines, not the surrounding verifier source or installation output.
    details = "\n".join(re.findall(r"^E +.*$", omitted[failures.end():warnings.start()], re.MULTILINE))
    footer = "\n… (excerpt, pytest warnings omitted) …\n" + tail[summary.start():]
    if not details or len(footer) >= VERIFIER_CHARS:
        return tail
    return details[:VERIFIER_CHARS - len(footer)] + footer


def _collect(run_dir: Path, jobs: Path, seconds: float) -> str:
    """Write result.json and — when the verifier ran — score.json. Returns the infra marker, if any."""
    trial = trial_root(jobs)
    if trial is None:
        _write(run_dir, result={"ok": False, "finished": False, "trajectory": "", "usage": {}, "error": "harbor produced no trial"})
        return ""
    result = json.loads((trial / "result.json").read_text(encoding="utf-8"))
    own = trial / "agent" / RESULT_FILE
    own = json.loads(own.read_text(encoding="utf-8")) if own.is_file() else {}
    trajectory = trial / "agent" / "trajectory.md"
    exception = result.get("exception_info") or {}
    error = " ".join(part for part in (own.get("error"), exception.get("exception_message")) if part)
    infra = infra_failure(trial)
    tests = trial / "verifier" / "test-stdout.txt"
    if tests.is_file():  # what the tests said, for the analyst to read next to the trajectory
        said = tests.read_text(encoding="utf-8", errors="replace")
        (run_dir / "verifier.txt").write_text(verifier_excerpt(said), encoding="utf-8")
        infra = infra or tests_fetch_failure(said)
    reward = ((result.get("verifier_result") or {}).get("rewards") or {}).get("reward")
    passed = reward is not None and reward >= 1.0
    infra = "" if passed else infra  # a pass is a pass: a marker elsewhere in the logs does not void it
    _write(run_dir, result={"ok": not error and not exception, "finished": bool(own.get("finished")),
                            "trajectory": trajectory.read_text(encoding="utf-8", errors="replace") if trajectory.is_file() else "",
                            "usage": own.get("usage") or {}, "error": error[:400], "steps": int(own.get("steps") or 0),
                            "seconds": round(seconds, 1)})
    if reward is not None and not infra:
        _write(run_dir, score={"n_passed": int(reward >= 1.0), "n_criteria": 1, "all_pass": reward >= 1.0, "reward": reward})
    return infra


def _write(run_dir: Path, result: dict | None = None, score: dict | None = None) -> None:
    if result is not None:
        (run_dir / "result.json").write_text(json.dumps(result), encoding="utf-8")
    if score is not None:
        (run_dir / "score.json").write_text(json.dumps(score), encoding="utf-8")


def _harbor(jobs: Path, env: dict, task_dir: str, budget: int) -> str:
    """One Harbor job into `jobs`. Returns an error string when Harbor itself did not finish."""
    command = [os.environ.get("NANORSI_HARBOR", "harbor"), "run", "-p", task_dir, "-a", "harbor_agent:NanoAgent",
               "-c", str(Path.cwd() / "harbor_config.yaml"), "-o", str(jobs), "--job-name", "trial", "-n", "1"]
    try:
        proc = subprocess.run(command, check=False, cwd=str(HERE), env=env, capture_output=True, text=True, timeout=budget + 2400)
        (jobs.parent / "harbor.log").write_text(proc.stdout[-20000:] + "\n--stderr--\n" + proc.stderr[-20000:], encoding="utf-8")
        return ""
    except subprocess.TimeoutExpired as failure:
        (jobs.parent / "harbor.log").write_text(str(failure)[:4000], encoding="utf-8")
        return "harbor timed out"


def main() -> int:
    request = json.loads(Path(os.environ["NANORSI_REQUEST"]).read_text(encoding="utf-8"))
    run_dir, task = Path(request["output_dir"]), request["task"]
    extra = task["extra"]
    budget = int(extra["agent_timeout_s"])
    env = {**os.environ, "PYTHONPATH": f"{HERE}{os.pathsep}{SOURCE}", "NANORSI_HARNESS_DIR": str(request["harness_dir"]),
           "NANORSI_WORKSPACE": str(Path.cwd()), "NANORSI_TASK_DIR": extra["task_dir"],
           "NANORSI_AGENT_TIMEOUT": str(budget - 30), "NANORSI_UV_SEED": os.environ.get("NANORSI_UV_SEED") or uv_seed(),
           "HARBOR_TELEMETRY": "off"}
    started = time.monotonic()
    for attempt in range(1, ATTEMPTS + 1):
        jobs = run_dir / "harbor" if attempt == 1 else run_dir / f"harbor-{attempt}"  # keep every attempt on disk
        failure = _harbor(jobs, env, extra["task_dir"], budget)
        infra = _collect(run_dir, jobs, time.monotonic() - started) if not failure else ""
        if not infra:
            if failure:
                _write(run_dir, result={"ok": False, "finished": False, "trajectory": "", "usage": {}, "error": failure})
            (run_dir / "infra-failure.txt").unlink(missing_ok=True)
            return 0
        (run_dir / "infra-failure.txt").write_text(infra, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
