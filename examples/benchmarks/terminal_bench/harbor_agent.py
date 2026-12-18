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
import time
from pathlib import Path

from harbor.agents.base import BaseAgent
from harbor.agents.terminus_2.terminus_2 import Terminus2
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

from nanorsi import __version__, agent, harness

from runner import Awake, HostSlept, bounded
from nanorsi.config import load_config
from nanorsi.model import Model

HARNESS_DIR = "/agent/harness"
RESULT_FILE = "nano-result.json"
_UV_BOOTSTRAP = (
    "export HOME=/root; for i in 1 2 3 4 5 6 7 8; do"
    " curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null 2>&1;"
    " test -x /root/.local/bin/uv && break; sleep 3; done; true"
)


async def prepare_verifier(environment: BaseEnvironment, window: float = 120.0) -> None:
    """The bootstrap runs inside Harbor's time limit for the agent, so it is bounded by what is left of it:
    one that overruns it voids a finished rollout. A bootstrap that does not finish in time is not raised —
    the task's own test script tries once more."""
    try:
        await environment.exec(command=_UV_BOOTSTRAP, user="root", timeout_sec=max(5, min(600, int(window))))
    except RuntimeError as error:
        if "timed out" not in str(error):
            raise


def _write(logs_dir: Path, result: dict) -> None:
    (logs_dir / RESULT_FILE).write_text(json.dumps(result), encoding="utf-8")


def note_the_host(awake: Awake, logs_dir: Path) -> None:
    """File the sleep marker where the runner's infrastructure check reads it, if the host slept."""
    slept = awake.slept()
    if slept:
        _write(logs_dir, {"finished": False, "error": slept})


class HarborShell:
    """The task container, seen from the worker thread the synchronous agent loop runs on."""

    def __init__(self, environment: BaseEnvironment, loop: asyncio.AbstractEventLoop):
        self.environment, self.loop = environment, loop
        self.awake = Awake()

    def exec(self, command: str, timeout_s: int, cwd=None, env=None) -> tuple[int, str]:
        self._check_the_host()
        coroutine = self.environment.exec(bounded(command, timeout_s), cwd=cwd, env=env, timeout_sec=int(timeout_s) + 60)
        try:
            outcome = asyncio.run_coroutine_threadsafe(coroutine, self.loop).result()
        except RuntimeError as error:  # Harbor raises where a shell would return: a slow command must not end the rollout
            if "timed out" not in str(error):
                raise
            return 124, f"command timed out after {int(timeout_s)}s"
        self._check_the_host()
        output = (outcome.stdout or "") + (outcome.stderr or "")
        return outcome.return_code, output if output.strip() or outcome.return_code != 124 else f"command timed out after {int(timeout_s)}s"

    def _check_the_host(self) -> None:
        """A laptop that sleeps freezes the container and the agent's clocks with it: what follows is not a
        measurement of the harness, so the trial ends as an infrastructure failure instead of a score."""
        slept = self.awake.slept()
        if slept:
            raise HostSlept(slept)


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
        started, loop = time.time(), asyncio.get_running_loop()
        shell = HarborShell(environment, loop)
        work = functools.partial(agent.run_agent, self.model, instruction, tree, shell, harness_dir=HARNESS_DIR,
                                 policy=harness.policy(tree), time_budget_s=budget)
        try:
            result = await loop.run_in_executor(None, work)
        except BaseException:
            note_the_host(shell.awake, self.logs_dir)  # Harbor's own limit may end the run first: it counts a sleep as time spent
            raise
        (self.logs_dir / "trajectory.md").write_text(result.trajectory, encoding="utf-8")
        _write(self.logs_dir, {"finished": result.finished, "steps": result.steps, "seconds": round(result.seconds, 1),
                               "usage": result.usage, "error": result.error})
        context.n_input_tokens = result.usage.get("input_tokens")
        context.n_output_tokens = result.usage.get("output_tokens")
        context.metadata = {"steps": result.steps, "calls": result.usage.get("calls")}
        note_the_host(shell.awake, self.logs_dir)  # a sleep during the last model call leaves the loop no command to notice it by
        await prepare_verifier(environment, budget + 30 - (time.time() - started) - 5)  # Harbor's limit is the budget plus 30 s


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
        awake = Awake()
        try:
            await super().run(instruction, environment, context)
        finally:  # nothing of ours runs inside the reference agent; Harbor's limit may end it first
            note_the_host(awake, self.logs_dir)
        await prepare_verifier(environment)
