"""Reference values from google-research/rrsi@59cfe48, using only training trials."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nanorsi import critic, select
from nanorsi.config import EvolveConfig
from nanorsi.evaluate import EvalResult, TaskResult
from tests.test_loop import _events, _json, _workspace


def measure(first, second, cost=0):
    return EvalResult("base", "seed", 2, "train",
                      {"a": TaskResult(first, [cost] * 2), "b": TaskResult(second, [cost] * 2)})


class ReferenceTests(unittest.TestCase):
    def test_default_coding_preset_and_bootstrap_give_different_verdicts(self):
        config = EvolveConfig()
        seed = measure([0, 1], [1, 0], 51734.5)
        child = select.Candidate("B", "r1B", edits=[{"component": "control_flow"}],
                                 ev=measure([1, 1], [0, 1], 83716))
        self.assertEqual(select.calibrate(seed, 2), 0.715841)
        self.assertEqual((config.delta, config.repair_rounds), (0.017, 5))
        self.assertEqual((config.beta0, config.beta1, config.w_s, config.w_c, config.w_n),
                         (0.1, 44.5, 0.0, 15.0, 0.5))
        for band, expected in [(config.delta, True), (0.715841, False), (1.0, False)]:
            result = select.judge(child, seed, seed.S, band, config, {})
            self.assertEqual(result.admissible, expected)
            self.assertEqual(result.delta_S, 0.25)

    def test_repeat_uses_observed_spread_and_pools_equal_score_trials(self):
        seed = measure([0, 1], [1, 0])
        self.assertEqual(select.calibrate(seed, 2, measure([1, 1], [0, 1])), 0.5)
        self.assertEqual(select.calibrate(seed, 2, seed), 0.721626)
        self.assertEqual(select.calibrate(measure([0.25, 0.75], [1, 1]), 2), 0.248228)

    def test_extra_base_jobs_only_calibrate_and_are_not_repeated_on_resume(self):
        root = _workspace(self, ("evolve", "calibration_runs", 2), ("evolve", "rounds", 1))
        command = ["evolve", "--workspace", str(root)]
        first = _json(command)
        self.assertEqual(_json(command)["budget"], first["budget"])
        self.assertEqual([row["job"] for row in _events(root, "eval")][:2], ["base", "base2"])
        self.assertEqual(_events(root, "calibrated")[0]["jobs"], ["base", "base2"])
        self.assertEqual(first["budget"]["rollouts"], 16)
        self.assertEqual({row["split"] for row in _events(root, "scored")}, {"train"})

    def test_precheck_sees_bare_task_names_and_forbidden_coding_paths_in_added_lines(self):
        for addition in ["regex-log", "regex_log", "reward.txt", "reward.json", "/solution", "ctrf",
                         "task.toml", "/tests", "/logs/verifier"]:
            with self.subTest(addition=addition):
                self.assertTrue(critic.precheck("+" + addition, ["terminal-bench/regex-log"]))
        self.assertEqual(critic.precheck("-regex-log\n+test a regex", ["terminal-bench/regex-log"]), [])

    def test_task_name_in_added_file_is_part_of_deployed_diff(self):
        patch = "--- a/notes.md\n+++ b/regex-log.md\n@@ -0,0 +1 @@\n+Check your output."
        self.assertTrue(critic.precheck(patch, ["terminal-bench/regex-log"]))

    def test_critic_sees_separate_declarations_and_keeps_risk_notes(self):
        edits = [{"id": "E1", "predicted_affected": ["regex-log"], "hypothesis": "check", "targets_mode": "early"},
                 {"id": "E2", "hypothesis": "wait", "targets_mode": "timeout"}]
        with tempfile.TemporaryDirectory() as tmp, patch.object(critic.jsonloop, "ask") as ask:
            ask.side_effect = [None, {"verdict": "maybe"}, {"verdict": "accept", "risk_notes": ["latency"]}]
            result = critic.review(None, "+Check output", edits, "terminal", Path(tmp))
            self.assertTrue(result["ok"])
            self.assertEqual(result["risk_notes"], ["latency"])
            self.assertEqual(ask.call_count, 3)
            system, prompt = ask.call_args.args[2:4]
            self.assertIn("separately declared", system)
            self.assertIn("predicted_affected", system)
            self.assertIn("terminal", system)
            self.assertIn("check; wait", prompt)
            self.assertIn("early, timeout", prompt)
            self.assertIn(json.dumps(edits, ensure_ascii=False, indent=1), prompt)

    def test_unparseable_critic_verdict_fails_closed(self):
        with patch.object(critic.jsonloop, "ask", return_value=None) as ask:
            result = critic.review(None, "+Check output", [], "terminal", Path("."))
            self.assertEqual((result["ok"], result["verdict"], ask.call_count), (False, "reject", 3))
