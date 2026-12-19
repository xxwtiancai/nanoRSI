"""The reference agent's adapter, without Harbor: however Harbor's own Terminus-2 ends — on its own,
cut off by the time limit, refused by the model endpoint — the verifier's uv is prepared afterwards,
and what happened to the agent is what reaches Harbor."""
import asyncio
import importlib.util
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

BENCHMARK = Path(__file__).resolve().parents[1] / "examples" / "benchmarks" / "terminal_bench"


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
                except BaseException as error:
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


if __name__ == "__main__":
    unittest.main()
