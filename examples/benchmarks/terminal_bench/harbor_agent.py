"""nanoRSI agents for Harbor, the harness that runs Terminal-Bench.

`NanoAgent` runs one nanoRSI harness inside a Harbor trial: the harness's own `agent.py`
— a candidate's code, written by the search — is loaded from the directory nanoRSI's
runner points at with NANORSI_HARNESS_DIR and its `run(ctx)` is called from this process,
driving the task container through `environment.exec`. Everything the loop reads — its
prompts, settings, skills, scripts — is uploaded beside it, so a trial is exactly one
rollout under one harness. A candidate's code therefore runs on the host with the rights
of this process, as it does under the local runner.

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
import traceback
from pathlib import Path

from harbor.agents.base import BaseAgent
from harbor.agents.terminus_2.terminus_2 import Terminus2
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext
from runner import UPLOAD_TIMED_OUT, Awake, HostSlept, bounded

from nanorsi import __version__, harness
from nanorsi.config import load as load_config
from nanorsi.model import Model
from nanorsi.runner import CRASHED, AgentResult, launch

HARNESS_DIR = "/agent/harness"
RESULT_FILE = "nano-result.json"
TRACE_FILE = "nano-trace.log"
CALL_CAP_S = 300  # a reply of the full 8,192 tokens at the slowest pace the study measured takes about half that
_UV_BOOTSTRAP = (
    "export HOME=/root; for i in 1 2 3 4 5 6 7 8; do"
    " curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null 2>&1;"
    " test -x /root/.local/bin/uv && break; sleep 3; done; true"
)


SEED_DIR = "/opt/nanorsi-uv"
_SEED_COPY = f"mkdir -p /root/.local/bin && cp -f {SEED_DIR}/uv {SEED_DIR}/uvx {SEED_DIR}/env /root/.local/bin/"


async def _seed_uv(environment: BaseEnvironment, seed: str) -> bool:
    """Copy the cached `uv`, `uvx` and `env` into place. False when that did not work; the installer is then repeated."""
    try:
        await asyncio.wait_for(environment.upload_dir(source_dir=seed, target_dir=SEED_DIR), timeout=90)
        outcome = await environment.exec(command=_SEED_COPY, user="root", timeout_sec=60)
    except (RuntimeError, TimeoutError) as error:
        if "timed out" not in str(error):
            raise
        return False
    return outcome.return_code == 0


async def prepare_verifier(environment: BaseEnvironment, window: float = 120.0) -> None:
    """The uv the task's test script installs is copied in from the host's cache when `NANORSI_UV_SEED` names
    one (`seed_uv.py`): nothing is left for the script to download. Otherwise the installer is repeated with
    retries, bounded by what is left of Harbor's time limit for the agent — a bootstrap that overruns it
    voids a finished rollout — and one that does not finish in time is not raised."""
    seed = os.environ.get("NANORSI_UV_SEED")
    if seed and (Path(seed) / "uv").is_file() and await _seed_uv(environment, seed):
        return
    try:
        await environment.exec(command=_UV_BOOTSTRAP, user="root", timeout_sec=max(5, min(600, int(window))))
    except RuntimeError as error:
        if "timed out" not in str(error):
            raise


def _write(logs_dir: Path, result: dict) -> None:
    (logs_dir / RESULT_FILE).write_text(json.dumps(result), encoding="utf-8")


_TMUX_INSTALL = (
    "if ! tmux -V >/dev/null 2>&1; then export DEBIAN_FRONTEND=noninteractive;"
    " for i in 1 2 3 4 5; do apt-get update && apt-get install -y --no-install-recommends tmux && break; sleep 5; done; fi; true"
)


async def prepare_tmux(environment: BaseEnvironment) -> None:
    """Harbor's Terminus-2 installs tmux itself, inside a two-minute budget per attempt. Under Rosetta on a
    loaded machine the install does not finish in it and the trial dies before the agent starts; installed
    here first, with retries, it is found ready."""
    await environment.exec(command=_TMUX_INSTALL, user="root", timeout_sec=900)


def _note(trace: Path, line: str) -> None:
    """One line in the trial's trace: what the rollout was doing, and when."""
    with trace.open("a", encoding="utf-8") as handle:
        handle.write(f"{time.time():.0f} {line}\n")


class TracedModel:
    """The model as the agent loop sees it. No call may outlast what is left of the agent's time budget or
    take more than `CALL_CAP_S`; each leaves two lines in the trace, so a rollout that stops shows where."""

    def __init__(self, model: Model, trace: Path):
        self.model, self.trace = model, trace

    def call(self, messages: list[dict], **options) -> tuple[str, dict]:
        _note(self.trace, f"model call: {len(messages)} messages")
        tick = time.monotonic()
        try:
            text, usage = self.model.call(messages, timeout_s=CALL_CAP_S, **options)  # the deadline arrives with the call
        except Exception as error:
            _note(self.trace, f"model call failed after {time.monotonic() - tick:.0f} s: {error}")
            raise
        _note(self.trace, f"model call answered in {time.monotonic() - tick:.0f} s")
        return text, usage


def note_the_host(awake: Awake, logs_dir: Path) -> None:
    """File the sleep marker where the runner's infrastructure check reads it, if the host slept."""
    slept = awake.slept()
    if slept:
        _write(logs_dir, {"finished": False, "error": slept})


class HarborShell:
    """The task container, seen from the worker thread the synchronous agent loop runs on."""

    def __init__(self, environment: BaseEnvironment, loop: asyncio.AbstractEventLoop, trace: Path, deadline: float):
        self.environment, self.loop, self.trace, self.deadline = environment, loop, trace, deadline
        self.awake = Awake()

    def exec(self, command: str, timeout_s: int, cwd=None, env=None) -> tuple[int, str]:
        """One command. It ends by the agent's deadline even if it started just before: the loop then sees the budget
        spent and ends the rollout on its own record, instead of Harbor ending the trial mid-turn with none."""
        self._check_the_host()
        _note(self.trace, f"command: {command[:200]!r}")
        tick, timeout_s = time.monotonic(), int(min(timeout_s, max(1, self.deadline - time.monotonic())))
        coroutine = self.environment.exec(bounded(command, timeout_s), cwd=cwd, env=env, timeout_sec=timeout_s + 60)
        try:
            outcome = asyncio.run_coroutine_threadsafe(coroutine, self.loop).result(timeout=timeout_s + 120)
        except TimeoutError:  # not even Harbor's own timeout came back: end the step, not the rollout
            return 124, f"the container did not answer within {timeout_s + 120} s"
        except RuntimeError as error:  # Harbor raises where a shell would return: a slow command must not end the rollout
            if "timed out" not in str(error):
                raise
            return 124, f"command timed out after {timeout_s}s"
        finally:
            _note(self.trace, f"command ended after {time.monotonic() - tick:.0f} s")
        self._check_the_host()
        output = (outcome.stdout or "") + (outcome.stderr or "")
        return outcome.return_code, output if output.strip() or outcome.return_code != 124 else f"command timed out after {timeout_s}s"

    def _check_the_host(self) -> None:
        """A laptop that sleeps freezes the container and the agent's clocks with it: what follows is not a
        measurement of the harness, so the trial ends as an infrastructure failure instead of a score."""
        slept = self.awake.slept()
        if slept:
            raise HostSlept(slept)


def _drive(source: str, instruction: str, budget: float, model, shell: HarborShell, notes, tick: float,
           logs_dir: Path) -> tuple[AgentResult | None, str]:
    """Load the candidate's entry from its directory and run it under the runner's guarantees. What its code
    raises is its own fault — recorded and worth zero — and only the endpoint's giving up leaves a trial ungraded."""
    try:
        entry = harness.load(Path(source), "harbor")
    except harness.HarnessError as error:
        return None, f"{CRASHED}: {error}"
    try:
        return launch(entry, instruction, source, budget, model, shell, notes, tick, script_dir=HARNESS_DIR)
    except Exception as failure:  # noqa: BLE001 - report arbitrary candidate exceptions as failed trials.
        (logs_dir / "crash.log").write_text(traceback.format_exc(), encoding="utf-8")
        return None, f"{CRASHED}: {type(failure).__name__}: {failure}"[:400]


class InstalledNothing(BaseAgent):
    """Harbor requires `setup` and `version` of every agent; these install nothing in the container."""

    def version(self) -> str | None:
        return __version__

    async def setup(self, environment: BaseEnvironment) -> None:
        return None


class NanoAgent(InstalledNothing):
    """A nanoRSI harness: one trial is one rollout of the candidate's own `run(ctx)`."""

    @staticmethod
    def name() -> str:
        return "nanorsi"

    def __init__(self, logs_dir: Path, **kwargs):
        super().__init__(logs_dir, **kwargs)
        self._config = load_config(Path(os.environ["NANORSI_WORKSPACE"]))  # the workspace directory, as the core reads it
        self.model = Model(self._config.model)

    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        source = os.environ["NANORSI_HARNESS_DIR"]
        try:
            await asyncio.wait_for(environment.upload_dir(source_dir=source, target_dir=HARNESS_DIR), timeout=180)
        except TimeoutError:  # the harness never reached the container: nothing of the agent ran
            _write(self.logs_dir, {"finished": False, "error": UPLOAD_TIMED_OUT})
            raise RuntimeError(UPLOAD_TIMED_OUT) from None
        budget = float(os.environ.get("NANORSI_AGENT_TIMEOUT", self._config.runner.timeout_s))
        started, loop, tick = time.time(), asyncio.get_running_loop(), time.monotonic()
        trace = self.logs_dir / TRACE_FILE
        _note(trace, f"rollout starts; agent budget {budget:.0f} s")
        shell = HarborShell(environment, loop, trace, tick + budget)
        model = TracedModel(self.model, trace)
        work = functools.partial(_drive, source, instruction, budget, model, shell, lambda line: _note(trace, line), tick,
                                 self.logs_dir)
        try:
            result, error = await loop.run_in_executor(None, work)
        except BaseException:
            note_the_host(shell.awake, self.logs_dir)  # Harbor's own limit may end the run first: it counts a sleep as time spent
            raise
        (self.logs_dir / "trajectory.md").write_text(str(getattr(result, "trajectory", "") or ""), encoding="utf-8")
        usage = dict(getattr(result, "usage", None) or {})
        steps = int(getattr(result, "steps", 0))
        _write(self.logs_dir, {"finished": bool(getattr(result, "finished", False)), "steps": steps,
                               "seconds": round(time.time() - started, 1), "usage": usage, "error": error})
        context.n_input_tokens = usage.get("input_tokens")
        context.n_output_tokens = usage.get("output_tokens")
        context.metadata = {"steps": steps, "calls": usage.get("calls")}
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
    """Harbor's own baseline agent, unchanged, plus what this machine needs around it: tmux installed
    before Harbor's own setup, and the verifier bootstrap after — the reference line."""

    @staticmethod
    def name() -> str:
        return "terminus-2"

    async def setup(self, environment: BaseEnvironment) -> None:
        await prepare_tmux(environment)
        await super().setup(environment)

    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        awake = Awake()
        try:
            await super().run(instruction, environment, context)
        finally:  # nothing of ours runs inside the reference agent; Harbor's limit or the endpoint may end it first
            note_the_host(awake, self.logs_dir)
            try:
                await prepare_verifier(environment)  # the verifier runs after the agent however the agent ended
            except Exception as error:  # noqa: BLE001 - preserve the agent's original outcome through verifier preparation.
                (self.logs_dir / "verifier-preparation.txt").write_text(f"{type(error).__name__}: {error}\n", encoding="utf-8")
