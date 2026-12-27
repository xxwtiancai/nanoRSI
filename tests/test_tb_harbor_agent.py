"""The adapter without Harbor. The reference agent: however Harbor's own Terminus-2 ends — on its
own, cut off by the time limit, refused by the model endpoint — the verifier's uv is prepared
afterwards, and what happened to the agent is what reaches Harbor. The nanoRSI agent: it is
whatever `agent.py` the harness directory holds, run under the runner's guarantees."""
import asyncio
import importlib.util
import json
import os
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

from nanorsi import harness
from nanorsi.model import ModelError

BENCHMARK = Path(__file__).resolve().parents[1] / "examples" / "benchmarks" / "terminal_bench"
TEMPLATE = Path(__file__).resolve().parents[1] / "src" / "nanorsi" / "templates" / "default"


class BaseAgent:
    def __init__(self, logs_dir: Path, **kwargs):
        self.logs_dir = logs_dir


class Terminus2(BaseAgent):
    async def run(self, instruction, environment, context) -> None:
        return None


def _stub_harbor() -> None:
    """The four names harbor_agent imports, as plain classes: nothing of Harbor itself runs here."""
    leaves = {"harbor.agents.base": {"BaseAgent": BaseAgent},
              "harbor.agents.terminus_2.terminus_2": {"Terminus2": Terminus2},
              "harbor.environments.base": {"BaseEnvironment": object},
              "harbor.models.agent.context": {"AgentContext": object}}
    modules = {name: types.ModuleType(name) for name in
               ("harbor", "harbor.agents", "harbor.agents.terminus_2", "harbor.environments", "harbor.models", "harbor.models.agent")}
    for name, attributes in leaves.items():
        modules[name] = types.ModuleType(name)
        for key, value in attributes.items():
            setattr(modules[name], key, value)
    for name, module in modules.items():  # each package exposes its subpackage, as the import system would
        parent, _, child = name.rpartition(".")
        if parent:
            setattr(modules[parent], child, module)
    sys.modules.update(modules)


_stub_harbor()
sys.path.insert(0, str(BENCHMARK))  # the adapter's files import each other as siblings, as Harbor loads them
spec = importlib.util.spec_from_file_location("tb_harbor_agent", BENCHMARK / "harbor_agent.py")
harbor_agent = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harbor_agent)


class ReferenceAgentTests(unittest.TestCase):
    def _run(self, ending: BaseException | None, preparation: Exception | None = None) -> tuple:
        """Run the reference agent with its own `run` ending in `ending`: what was prepared, how `run` ended, the note."""
        with tempfile.TemporaryDirectory() as tmp:
            agent, environment, prepared = harbor_agent.PreparedTerminus2(logs_dir=Path(tmp)), object(), []

            async def terminus(self, instruction, environment, context):
                if ending is not None:
                    raise ending

            async def prepare(env, *args, **kwargs):
                prepared.append(env)
                if preparation is not None:
                    raise preparation

            with mock.patch.object(harbor_agent.Terminus2, "run", terminus), \
                 mock.patch.object(harbor_agent, "prepare_verifier", prepare):
                try:
                    asyncio.run(agent.run("instruction", environment, None))
                    raised = None
                except (RuntimeError, ValueError) as error:
                    raised = error
            note = Path(tmp) / "verifier-preparation.txt"
            return prepared, raised, (note.read_text(encoding="utf-8") if note.is_file() else "")

    def test_the_verifier_is_prepared_however_the_reference_agent_ends(self):
        """An agent cut off by Harbor's limit used to skip the preparation, and its verifier then found no uv."""
        for ending in (None, RuntimeError("Agent execution timed out after 900.0 seconds"), RuntimeError("RateLimitError")):
            with self.subTest(ending=ending):
                prepared, raised, note = self._run(ending)
                self.assertEqual((len(prepared), raised, note), (1, ending, ""))

    def test_a_failed_preparation_does_not_replace_the_agents_own_outcome(self):
        prepared, raised, note = self._run(RuntimeError("Agent execution timed out after 900.0 seconds"), ValueError("upload refused"))
        self.assertEqual((len(prepared), str(raised)), (1, "Agent execution timed out after 900.0 seconds"))
        self.assertIn("ValueError: upload refused", note)


class _Shell:
    def exec(self, command, timeout_s):
        return 0, f"ran {command}"


class _Scripted:
    """A model answering from a list, by turn."""

    def __init__(self, *replies):
        self.replies = list(replies)

    def call(self, messages, **options):
        turn = sum(message["role"] == "assistant" for message in messages)
        reply = self.replies[min(turn, len(self.replies) - 1)]
        if isinstance(reply, Exception):
            raise reply
        return reply, {"calls": 1, "input_tokens": 10, "output_tokens": 2}


class CandidateAgentTests(unittest.TestCase):
    def _drive(self, tree, model):
        with tempfile.TemporaryDirectory() as tmp:
            logs = Path(tmp)
            source = harness.write_tree(tree, logs / "candidate")
            result, error = harbor_agent._drive(str(source), "do it", 30, model, _Shell(), lambda line: None,
                                                time.monotonic(), logs)
            return result, error, (logs / "crash.log").is_file()

    def test_the_loops_code_is_the_harness_directories_own(self):
        record = ("import json\n"
                  "def run(ctx):\n"
                  "    ctx.note('started')\n"
                  "    code, out = ctx.shell.exec('echo hi', 10)\n"
                  "    text, usage = ctx.model.call([{'role': 'user', 'content': 'x'}])\n"
                  "    import pathlib\n"
                  "    return type('R', (), {'steps': 1, 'finished': True, 'trajectory': json.dumps([ctx.harness_dir,"
                  " pathlib.Path(ctx.harness_dir).joinpath('agent.py').is_file(), ctx.script_dir, ctx.instruction,"
                  " ctx.time_budget_s, code, out, text]), 'usage': usage, 'error': '', 'seconds': 0.0})()\n")
        result, error, crash = self._drive({"agent.py": record}, _Scripted("ok"))
        self.assertEqual((error, crash, result.finished), ("", False, True))
        seen = json.loads(result.trajectory)
        self.assertEqual(seen[1:], [True, "/agent/harness", "do it", 30, 0, "ran echo hi", "ok"])
        self.assertTrue(seen[0].endswith("/candidate"))  # read where the loop runs; the script directory is the container's

    def test_the_loop_reads_its_prompt_and_policy_where_it_runs(self):
        """Every real Terminal-Bench trial of v0.7's first day handed the loop the harness's *container* path to read
        from. The loop runs on the host, where that path is nothing: the model never saw a word of the harness's
        prompts and every setting fell back to the loop's defaults — 40 steps where policy.toml said 60."""
        seen = []

        class _Seeing(_Scripted):
            def call(self, messages, **options):
                seen.append(messages[0]["content"])
                return super().call(messages, **options)

        with tempfile.TemporaryDirectory() as tmp:
            tree = harness.read_tree(TEMPLATE / "harness")
            tree["systemprompt.md"] = "# SYSTEMPROMPT\nA distinctive instruction: COUNT THE WIDGETS TWICE.\n"
            tree["policy.toml"] = "".join(line for line in tree["policy.toml"].splitlines(keepends=True)
                                          if not line.startswith("max_steps")) + "max_steps = 2\n"
            source = harness.write_tree(tree, Path(tmp) / "candidate")
            result, error = harbor_agent._drive(str(source), "do it", 30, _Seeing('{"tool": "bash", "cmd": "echo hi"}'),
                                                _Shell(), lambda line: None, time.monotonic(), Path(tmp))
            ran = (error, result.steps, result.error)
        self.assertEqual(ran, ("max_steps 2 reached", 2, "max_steps 2 reached"))  # the policy file was read
        self.assertIn("COUNT THE WIDGETS TWICE", seen[0])       # the prompt reached the model
        self.assertIn("live under /agent/harness", seen[0])     # and the model is told where scripts run

    def test_the_agent_reads_its_workspace_the_way_the_core_does(self):
        """The first v0.7 smoke lost its whole baseline here: the adapter still handed the core a TOML file where it
        now expects the workspace directory, and every trial ended before a container started."""
        from nanorsi.config import load
        from nanorsi.templates import render
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp) / "ws"
            render(workspace, goal="g")
            with mock.patch.dict(os.environ, {"NANORSI_WORKSPACE": str(workspace)}):
                agent = harbor_agent.NanoAgent(logs_dir=Path(tmp) / "logs")
            self.assertEqual(agent._config.runner.timeout_s, load(workspace).runner.timeout_s)

    def test_the_seed_loop_runs_through_the_harbor_shell(self):
        result, error, _crash = self._drive(harness.read_tree(TEMPLATE / "harness"), _Scripted('{"tool": "bash", "cmd": "ls"}', '{"tool": "done"}'))
        self.assertEqual((error, result.finished, result.steps, result.usage["calls"]), ("", True, 2, 2))

    def test_crash_reaches_harbor_without_losing_verifier_preparation(self):
        from nanorsi.templates import render
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            render(root / "ws", goal="g")
            source = harness.write_tree({"agent.py": "def run(ctx): raise ValueError('broken')"}, root / "bad")
            env = {"NANORSI_WORKSPACE": str(root / "ws"), "NANORSI_HARNESS_DIR": str(source)}
            context = types.SimpleNamespace()
            with mock.patch.dict(os.environ, env), mock.patch.object(harbor_agent, "prepare_verifier") as prepare:
                agent = harbor_agent.NanoAgent(logs_dir=root)
                asyncio.run(agent.run("instruction", mock.AsyncMock(), context))
            prepare.assert_awaited_once()
            trial = json.loads((root / harbor_agent.RESULT_FILE).read_text(encoding="utf-8"))
            self.assertIn("harness crashed: ValueError: broken", trial["error"])
            self.assertEqual((trial["usage"], context.metadata["steps"]), ({}, 0))

    def test_the_candidates_faults_are_worth_zero_and_only_the_endpoints_are_ungraded(self):
        result, error, crash = self._drive({"agent.py": "def run(ctx):\n    raise KeyError('boom')\n"}, _Scripted("ok"))
        self.assertTrue(error.startswith("harness crashed"), error)
        self.assertTrue(crash and result is None)
        result, error, crash = self._drive({"agent.py": "def run(ctx:\n"}, _Scripted("ok"))
        self.assertTrue(error.startswith("harness crashed: agent.py failed to import"), error)
        result, error, crash = self._drive({"agent.py": "def other(ctx):\n    return None\n"}, _Scripted("ok"))
        self.assertIn("does not define run", error)
        liar = ("def run(ctx):\n    ctx.model.call([{'role': 'user', 'content': 'x'}])\n    return type('R', (), {'steps': 1, 'finished': False, 'trajectory': '',"
                " 'usage': {}, 'error': 'model call failed: HTTP 500', 'seconds': 0.0})()\n")
        result, error, _crash = self._drive({"agent.py": liar}, _Scripted("ok"))
        self.assertTrue(error.startswith("harness crashed"), error)  # the endpoint never failed
        dead = ("def run(ctx):\n    try:\n        ctx.model.call([{'role': 'user', 'content': 'x'}])\n    except Exception as failure:\n"
                "        return type('R', (), {'steps': 1, 'finished': False, 'trajectory': '', 'usage': {}, 'error': 'model call failed: ' + str(failure),"
                " 'seconds': 0.0})()\n")
        result, error, _crash = self._drive({"agent.py": dead}, _Scripted(ModelError("HTTP 429")))
        self.assertTrue(error.startswith("model call failed"), error)


if __name__ == "__main__":
    unittest.main()
