"""A failed attempt must not supply a verdict or artifacts to its retry."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from nanorsi import evaluate, runner
from nanorsi.config import Config
from nanorsi.model import ModelError
from nanorsi.session import Session


class RunFailureTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = Config("failure-test", eval_command=[
            sys.executable, "-c", ("import os, pathlib; pathlib.Path(os.environ['NANORSI_EVAL_RESULT'])"
            ".write_text('{\"n_passed\": 1, \"n_criteria\": 1}')")])
        self.session = Session(self.config, Mock(), self.root)
        self.task = {"task_id": "sample", "instruction": "run"}

    def measure(self, body="ctx.model.call([])", retries=0):
        tree = {"agent.py": "def run(ctx):\n    " + body + "\n"}
        result = evaluate.evaluate(self.session, tree, "seed", {"sample": self.task}, ["sample"],
                                   1, "base", "train", retries=retries)
        rows = [e for e in self.session.ledger.events() if e["event"] == "scored"]
        return result.per_task["sample"], rows

    def test_uncaught_endpoint_failure_stays_ungraded(self):
        self.session.model.call.side_effect = ModelError("unavailable")
        result, rows = self.measure()
        self.assertEqual((result.rewards, result.missing), ([], 1))
        self.assertTrue(rows[0]["rollout"]["error"].startswith(runner.MODEL_FAILED))

    def test_uncaught_timeout_grades_what_the_agent_left_on_disk(self):
        self.session.model.call.side_effect = runner.TimeSpent()
        result, rows = self.measure()
        self.assertEqual(rows[0]["rollout"]["error"], runner.TIMEOUT)
        self.assertEqual(result.rewards, [1.0])

    def test_candidate_exception_is_zero_even_when_verifier_would_pass(self):
        result, _ = self.measure("raise ValueError('candidate error')")
        self.assertEqual((result.rewards, result.missing), ([0.0], 0))

    def test_failed_setup_skips_agent_and_verifier(self):
        self.task["setup"] = "exit 7"
        result, rows = self.measure()
        self.session.model.call.assert_not_called()
        self.assertEqual((result.rewards, result.missing), ([], 1))
        self.assertIn("setup exited 7", rows[0]["rollout"]["error"])

    def test_bad_runner_response_never_reaches_fallback_evaluator(self):
        self.config.runner.kind = "command"
        self.config.runner.command = ["sh", "-c", 'echo "[]" > "$NANORSI_RESULT"']
        result, rows = self.measure()
        self.assertEqual((result.rewards, result.missing), ([], 1))
        self.assertIn("protocol error", rows[0]["rollout"]["error"])

    def test_malformed_token_counts_cannot_break_ledger_replay(self):
        self.config.runner.kind = "command"
        self.config.runner.command = ["sh", "-c", """echo '{"usage":{"input_tokens":"bad"}}' > "$NANORSI_RESULT" """]
        result, _ = self.measure()
        self.assertEqual((result.rewards, result.missing), ([], 1))
        self.assertEqual(self.session.ledger.usage()["input_tokens"], 0)

    def test_one_partial_call_cannot_hide_in_a_multi_turn_total(self):
        self.session.model.call.side_effect = [
            ("first", {"input_tokens": 90, "output_tokens": 10}),
            ("second", {"output_tokens": 5}),
        ]
        result, rows = self.measure("""from types import MappingProxyType, SimpleNamespace
    _, first = ctx.model.call([])
    _, second = ctx.model.call([])
    usage = {key: first[key] + second.get(key, 0) for key in first}
    return SimpleNamespace(steps=2, finished=True, trajectory='', usage=MappingProxyType(usage), error='', seconds=0)""")
        self.assertEqual((result.rewards, result.missing), ([1.0], 0))
        self.assertEqual(self.session.ledger.usage()["output_tokens"], 15)
        replay = evaluate.collect("base", "seed", 1, "train", rows)
        self.assertEqual(replay.C, 0)
        self.assertEqual(result.tokens, [0])

    def test_only_a_command_runner_can_fuse_a_score(self):
        self.config.eval_command = ["true"]  # no verifier verdict this time
        self.session.model.call.side_effect = runner.TimeSpent()
        result, _ = self.measure("""from pathlib import Path
    (Path(ctx.harness_dir).parent / "score.json").write_text('{"n_passed": 1, "n_criteria": 1}')
    ctx.model.call([])""")
        self.assertEqual((result.rewards, result.missing), ([], 1))

    def test_retry_keeps_original_attempt_and_never_reuses_its_score(self):
        self.config.runner.kind = "command"
        self.config.eval_command = []
        self.config.runner.command = [sys.executable, "-c", """
import os
from pathlib import Path
result = Path(os.environ["NANORSI_RESULT"])
if Path("retried").exists():
    result.write_text('{"ok": true, "finished": true}')
else:
    Path("retried").touch()
    result.write_text('{"error": "model call failed"}')
    result.with_name("score.json").write_text('{"n_passed": 1, "n_criteria": 1}')
"""]
        result, rows = self.measure(retries=1)
        self.assertEqual((result.rewards, result.missing), ([], 1))
        original, retry = [Path(row["rollout"]["run_dir"]) for row in rows]
        self.assertTrue((original / "score.json").exists())
        self.assertFalse((retry / "score.json").exists())
