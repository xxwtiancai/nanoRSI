"""Task execution behind one protocol. A rollout is one task under one harness and
yields a trajectory with its usage; scores are not taken here (see scoring.py).

`runner.kind = "agent"` runs the built-in terminal agent in a local directory with a
plain shell; the task's `setup` command runs in the workspace first with NANORSI_SANDBOX
pointing at that directory. `runner.kind = "command"` hands the rollout to a workspace command: it
receives NANORSI_REQUEST, a JSON file {task, harness_dir, output_dir, label}, runs with
the workspace as cwd and writes NANORSI_RESULT: {ok, finished, trajectory, usage
{calls, input_tokens, output_tokens}, error}. That is how a real benchmark sandbox is
attached without the core knowing it."""
from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from . import agent, harness

OUTPUT_LIMIT = 400_000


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
                                  capture_output=True, text=True, timeout=timeout_s)
        except subprocess.TimeoutExpired:
            return 124, f"command timed out after {timeout_s}s"
        return proc.returncode, (proc.stdout[-OUTPUT_LIMIT:] + proc.stderr[-OUTPUT_LIMIT:])


def run(config, model, workspace: Path, task: dict, tree: dict[str, str], label: str, run_dir: Path) -> Rollout:
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    harness_dir = harness.write_tree(tree, run_dir / "harness")
    if config.runner.kind == "command":
        rollout = _command(config, workspace, task, harness_dir, label, run_dir)
    else:
        rollout = _agent(config, model, workspace, task, tree, harness_dir, label, run_dir)
    (run_dir / "trajectory.md").write_text(rollout.trajectory, encoding="utf-8")
    return rollout


def _command(config, workspace, task, harness_dir, label, run_dir) -> Rollout:
    request, result_path = run_dir / "request.json", run_dir / "result.json"
    request.write_text(json.dumps({"task": task, "harness_dir": str(harness_dir), "output_dir": str(run_dir),
                                   "label": label}, ensure_ascii=False, indent=1), encoding="utf-8")
    env = {**os.environ, "NANORSI_REQUEST": str(request), "NANORSI_RESULT": str(result_path)}
    try:
        proc = subprocess.run(config.runner.command, cwd=str(workspace), env=env, capture_output=True,
                              text=True, timeout=config.runner.timeout_s)
        (run_dir / "runner.log").write_text(proc.stdout[-20000:] + "\n--stderr--\n" + proc.stderr[-20000:], encoding="utf-8")
        if not result_path.is_file():
            return Rollout(label, run_dir, False, False, "", error=f"runner exit {proc.returncode} without result.json")
        data = json.loads(result_path.read_text(encoding="utf-8"))
    except subprocess.TimeoutExpired:
        return Rollout(label, run_dir, False, False, "", error="runner timed out")
    except (OSError, ValueError) as error:
        return Rollout(label, run_dir, False, False, "", error=f"runner protocol error: {error}")
    return Rollout(label, run_dir, bool(data.get("ok")), bool(data.get("finished")), str(data.get("trajectory") or ""),
                   data.get("usage") or {}, str(data.get("error") or ""), int(data.get("steps") or 0),
                   float(data.get("seconds") or 0))


def _agent(config, model, workspace, task, tree, harness_dir, label, run_dir) -> Rollout:
    sandbox = run_dir / "sandbox"
    sandbox.mkdir(exist_ok=True)
    shell = LocalShell(sandbox)
    setup_error = ""
    if task.get("setup"):
        code, output = LocalShell(workspace).exec(task["setup"], 300, env={"NANORSI_SANDBOX": str(sandbox)})
        (run_dir / "setup.log").write_text(output, encoding="utf-8")
        setup_error = "" if code == 0 else f"task setup exited {code}"
    result = agent.run_agent(model, task["instruction"], tree, shell, harness_dir=str(harness_dir),
                             policy=harness.policy(tree), time_budget_s=config.runner.timeout_s)
    error = " ".join(part for part in (setup_error, result.error) if part)
    return Rollout(label, run_dir, not error, result.finished, result.trajectory, result.usage, error,
                   result.steps, result.seconds)
