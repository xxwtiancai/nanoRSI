"""The published pilot should teach selection without a model or held-out feedback."""
import contextlib
import io
import runpy
import unittest
from pathlib import Path

from nanorsi.ledger import Ledger

PILOT = Path(__file__).resolve().parents[1] / "examples/results/terminal-bench-v0.7"


class PilotReplayTests(unittest.TestCase):
    def setUp(self):
        self.rows = Ledger(PILOT / "ledger.jsonl").events()
        self.script = runpy.run_path(str(PILOT / "collect.py"))

    def test_reconstructs_search_without_test_scores(self):
        rows = [r for r in self.rows if r.get("split") != "test"]
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.script["replay"](rows)
        text = out.getvalue()
        self.assertIn("sparql-university", text)
        self.assertIn("regex-log", text)
        self.assertIn("seed -> r0B -> r1B", text)
        self.assertIn("180,874", text)
        self.assertIn("142,479", text)

    def test_rejects_recorded_winner_that_disagrees_with_the_selector(self):
        first = next(r for r in self.rows if r["event"] == "round")
        first["winner"] = "r0A"
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, "winner"):
            self.script["replay"](self.rows)

    def test_held_out_costs_are_totals_for_each_task(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.script["main"]()
        lines = out.getvalue().splitlines()
        invoices = next(line for line in lines if "financial-document-processor" in line)
        self.assertIn("602,790", invoices)
        self.assertIn("688,635", invoices)
        self.assertIn("5/8 (62.5%)", out.getvalue())
        self.assertIn("7/8 (87.5%)", out.getvalue())

    def test_missing_training_slot_cannot_be_filled_with_a_test_result(self):
        first = next(r for r in self.rows if r["event"] == "scored")
        first["split"] = "test"
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, "training"):
            self.script["replay"](self.rows)
