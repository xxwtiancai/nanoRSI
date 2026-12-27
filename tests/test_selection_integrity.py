"""The ledger identifies the measured harness and the evidence used for selection."""
import shutil
import unittest

from nanorsi import evolve, harness, history, select
from nanorsi.config import EvolveConfig, load
from nanorsi.evaluate import EvalError, EvalResult, TaskResult, collect
from nanorsi.session import Session
from tests.test_loop import _cli, _events, _evolved, _json, _workspace


class ArchiveTests(unittest.TestCase):
    def test_resume_does_not_mix_files_from_an_interrupted_draft(self):
        root = _workspace(self, ("evolve", "rounds", 1))
        state = root / ".nanorsi"
        for subdir in ("harness/seed", "harness/r0A", "rounds/r0/A/attempt1/harness"):
            stale = state / subdir / "unused.md"
            stale.parent.mkdir(parents=True)
            stale.write_text("an abandoned change")
        _json(["evolve", "--workspace", str(root)])
        for label in ("seed", "r0A"):
            self.assertFalse((state / "harness" / label / "unused.md").exists())
        self.assertEqual(len(list(state.rglob("unused.md"))), 3)

    def test_a_changed_incumbent_cannot_resume_freeze_or_score(self):
        root = _evolved(self, ("evolve", "rounds", 1))
        args = ["--workspace", str(root)]
        path = root / ".nanorsi/harness/r0A/memory.md"
        original = path.read_text()
        path.write_text("changed")
        for command in ("evolve", "freeze"):
            code, _, error = _cli([command, *args])
            self.assertEqual(code, 1)
            self.assertIn("r0A", error)
        self.assertFalse(_events(root, "freeze"))
        path.write_text(original)
        _json(["freeze", *args])
        for label in ("seed", "r0B", "r0A"):
            (path.parent.parent / label / "memory.md").write_text("changed")
            code, _, error = _cli(["eval", *args, "--harness", label])
            self.assertEqual(code, 1)
            self.assertIn(label, error)
        self.assertTrue(all(row["split"] == "train" for row in _events(root, "scored")))

    def test_only_ledger_labels_can_be_scored_without_aliases_or_extra_draws(self):
        root = _evolved(self, ("evolve", "rounds", 1))
        session = Session(load(root), None, root)
        with self.assertRaises(EvalError):
            evolve.score(session, "seed", [{"task_id": "wordcount", "split": "train"}], "train")
        args = ["--workspace", str(root)]
        _json(["freeze", *args])
        _json(["eval", *args, "--harness", "seed"])
        archive = root / ".nanorsi/harness"
        shutil.copytree(archive / "seed", archive / "extra")
        for label in ("./seed", "extra", "../harness/seed"):
            code, _, error = _cli(["eval", *args, "--harness", label])
            self.assertEqual(code, 1)
            self.assertIn("archived harness", error)
        self.assertEqual([row["job"] for row in _events(root, "eval") if row["split"] == "test"], ["seed"])

    def test_tampered_or_absent_cache_cannot_change_the_frozen_measurement(self):
        root = _evolved(self, ("evolve", "rounds", 1))
        winner = _events(root, "round")[0]
        path = root / ".nanorsi/evals" / (winner["winner_job"] + ".train.json")
        path.write_text("invalid derived cache")
        args = ["--workspace", str(root)]
        self.assertEqual(_json(["evolve", *args])["evolve"]["S"], 1)
        path.unlink(missing_ok=True)
        runs = len(_events(root, "reserved"))
        _json(["freeze", *args])
        self.assertEqual(_events(root, "freeze")[0]["evolve_S"], 1)
        self.assertEqual(len(_events(root, "reserved")), runs)


class SelectionTests(unittest.TestCase):
    def test_a_tie_needs_complete_token_counts_on_both_sides_to_win_on_cost(self):
        def measured(usage):
            row = {"task": "a", "trial": 0, "graded": True, "reward": 1, "rollout": {"usage": usage}}
            return collect("job", "agent", 1, "train", [row])

        base = measured({"input_tokens": 90, "output_tokens": 10})
        for field in ("input_tokens", "output_tokens"):
            for value in (None, 0, "absent"):
                usage = {"input_tokens": 90, "output_tokens": 10}
                if value == "absent":
                    del usage[field]
                else:
                    usage[field] = value
                partial = measured(usage)
                for parent, child in ((base, partial), (partial, base)):
                    with self.subTest(field=field, value=value, partial_parent=parent is partial):
                        cand = select.Candidate("A", "r0A", ev=child)
                        winner, (decision,) = select.select_round([cand], parent, 1, 0.017, EvolveConfig(), {})
                        self.assertEqual((partial.S, partial.missing, decision.delta_C), (1, 0, 0))
                        self.assertIsNone(winner)

        cheaper = select.Candidate("B", "r0B", ev=measured({"input_tokens": 80, "output_tokens": 10}))
        winner, (decision,) = select.select_round([cheaper], base, 1, 0.017, EvolveConfig(), {})
        self.assertIs(winner, cheaper)
        self.assertAlmostEqual(decision.delta_C, -0.1)

    def test_text_and_unchanged_context_do_not_earn_a_structural_novelty_bonus(self):
        prompt = harness.diff({}, {"memory.md": "Try a subagent or load skills/verification.\n"})
        before = {"agent.py": "def subagent():\n    return 1\n"}
        after = {"agent.py": "def subagent():\n    return 2\n"}
        for tag in ("subagent", "skill"):
            self.assertEqual(history.normalize(tag, prompt), "prompt")
        self.assertEqual(history.normalize("subagent", harness.diff(before, after)), "control_flow")

    def test_unknown_token_usage_cannot_win_a_tie(self):
        base = EvalResult("base", "seed", 1, "train", {"a": TaskResult([1], [100])})
        candidate = select.Candidate("A", "r0A", ev=EvalResult("candidate", "r0A", 1, "train",
                                                               {"a": TaskResult([1], [0])}))
        verdict = select.judge(candidate, base, 1, 0.02, EvolveConfig(), {})
        self.assertFalse(verdict.admissible)
        self.assertEqual(verdict.delta_C, 0)

    def test_incomplete_usage_cannot_count_as_savings(self):
        base = EvalResult("base", "seed", 2, "train", {"a": TaskResult([1, 1], [100, 100])})
        child = EvalResult("child", "r0A", 2, "train", {"a": TaskResult([1, 1], [100, 0])})
        verdict = select.judge(select.Candidate("A", "r0A", ev=child), base, 1, 0.02, EvolveConfig(), {})
        self.assertFalse(verdict.admissible)
        self.assertEqual(verdict.delta_C, 0)
