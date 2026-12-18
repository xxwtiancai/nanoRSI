"""The Terminal-Bench profiles choose their tasks without looking at a test result: the quick
profile is the committed train and validation tasks the seed harness failed in the study plus
the first six committed test tasks; the study profile is the committed split as it is."""
import importlib.util
import json
import unittest
from pathlib import Path

BENCHMARK = Path(__file__).resolve().parents[1] / "examples" / "benchmarks" / "terminal_bench"
spec = importlib.util.spec_from_file_location("tb_prepare", BENCHMARK / "prepare.py")
prepare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)
COMMITTED = json.loads((BENCHMARK / "splits" / "nano.json").read_text(encoding="utf-8"))["splits"]


class TerminalBenchProfiles(unittest.TestCase):
    def test_the_quick_profile_is_drawn_from_the_committed_train_and_validation_tasks(self):
        chosen = prepare.profile_splits("mini", COMMITTED)
        self.assertEqual((len(chosen["train"]), len(chosen["val"]), len(chosen["test"])), (4, 4, 6))
        for split in ("train", "val"):
            self.assertTrue(set(chosen[split]) <= set(COMMITTED[split]), split)
        self.assertEqual(chosen["test"], COMMITTED["test"][:6])

    def test_the_study_and_holdout_profiles_are_the_committed_split(self):
        whole = prepare.profile_splits("nano", COMMITTED)
        self.assertEqual(whole, {split: COMMITTED[split] for split in ("train", "val", "test")})
        self.assertEqual(prepare.profile_splits("holdout", COMMITTED)["test"], COMMITTED["holdout"])

    def test_the_quick_profile_refuses_a_split_it_was_not_defined_on(self):
        with self.assertRaises(SystemExit):
            prepare.profile_splits("mini", {**COMMITTED, "val": ["some-other-task"]})


if __name__ == "__main__":
    unittest.main()
