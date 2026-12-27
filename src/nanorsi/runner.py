"""One rollout: a task, a harness tree, a model and a shell.

`agent` calls the candidate's `agent.py:run(ctx)` with a Context and expects harness.FIELDS.
Setup, runner protocol and endpoint failures leave a trial ungraded. A candidate crash
scores zero. The verifier decides all other outcomes, including timeouts.

`command` runs a benchmark adapter in the workspace. It reads NANORSI_REQUEST
and writes NANORSI_RESULT using the protocol in docs/specification.md.

A candidate's code runs with the rights of this process. Run untrusted candidates in an
isolated environment. The critic and dry run cannot prevent damage to local files."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Protocol

from . import harness
from .harness import HarnessError
from .model import ModelError

MODEL_FAILED = "model call failed"  # the endpoint failed the rollout: scoring leaves it ungraded
CRASHED = "harness crashed"         # the candidate's own code raised: its fault, and worth zero
TIMEOUT = "time budget reached"
OUTPUT_LIMIT = 400_000
GRACE_S = 15                         # what a loop that ended on its own budget gets to wrap up
SMOKE_SECONDS = 20

class TimeSpent(RuntimeError):
    """Raised to a harness that asks for the model or the shell after its time is spent."""

class AgentResult(Protocol):
    steps: int
    finished: bool
    trajectory: str
    usage: dict
    error: str
    seconds: float

@dataclass
class Context:
    """What a harness's run(ctx) is given. Nothing else of the package is part of the contract.
    The budget is the loop's to plan with: after it (plus a short grace) neither the model nor
    the shell answers any more. `harness_dir` is where the loop reads the harness's files, a path
    of the process that runs the loop; `script_dir` is where their scripts run when a container
    stands between the two (empty: the same directory)."""

    instruction: str
    harness_dir: str
    time_budget_s: float
    model: object
    shell: object
    note: object = field(default=lambda text: None)  # one line into the trial's trace
    script_dir: str = ""

@dataclass
class Rollout:
    label: str
    run_dir: Path
    ok: bool
    finished: bool
    trajectory: str
    usage: dict = field(default_factory=dict)
    error: str = ""
    steps: int = 0
    seconds: float = 0.0
    infra_failure: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.usage, dict):
            raise TypeError("usage must be an object")
        for name in ("calls", "input_tokens", "output_tokens"):
            count = self.usage.get(name)
            if count is not None and (type(count) is not int or count < 0):
                raise ValueError(f"usage.{name} must be a non-negative integer")

    def record(self) -> dict:
        return {"label": self.label, "run_dir": str(self.run_dir), "ok": self.ok, "finished": self.finished,
                "usage": self.usage, "error": self.error, "steps": self.steps, "seconds": round(self.seconds, 1),
                "trajectory_chars": len(self.trajectory)}

class LocalShell:
    """A working directory on this machine. Local execution is trusted; this is not a sandbox."""

    def __init__(self, cwd: Path):
        self.cwd = Path(cwd)

    def exec(self, command: str, timeout_s: int, cwd: Path | None = None, env: dict | None = None) -> tuple[int, str]:
        try:
            proc = subprocess.run(["bash", "-c", command], cwd=str(cwd or self.cwd), env={**os.environ, **(env or {})},
                                  check=False, capture_output=True, text=True, timeout=timeout_s)
        except subprocess.TimeoutExpired:
            return 124, f"command timed out after {timeout_s}s"
        return proc.returncode, (proc.stdout[-OUTPUT_LIMIT:] + proc.stderr[-OUTPUT_LIMIT:])

def policy_tokens(usage: dict) -> int:
    """Zero marks unavailable cost. A partial count must never look like a saving."""
    prompt, output = usage.get("input_tokens"), usage.get("output_tokens")
    if usage.get("tokens_incomplete") or type(prompt) is not int or type(output) is not int:
        return 0
    return prompt + output if prompt > 0 and output > 0 else 0

class _Timed:
    """The model or the shell as a harness sees it: neither answers once the rollout's time is spent.
    As the model it also remembers whether the endpoint itself gave up while there was still time."""

    def __init__(self, inner, deadline: float):
        self._inner, self._deadline, self.failed = inner, deadline, False
        self.tokens_incomplete = False

    def call(self, messages, **options):
        if time.monotonic() >= self._deadline:
            raise TimeSpent()
        try:
            text, usage = self._inner.call(messages, deadline=self._deadline, **options)
            if not policy_tokens(usage):
                self.tokens_incomplete = True
            return text, usage
        except ModelError:
            self.failed = True
            raise

    def exec(self, command: str, timeout_s, *args, **kwargs):
        left = self._deadline - time.monotonic()
        if left <= 0:
            raise TimeSpent()
        return self._inner.exec(command, max(1, min(int(timeout_s or left), int(left) + 1)), *args, **kwargs)

def run(config, model, workspace: Path, task: dict, tree: dict[str, str], label: str, run_dir: Path) -> Rollout:
    """One task under one harness tree. The tree is written fresh into the run directory: what a
    rollout reads is the archived candidate, and nothing it writes there reaches the next trial."""
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    harness_dir = harness.write_tree(tree, run_dir / "harness")
    if config.runner.kind == "command":
        rollout = _command(config, workspace, task, harness_dir, label, run_dir)
    else:
        rollout = _agent(config, model, workspace, task, harness_dir, label, run_dir)
    (run_dir / "trajectory.md").write_text(rollout.trajectory, encoding="utf-8")
    return rollout

def _command(config, workspace, task, harness_dir, label, run_dir) -> Rollout:
    request, result_path = run_dir / "request.json", run_dir / "result.json"
    request.write_text(json.dumps({"task": task, "harness_dir": str(harness_dir), "output_dir": str(run_dir),
                                   "label": label}, ensure_ascii=False, indent=1), encoding="utf-8")
    env = {**os.environ, "NANORSI_REQUEST": str(request), "NANORSI_RESULT": str(result_path)}
    try:
        proc = subprocess.run(config.runner.command, cwd=str(workspace), env=env, capture_output=True,
                              check=False, text=True, timeout=config.runner.timeout_s)
        (run_dir / "runner.log").write_text(proc.stdout[-20000:] + "\n--stderr--\n" + proc.stderr[-20000:], encoding="utf-8")
        if not result_path.is_file():
            return Rollout(label, run_dir, False, False, "", error=f"runner exit {proc.returncode} without result.json", infra_failure=True)
        data = json.loads(result_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise TypeError("result.json must contain an object")
        return Rollout(label, run_dir, bool(data.get("ok")), bool(data.get("finished")), str(data.get("trajectory") or ""),
                       data.get("usage") or {}, str(data.get("error") or ""), int(data.get("steps") or 0),
                       float(data.get("seconds") or 0))
    except subprocess.TimeoutExpired:
        return Rollout(label, run_dir, False, False, "", error="runner timed out", infra_failure=True)
    except (OSError, TypeError, ValueError, OverflowError) as error:
        return Rollout(label, run_dir, False, False, "", error=f"runner protocol error: {error}", infra_failure=True)

def _agent(config, model, workspace, task, harness_dir, label, run_dir) -> Rollout:
    sandbox = run_dir / "sandbox"
    sandbox.mkdir(exist_ok=True)
    if task.get("setup"):
        code, output = LocalShell(workspace).exec(task["setup"], 300, env={"NANORSI_SANDBOX": str(sandbox)})
        (run_dir / "setup.log").write_text(output, encoding="utf-8")
        if code:
            return Rollout(label, run_dir, False, False, "", error=f"task setup exited {code}", infra_failure=True)
    started = time.monotonic()
    try:
        entry = harness.load(harness_dir, re.sub(r"\W+", "_", label) or "harness")
        result, error = launch(entry, task["instruction"], str(harness_dir), config.runner.timeout_s, model, LocalShell(sandbox),
                               _noter(run_dir / "trace.log"), started)
        if result is not None:
            return Rollout(label, run_dir, not error, bool(result.finished), str(result.trajectory),
                           dict(result.usage or {}), error, int(result.steps), round(time.monotonic() - started, 1))
    except Exception as failure:  # noqa: BLE001 - arbitrary candidate exceptions count as failed trials.
        (run_dir / "crash.log").write_text(traceback.format_exc(), encoding="utf-8")
        error = f"{CRASHED}: {type(failure).__name__}: {failure}"[:600]
    return Rollout(label, run_dir, False, False, "", error=error, seconds=round(time.monotonic() - started, 1))


def launch(entry, instruction: str, harness_dir: str, timeout_s: float, model, shell, note, started: float,
           script_dir: str = "") -> tuple[AgentResult | None, str]:
    """Return the candidate result and grading status. A timeout or endpoint failure can leave no result."""
    deadline = started + timeout_s + GRACE_S
    guard = _Timed(model, deadline)
    context = Context(instruction, harness_dir, timeout_s, guard, _Timed(shell, deadline), note, script_dir)
    try:
        result = entry.run(context)
        missing = [name for name in harness.FIELDS if not hasattr(result, name)]
        if missing:
            raise HarnessError(f"run(ctx) returned no {', '.join(missing)}")
        if guard.tokens_incomplete and result.usage:
            result = SimpleNamespace(**{name: getattr(result, name) for name in harness.FIELDS})
            result.usage = dict(result.usage, tokens_incomplete=True)
    except TimeSpent:
        return None, TIMEOUT
    except ModelError as failure:
        if not guard.failed:
            raise
        return None, TIMEOUT if time.monotonic() >= deadline else f"{MODEL_FAILED}: {failure}"
    error = str(result.error or "")
    if time.monotonic() >= deadline and not result.finished and not error.startswith(MODEL_FAILED):
        error = TIMEOUT  # it came back only because nothing answered it any more
    if error.startswith(MODEL_FAILED) and not guard.failed:
        # the endpoint did not fail: either the loop ran out of its time or its own code is at fault
        error = (TIMEOUT if time.monotonic() - GRACE_S >= deadline
                 else f"{CRASHED}: it reported a model failure the endpoint did not make")
    return result, error


def _noter(trace: Path):
    def note(text: str) -> None:
        with trace.open("a", encoding="utf-8") as stream:
            stream.write(f"{text}\n")
    return note


def dry_run(harness_dir: Path, timeout_s: int = 120) -> dict:
    """Liveness, not a selection rule: does the candidate import, start and end? It runs in a
    subprocess under a hard timeout, with a model that says done at once — a loop that never
    returns fails here instead of hanging a round. Returns {ok, error}."""
    paths = [str(Path(__file__).resolve().parent.parent)]
    if os.environ.get("PYTHONPATH"):
        paths.append(os.environ["PYTHONPATH"])
    try:
        proc = subprocess.run([sys.executable, "-m", "nanorsi.runner", "--smoke", str(harness_dir)], capture_output=True,
                              check=False, text=True, timeout=timeout_s, env={**os.environ, "PYTHONPATH": os.pathsep.join(paths)})
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"did not end within {timeout_s}s"}
    try:
        return json.loads(proc.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"ok": False, "error": (proc.stderr.strip().splitlines() or ["the dry run printed nothing"])[-1][:600]}

def smoke(harness_dir: Path) -> dict:
    """The dry run itself: the candidate's loop, a fresh copy of its tree, an empty directory and a
    model that says done at once. Ending by its own time budget counts as ending."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        copy = harness.write_tree(harness.read_tree(harness_dir), root / "harness")
        deadline = time.monotonic() + SMOKE_SECONDS

        class Done:  # a model that answers done at once
            def call(self, messages, **options):
                return '{"tool": "done"}', {}

        context = Context("Dry run: reply done at once.", str(copy), SMOKE_SECONDS, _Timed(Done(), deadline),
                          _Timed(LocalShell(root), deadline))
        try:
            result = harness.load(copy, "smoke").run(context)
            missing = [name for name in harness.FIELDS if not hasattr(result, name)]
        except TimeSpent:
            return {"ok": True, "error": ""}
        except Exception as error:  # noqa: BLE001 - a broken candidate must fail the smoke test without ending the search.
            return {"ok": False, "error": f"{type(error).__name__}: {error}"[:600]}
        return {"ok": not missing, "error": f"run(ctx) returned no {', '.join(missing)}" if missing else ""}

if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "--smoke":
        sys.exit("usage: python -m nanorsi.runner --smoke <harness directory>")
    print(json.dumps(smoke(Path(sys.argv[2]))))
