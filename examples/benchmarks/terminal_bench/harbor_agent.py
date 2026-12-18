"""nanoRSI agents for Harbor, the harness that runs Terminal-Bench.

`NanoAgent` runs nanoRSI's own terminal agent inside a Harbor trial: the loop lives in
this process and drives the task container through `environment.exec`. Everything it
reads — instructions, policy, skills, scripts — comes from the harness directory that
nanoRSI's runner points at with NANORSI_HARNESS_DIR, so a trial is exactly one rollout
under one harness.

Terminal-Bench test scripts bootstrap `uv` from astral.sh and GitHub every time they
run. On a network where that download is intermittently reset, a verifier flake voids
the trial and reads as a zero for every agent alike. Every agent here therefore ends by
repeating the verifier's own bootstrap with retries. No task file, test or solution is
modified."""
from __future__ import annotations

import asyncio
import functools
import json
import os
from pathlib import Path

from harbor.agents.base import BaseAgent
from harbor.agents.terminus_2.terminus_2 import Terminus2
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

from nanorsi import __version__, agent, harness

from runner import bounded
from nanorsi.config import load_config
from nanorsi.model import Model

HARNESS_DIR = "/agent/harness"
RESULT_FILE = "nano-result.json"
_UV_BOOTSTRAP = (
    "export HOME=/root; for i in 1 2 3 4 5 6 7 8; do"
    " curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null 2>&1;"
    " test -x /root/.local/bin/uv && break; sleep 3; done; true"
)


async def prepare_verifier(environment: BaseEnvironment) -> None:
    await environment.exec(command=_UV_BOOTSTRAP, user="root", timeout_sec=600)


def _write(logs_dir: Path, result: dict) -> None:
    (logs_dir / RESULT_FILE).write_text(json.dumps(result), encoding="utf-8")


class HarborShell:
    """The task container, seen from the worker thread the synchronous agent loop runs on."""

    def __init__(self, environment: BaseEnvironment, loop: asyncio.AbstractEventLoop):
        self.environment, self.loop = environment, loop

    def exec(self, command: str, timeout_s: int, cwd=None, env=None) -> tuple[int, str]:
        coroutine = self.environment.exec(bounded(command, timeout_s), cwd=cwd, env=env, timeout_sec=int(timeout_s) + 60)
        try:
            outcome = asyncio.run_coroutine_threadsafe(coroutine, self.loop).result()
        except RuntimeError as error:  # Harbor raises where a shell would return: a slow command must not end the rollout
            if "timed out" not in str(error):
                raise
            return 124, f"command timed out after {int(timeout_s)}s"
        output = (outcome.stdout or "") + (outcome.stderr or "")
        return outcome.return_code, output if output.strip() or outcome.return_code != 124 else f"command timed out after {int(timeout_s)}s"


class InstalledNothing(BaseAgent):
    """Harbor requires `setup` and `version` of every agent; these install nothing in the container."""

    def version(self) -> str | None:
        return __version__

    async def setup(self, environment: BaseEnvironment) -> None:
        return None


class NanoAgent(InstalledNothing):
    """nanoRSI's terminal agent: one trial is one rollout under the requested harness."""

    @staticmethod
    def name() -> str:
        return "nanorsi"

    def __init__(self, logs_dir: Path, **kwargs):
        super().__init__(logs_dir, **kwargs)
        self._config = load_config(Path(os.environ["NANORSI_WORKSPACE"]) / "nanorsi.toml")
        self.model = Model(self._config.model)

    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        source = os.environ["NANORSI_HARNESS_DIR"]
        tree = harness.read_tree(source)
        await environment.upload_dir(source_dir=source, target_dir=HARNESS_DIR)
        budget = float(os.environ.get("NANORSI_AGENT_TIMEOUT", self._config.runner.timeout_s))
        loop = asyncio.get_running_loop()
        work = functools.partial(agent.run_agent, self.model, instruction, tree, HarborShell(environment, loop),
                                 harness_dir=HARNESS_DIR, policy=harness.policy(tree), time_budget_s=budget)
        result = await loop.run_in_executor(None, work)
        (self.logs_dir / "trajectory.md").write_text(result.trajectory, encoding="utf-8")
        _write(self.logs_dir, {"finished": result.finished, "steps": result.steps, "seconds": round(result.seconds, 1),
                               "usage": result.usage, "error": result.error})
        context.n_input_tokens = result.usage.get("input_tokens")
        context.n_output_tokens = result.usage.get("output_tokens")
        context.metadata = {"steps": result.steps, "calls": result.usage.get("calls")}
        await prepare_verifier(environment)


class PreparedOracle(InstalledNothing):
    """The task's reference solution followed by the verifier bootstrap: a health check for one task."""

    @staticmethod
    def name() -> str:
        return "nanorsi-oracle"

    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        await environment.upload_dir(source_dir=os.environ["NANORSI_TASK_DIR"] + "/solution", target_dir="/solution")
        outcome = await environment.exec(command="bash /solution/solve.sh", user="root", timeout_sec=1500)
        (self.logs_dir / "oracle.txt").write_text((outcome.stdout or "") + (outcome.stderr or ""), encoding="utf-8")
        _write(self.logs_dir, {"solution_exit_code": outcome.return_code})
        await prepare_verifier(environment)


class PreparedTerminus2(Terminus2):
    """Harbor's own baseline agent, unchanged, plus the verifier bootstrap — the reference line."""

    @staticmethod
    def name() -> str:
        return "terminus-2"

    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        await super().run(instruction, environment, context)
        await prepare_verifier(environment)
