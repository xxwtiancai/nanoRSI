"""RRSI repairs one candidate until it passes review or loses its slot."""
import json
import unittest
from unittest.mock import patch

from nanorsi import evolve, harness, propose
from nanorsi.config import load
from nanorsi.model import Model
from nanorsi.session import Session
from tests._stub import StubTransport, _done, _edit
from tests.test_loop import _workspace

REJECT = {"ok": False, "reasons": ["two distinct ideas need separate tags"],
          "risk_notes": ["preserve valid work"], "repair": "declare each change"}
ACCEPT = {"ok": True, "reasons": ["complete declaration"]}
NOTE = {"action": "write_file", "path": "extra.md", "content": "Review your work."}
CHECK = {"action": "edit_file", "path": "policy.toml",
         "old": "verify_before_done = false", "new": "verify_before_done = true"}


class RepairTests(unittest.TestCase):
    def setUp(self):
        root = _workspace(self, ("evolve", "proposer_turns", 4), ("evolve", "repair_rounds", 2))
        self.seed = root / "harness"
        self.out = root / "candidate"
        config, stub = load(root), StubTransport()
        self.prompts = []

        def answer(messages, turn):
            if not turn:
                self.prompts.append(messages[1]["content"])
            script = self.scripts[len(self.prompts) - 1]
            return json.dumps(script[turn] if turn < len(script) else {"action": "list_files"})

        stub._propose = answer
        self.session = Session(config, Model(config.model, transport=stub), root)

    def draft(self, scripts, verdicts):
        self.scripts = scripts
        with patch("nanorsi.evolve.critic.screen", side_effect=verdicts), patch(
                "nanorsi.evolve.runner.dry_run", return_value={"ok": True}) as self.smoke:
            return evolve._draft(self.session, 0, "A", self.seed, [], {"report": "x" * propose.PROMPT_CAP},
                                 self.out, {"budget": 2}, [])

    def test_repairs_preserve_each_attempt_and_review_the_whole_diff(self):
        note, check = _edit(files=["extra.md"]), _edit("config", "E2", ["policy.toml"])
        fix = {"action": "edit_file", "path": "extra.md", "old": NOTE["content"], "new": "Review once."}
        candidate = self.draft([[NOTE, _done(note)], [CHECK, _done(note)], [_done(note, check), fix, _done(note, check)]],
                               [REJECT, REJECT, ACCEPT])
        self.assertIsNone(candidate.gate_failure)
        self.assertEqual(len(candidate.edits), 2)
        self.assertEqual(len(self.prompts), 3)
        self.assertIn("variant A", self.prompts[0])
        self.assertIn("Review your work.", self.prompts[1])
        self.assertIn(CHECK["new"], self.prompts[2])
        for prompt in self.prompts[1:]:
            self.assertLessEqual(len(prompt), propose.PROMPT_CAP)
            for expected in ("extra.md", note["hypothesis"], REJECT["reasons"][0], REJECT["risk_notes"][0],
                             REJECT["repair"], "Edit budget b_t = 2"):
                self.assertIn(expected, prompt)
        self.assertFalse((self.seed / "extra.md").exists())
        self.assertIn(CHECK["old"], (self.out / "attempt1/harness/policy.toml").read_text())
        self.assertIn(CHECK["new"], (self.out / "attempt2/harness/policy.toml").read_text())
        self.assertEqual((self.out / "attempt2/harness/extra.md").read_text(), "Review your work.\n")
        self.assertIn("nothing was changed", (self.out / "attempt3/proposer.md").read_text())
        self.assertEqual(candidate.tree["extra.md"], "Review once.\n")
        self.assertIn(CHECK["new"], candidate.tree["policy.toml"])
        self.assertEqual(harness.read_tree(self.session.state("harness", candidate.label)), candidate.tree)
        self.assertEqual((self.out / "diff.patch").read_text(), harness.diff(harness.read_tree(self.seed), candidate.tree))
        self.smoke.assert_called_once()

    def test_exhausted_or_incomplete_repair_preserves_the_critic_rejection(self):
        proposal = [NOTE, _done(_edit(files=["extra.md"]))]
        second = [CHECK, _done(_edit())]
        undo = [{**CHECK, "old": CHECK["new"], "new": CHECK["old"]}, _done(_edit())]
        for scripts in ([proposal, []], [proposal, second, undo]):
            with self.subTest(tries=len(scripts)):
                self.prompts.clear()
                candidate = self.draft(scripts, [REJECT] * 3)
                self.assertEqual(candidate.gate_failure, "critic_reject")
                self.assertIn(REJECT["reasons"][0], candidate.detail)
                self.assertEqual(len(candidate.edits), 1)
                self.assertEqual(len(self.prompts), len(scripts))
                self.smoke.assert_not_called()
                self.assertFalse((self.session.state("harness", candidate.label)).exists())

    def test_unchanged_initial_submission_is_no_proposal(self):
        candidate = self.draft([[_done(_edit())]], [])
        self.assertEqual(candidate.gate_failure, "no_proposal")
        self.smoke.assert_not_called()

    def test_done_requires_a_full_declaration_and_known_component(self):
        for key in ("id", "component", "hypothesis", "targets_mode", "predicted_affected", "retroactive_check"):
            with self.subTest(key=key):
                self.prompts.clear()
                invalid = {**_edit(), key: [] if key == "predicted_affected" else ""}
                candidate = self.draft([[NOTE, _done(invalid), _done({**_edit(), "component": "imaginary"}),
                                         _done(_edit(files=["extra.md"]))]], [ACCEPT])
                self.assertIsNone(candidate.gate_failure)
                transcript = (self.out / "attempt1/proposer.md").read_text()
                self.assertIn("missing " + key, transcript)
                self.assertIn("unknown component", transcript)

    def test_a_repair_cannot_hide_a_prior_leak_by_editing_another_file(self):
        self.session.task_ids = ["wordcount"]
        self.session.config.evolve.repair_rounds = 1
        leaked = {**NOTE, "content": "Instead of the general rule, name wordcount."}
        note, check = _edit(files=["extra.md"]), _edit("config", "E2", ["policy.toml"])
        self.scripts = [[leaked, _done(note)], [CHECK, _done(note, check)]]
        with patch("nanorsi.evolve.runner.dry_run") as smoke, patch("nanorsi.critic.review") as review:
            candidate = evolve._draft(self.session, 0, "A", self.seed, [], {}, self.out, {"budget": 2}, [])
        self.assertEqual(candidate.gate_failure, "critic_reject")
        self.assertIn("wordcount", candidate.detail)
        self.assertEqual((self.out / "attempt2/harness/extra.md").read_text().strip(), leaked["content"])
        smoke.assert_not_called()
        review.assert_not_called()
