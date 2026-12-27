import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from nanorsi import cli, evolve as loop, harness, scoring
from nanorsi.config import load_config
from nanorsi.ledger import Ledger
from nanorsi.model import Model
from nanorsi.tasks import load_tasks
from nanorsi.templates import render
from tests._stub import MARKER, StubTransport


def _workspace(test, **options):
    tmp = Path(tempfile.mkdtemp())
    test.addCleanup(setattr, cli, "_TRANSPORT", None)
    test.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
    root = tmp / "ws"
    render(root, goal="stub goal")
    path = root / "nanorsi.toml"
    text = path.read_text(encoding="utf-8")
    for default, replacement in (('mode = "recursive"', f'mode = "{options.get("mode", "recursive")}"'),
                                 ("generations = 3", f"generations = {options.get('generations', 3)}"),
                                 ("children = 2", f"children = {options.get('children', 2)}")):
        text = text.replace(default, replacement)
    path.write_text(text, encoding="utf-8")
    return root


def _session(root: Path, transport):
    cli._TRANSPORT = transport  # CLI calls made later in the same test reach the same scripted endpoint
    config = load_config(root / "nanorsi.toml")
    ledger = Ledger(root / ".nanorsi" / "ledger.jsonl")
    model = Model(config.model, api_key="k", transport=transport)
    return loop.Session(config, model, root, ledger), config, ledger


def _cli(argv: list[str]) -> int:
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return cli.main(list(argv))


def _run(root: Path, transport, tasks=None):
    session, config, ledger = _session(root, transport)
    loaded = tasks or load_tasks(root, config.tasks_manifest)
    return loop.evolve(session, loaded, harness.read_tree(root / "harness")), session, config, ledger


class LoopTests(unittest.TestCase):
    def test_recursive_run_adopts_improving_child_then_stalls_and_tests_after_freeze(self):
        stub = StubTransport()
        root = _workspace(self)
        result, session, config, ledger = _run(root, stub)
        decisions = [record["decision"] for record in result["generations"]]
        self.assertEqual(decisions, ["accept", "stall", "stall"])
        self.assertEqual(result["final_label"], "g1/c1")
        self.assertIn(MARKER, result["final"]["memory.md"])
        first, later = result["generations"][0], result["generations"][1]
        self.assertEqual((first["children"][0]["val_passed"], first["children"][0]["parent_passed"]), (2.0, 0.0))
        self.assertIsNone(first["self_edit"])
        self.assertEqual(later["self_edit"]["files"], ["improver/lessons.md"])
        self.assertIn("## env-diff — val — FAIL", stub.diagnoses[0])  # the seed's own validation failures are evidence
        self.assertNotIn("— test —", "".join(stub.diagnoses))
        self.assertFalse(later["children"][0]["adopted"])  # equal to a parent that already passes: not an improvement
        self.assertEqual(ledger.verify(), len(ledger.events()))
        self.assertEqual(ledger.usage()["rollouts"], 2 + 3 * (4 + 2 + 2 + 2))
        filed = [root / row["transcript"] for row in ledger.events() if row.get("event") == "improver"]
        self.assertEqual(len(filed), ledger.count("improver"))
        self.assertTrue(all(path.is_file() for path in filed))  # what every improver call read and answered
        self.assertIn('"name": "no_solving"', filed[0].read_text(encoding="utf-8"))

        # the test split is never run by the loop and refuses to run before the freeze
        test_tasks = [task for task in load_tasks(root, config.tasks_manifest) if task["split"] == "test"]
        self.assertFalse({task["task_id"] for task in test_tasks} & set(stub.seen_tasks))
        with self.assertRaises(scoring.EvalError):
            session.evaluate(test_tasks, result["final"], "final/test", "test")
        self.assertEqual(_cli(["freeze", "--workspace", str(root)]), 0)
        self.assertEqual(_cli(["eval", "--workspace", str(root)]), 0)
        rows = [row for row in ledger.events() if row.get("event") == "scored" and row.get("split") == "test"]
        self.assertEqual(sorted((row["label"], row["reward"]) for row in rows),
                         [("final/test", 1.0), ("final/test", 1.0), ("seed/test", 0.0), ("seed/test", 0.0)])
        self.assertEqual(_cli(["eval", "--workspace", str(root)]), 1)  # scored once
        self.assertEqual(_cli(["evolve", "--workspace", str(root)]), 1)  # frozen
        self.assertEqual(_cli(["verify", "--workspace", str(root)]), 0)
        rendered = (root / "reports" / "report.md").read_text(encoding="utf-8")
        self.assertIn("final − seed: +100.0 pp", rendered)
        self.assertIn("over 2 paired tasks", rendered)

    def test_iterative_mode_never_rewrites_the_improver(self):
        stub = StubTransport()
        root = _workspace(self, mode="iterative")
        result, _session, _config, _ledger = _run(root, stub)
        self.assertTrue(all(record["self_edit"] is None for record in result["generations"]))
        self.assertEqual(result["final"]["improver/lessons.md"], render_seed(root)["improver/lessons.md"])
        self.assertNotIn(("self_edit", "improver/lessons.md"), stub.calls)

    def test_edit_naming_a_task_is_recorded_and_never_scored(self):
        stub = StubTransport(memorise=True, families=("no_solving",))
        root = _workspace(self, children=1)
        result, _session, _config, ledger = _run(root, stub)
        self.assertTrue(all(record["decision"] == "stall" for record in result["generations"]))
        self.assertIn("names a task identifier", result["generations"][0]["children"][0]["error"])
        self.assertEqual(result["final_label"], "seed")
        self.assertFalse([row for row in ledger.events() if row.get("event") == "scored" and str(row.get("label", "")).endswith("/c1")])

    def test_a_prescription_that_breaks_the_edit_contract_gets_one_corrective_retry(self):
        stub = StubTransport(broken_first=True)
        root = _workspace(self, generations=1, children=1)
        result, _session, _config, ledger = _run(root, stub)
        child = result["generations"][0]["children"][0]
        self.assertEqual((child["error"], child["files"]), ("", ["memory.md"]))  # the retry was a valid prescription
        self.assertEqual(child["adopted"], True)
        transcript = next((root / ".nanorsi" / "improver").glob("*-prescribe.md")).read_text(encoding="utf-8")
        self.assertIn("# REPLY, INVALID (reply must list 1-2 editable files", transcript)
        self.assertEqual(ledger.events()[-1]["event"], "generation")

    def test_resume_reuses_finished_work_and_restores_the_standing_harness(self):
        stub = StubTransport()
        root = _workspace(self, generations=2)
        first, _session, _config, ledger = _run(root, stub)
        self.assertEqual([record["decision"] for record in first["generations"]], ["accept", "stall"])
        calls, scored = len(stub.calls), ledger.count("scored")
        path = root / "nanorsi.toml"
        path.write_text(path.read_text(encoding="utf-8").replace("generations = 2", "generations = 3"), encoding="utf-8")
        second, _session, _config, ledger = _run(root, stub)
        self.assertEqual([record["generation"] for record in second["generations"]], [1, 2, 3])
        self.assertEqual(second["final_label"], "g1/c1")
        self.assertIn(MARKER, second["final"]["memory.md"])
        self.assertEqual(ledger.count("scored", label="g1/evidence"), 4)
        self.assertEqual(ledger.count("scored"), scored + 10)  # generation 3 only: 4 evidence + 4 children + 2 parent
        self.assertGreater(len(stub.calls), calls)

    def test_seed_and_splits_are_pinned_by_the_ledger(self):
        from nanorsi.cli import _seed
        from nanorsi.ledger import LedgerError
        root = _workspace(self)
        config = load_config(root / "nanorsi.toml")
        ledger = Ledger(root / ".nanorsi" / "ledger.jsonl")
        tasks = load_tasks(root, config.tasks_manifest)
        _seed(root, config, ledger, tasks)
        memory = root / "harness" / "memory.md"
        original = memory.read_text(encoding="utf-8")
        memory.write_text("# Memory\n\nedited after the start\n", encoding="utf-8")
        with self.assertRaisesRegex(LedgerError, "seed harness changed"):
            _seed(root, config, ledger, tasks)
        memory.write_text(original, encoding="utf-8")
        manifest = root / "tasks" / "manifest.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["tasks"][0]["split"] = "val"
        manifest.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(LedgerError, "splits changed"):
            _seed(root, config, ledger, load_tasks(root, config.tasks_manifest))


def render_seed(root: Path) -> dict:
    return harness.read_tree(root / "harness")


class StandingTests(unittest.TestCase):
    def test_standing_without_generations_is_the_seed(self):
        stub = StubTransport()
        root = _workspace(self)
        session, _config, _ledger = _session(root, stub)
        label, tree = loop.standing(session, render_seed(root))
        self.assertEqual((label, tree), ("seed", render_seed(root)))


if __name__ == "__main__":
    unittest.main()
