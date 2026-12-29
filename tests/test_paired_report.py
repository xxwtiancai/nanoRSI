"""A held-out comparison uses the same tasks and the frozen choice on both sides."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nanorsi import report
from nanorsi.config import Config
from nanorsi.ledger import Ledger, LedgerError
from tests._stub import _CLEAN, _SEED_MEMORY, MARKER, StubTransport
from tests.test_loop import _cli, _events, _workspace
from tests.test_pilot_replay import PILOT


class PairedReportTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.ledger = Ledger(self.root / "ledger.jsonl")

    def freeze(self, tasks, k=1, final="r0A", seed_digest="seed-digest"):
        self.ledger.append("configured", splits={"train": ["training"], **tasks}, evolve={"trials": k},
                           experiment="recorded", model="measured", seed_digest=seed_digest)
        self.ledger.append("freeze", harness=final, tree_digest="digest", evolve_S=1)

    def score(self, label, values, split="test", complete=True):
        config = self.ledger.events()[0]
        tasks, k = config["splits"][split], config["evolve"]["trials"]
        self.assertEqual(len(values), k * len(tasks))
        for i, reward in enumerate(values):
            self.ledger.append("scored", job=label, harness=label, split=split, task=tasks[i // k],
                               trial=i % k, graded=reward is not None, reward=reward)
        if complete:
            graded = [x for x in values if x is not None]
            self.ledger.append("eval", job=label, harness=label, split=split, expected=len(values), k=k,
                               S=sum(graded) / len(graded), C=0, tasks=len(tasks), missing=values.count(None))

    def read(self):
        self.text = report.write(self.root, self.ledger, Config("changed"))
        data = json.loads((self.root / "reports/report.json").read_text())
        self.assertIn("paired", data)
        return data["paired"]

    def test_different_missing_tasks_can_create_a_false_gain(self):
        self.freeze({"test": list("abcdef")})
        self.score("seed", [1, 1, 0, 0, 0, None])
        self.score("r0A", [1, 1, 0, 0, None, 1])
        result = self.read()["test"]
        self.assertIn("| seed | 40.0% | 5/6 |", self.text)
        self.assertIn("| r0A | 60.0% | 5/6 |", self.text)
        self.assertIn("4/6 tasks", self.text)
        self.assertIn("50.0% → 50.0%", self.text)
        self.assertIn("Excluded", self.text)
        self.assertEqual(result["excluded"], ["e", "f"])
        self.assertEqual((result["delta"], result["ties"], result["sign_p"]), (0, 4, None))

    def test_partial_repeats_leave_task_weights_equal(self):
        self.freeze({"test": list("abcd")}, k=2)
        self.score("seed", [1, None, 1, 1, 0, 0, 0, 0])
        self.score("r0A", [1, 1, 1, 1, 0, 0, 0, None])
        result = self.read()["test"]
        self.assertEqual((result["delta"], result["ties"], result["excluded"]), (0, 4, []))
        self.assertIn("42.9%", self.text)
        self.assertIn("57.1%", self.text)
        self.assertIn("50.0% → 50.0%", self.text)
        self.assertIn("incomplete", self.text.lower())

    def test_only_settled_frozen_pair_counts_per_split_in_either_order(self):
        self.freeze({"test": ["a"], "val": ["b"], "holdout": ["c"]}, k=2)
        self.score("r0A", [1, 1])
        self.score("r0B", [1, 1])
        self.score("seed", [None, 0], complete=False)
        self.score("seed", [0.1, 0.2], "val")
        self.assertEqual(self.read(), {})
        self.score("r0A", [0.15, 0.15], "val")
        self.score("seed", [0, 0], "holdout")
        self.score("r0A", [0.5, 1], "holdout")
        self.ledger.append("scored", job="seed", harness="seed", split="test", task="a", trial=0,
                           graded=True, reward=1)
        self.ledger.append("eval", job="seed", harness="seed", split="test", expected=2, missing=0,
                           k=2, tasks=1, S=0.5, C=0)
        results = self.read()
        self.assertEqual(set(results), {"test", "val", "holdout"})
        self.assertEqual(results["test"]["delta"], 0.5)
        self.assertEqual(results["val"]["ties"], 1)
        self.assertEqual(results["holdout"]["delta"], 0.75)
        self.assertIn("measured", self.text)
        self.assertIn("recorded", self.text)

    def test_no_overlap_does_not_imply_a_tie(self):
        self.freeze({"test": ["a", "b"]})
        self.score("seed", [1, None])
        self.score("r0A", [None, 0])
        result = self.read()["test"]
        self.assertEqual((result["delta"], result["ties"], result["sign_p"]), (None, 0, None))
        self.assertIn("0/2 tasks", self.text)

    def test_seed_alone_is_not_an_experiment_with_two_arms(self):
        self.freeze({"test": ["a"]}, final="seed")
        self.score("seed", [1])
        self.assertEqual(self.read(), {})

    def test_historical_duplicate_seed_keeps_raw_scores_without_a_comparison(self):
        self.freeze({"test": ["a"]}, seed_digest="digest")
        self.score("seed", [0])
        self.score("r0A", [1])
        self.assertEqual(self.read(), {})
        self.assertIn("| r0A | 100.0% |", self.text)
        self.assertIn("identical to seed", self.text)

    def test_winner_that_reverts_to_seed_cannot_buy_another_draw(self):
        class Revert(StubTransport):
            def _propose(self, messages, turn):
                if turn == 1 and MARKER in messages[-1]["content"]:
                    return json.dumps({"action": "edit_file", "path": "memory.md",
                                       "old": _CLEAN, "new": _SEED_MEMORY})
                return super()._propose(messages, turn)

        def noisy_score(session, task, job, split, run_dir, error):
            passes = 1 if job.startswith("r0") else 2 if job.startswith("r1") else 0
            return {"n_passed": passes, "n_criteria": 2, "all_pass": passes == 2}

        root = _workspace(self, ("evolve", "candidates", 1), ("evolve", "explore_slots", 0))
        args = ["--workspace", str(root)]
        with patch("nanorsi.evaluate._score", side_effect=noisy_score):
            code, _, err = _cli(["run", *args], Revert())
        self.assertEqual(code, 0, err)
        self.assertEqual([r["winner"] for r in _events(root, "round")], ["r0A", "r1A"])
        self.assertEqual(_events(root, "freeze")[0]["tree_digest"], _events(root, "configured")[0]["seed_digest"])
        self.assertEqual([r["job"] for r in _events(root, "scored") if r["split"] == "test"], ["seed", "seed"])
        reservations = len(_events(root, "reserved"))
        self.assertEqual(_cli(["run", *args])[0], 0)
        self.assertEqual(_cli(["eval", *args, "--harness", "r1A"])[0], 1)
        self.assertEqual(len(_events(root, "reserved")), reservations)

    def test_negative_result_and_two_sided_tail(self):
        self.freeze({"test": list("abcdefg")})
        self.score("seed", [1, 1, 1, 1, 1, 0, 1])
        self.score("r0A", [0, 0, 0, 0, 0, 1, 1])
        result = self.read()["test"]
        self.assertEqual((result["wins"], result["ties"], result["losses"]), (1, 1, 5))
        self.assertEqual(result["sign_p"], 14 / 64)
        self.assertAlmostEqual(result["delta"], -4 / 7)

    def test_broken_chain_cannot_generate_a_comparison(self):
        self.freeze({"test": ["a"]})
        self.score("seed", [0])
        self.score("r0A", [1])
        path = self.ledger.path
        path.write_text(path.read_text().replace('"reward": 0', '"reward": 1'))
        with self.assertRaises(LedgerError):
            report.write(self.root, self.ledger, Config("demo"))
        self.assertFalse((self.root / "reports/report.json").exists())

    def test_replay_published_trials_without_a_workspace_or_live_model(self):
        self.ledger = Ledger(PILOT / "ledger.jsonl")
        result = self.read()["test"]
        self.assertEqual((result["wins"], result["ties"], result["losses"]), (2, 2, 0))
        self.assertEqual((result["delta"], result["sign_p"]), (0.25, 0.5))
        self.assertIn("62.5% → 87.5%", self.text)
        self.assertIn("+25.0 pp", self.text)
        self.assertIn("4/4 tasks", self.text)
        self.assertIn("p = 0.5", self.text)
