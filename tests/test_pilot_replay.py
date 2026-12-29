"""The published pilot should teach selection without a model or held-out feedback."""
import contextlib
import io
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from nanorsi import harness
from nanorsi.ledger import Ledger

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "examples/results/terminal-bench-v0.7"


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

    def test_freeze_digest_must_match_the_selected_job(self):
        next(r for r in self.rows if r["event"] == "freeze")["tree_digest"] = "wrong"
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, "winner"):
            self.script["replay"](self.rows)

    def test_every_published_split_matches_the_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = shutil.copytree(PILOT, Path(tmp) / "pilot")
            main = runpy.run_path(str(copy / "collect.py"))["main"]
            for split, names in (("train", ["x"]), ("val", ["x"]), ("test", ["x"]), ("holdout", ["x"]), ("holdout", "")):
                data = json.loads((PILOT / "split.json").read_text(encoding="utf-8"))
                data["splits"][split] = names
                (copy / "split.json").write_text(json.dumps(data), encoding="utf-8")
                with (self.subTest(split=split), contextlib.redirect_stdout(io.StringIO()),
                      self.assertRaisesRegex(ValueError, "split")):
                    main()


class ReplayCommandTests(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.repo = self.work / "checkout"
        for folder in ("src/nanorsi", "examples/results/terminal-bench-v0.7", "examples/benchmarks/terminal_bench"):
            shutil.copytree(ROOT / folder, self.repo / folder, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copyfile(ROOT / "replay.py", self.repo / "replay.py")
        self.adapter = self.repo / "examples/benchmarks/terminal_bench"
        self.output = self.work / "selected agent"

    def invoke(self, *args, ok=True, git=True):
        env = os.environ.copy()
        if not git:
            env["PATH"] = ""
        result = subprocess.run([sys.executable, "-IS", self.repo / "replay.py", *args],
                                cwd=self.work, check=False, capture_output=True, encoding="utf-8", env=env, timeout=15)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result.stdout if ok else result.stderr

    def test_replay_outside_the_checkout_matches_collect_without_git_or_writes(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            runpy.run_path(str(PILOT / "collect.py"))["main"]()
        before = sorted(self.work.rglob("*"))
        self.assertEqual(self.invoke(git=False), out.getvalue())
        self.assertEqual(sorted(self.work.rglob("*")), before)

    def test_export_matches_the_frozen_tree_and_never_overwrites_a_directory(self):
        before = harness.read_tree(self.adapter / "harness")
        self.invoke("--export", self.output.name)
        frozen = next(r for r in Ledger(PILOT / "ledger.jsonl").events() if r["event"] == "freeze")
        tree = harness.read_tree(self.output)
        self.assertEqual(len(tree), 7)
        self.assertEqual(harness.digest(tree), frozen["tree_digest"])
        self.assertEqual(harness.read_tree(self.adapter / "harness"), before)
        marker = self.output / "agent.py"
        marker.write_text("my changes", encoding="utf-8")
        self.invoke("--export", self.output, ok=False)
        self.assertEqual(marker.read_text(encoding="utf-8"), "my changes")

    def test_missing_git_or_ledger_cannot_create_a_partial_export(self):
        self.assertIn("Git", self.invoke("--export", self.output, git=False, ok=False))
        (self.repo / PILOT.relative_to(ROOT) / "ledger.jsonl").unlink()
        self.assertIn("ledger", self.invoke("--export", self.output, ok=False))
        self.assertFalse(self.output.exists())

    def test_modified_seed_or_applicable_but_wrong_patch_creates_no_export(self):
        prompt = self.adapter / "harness/memory.md"
        original = prompt.read_bytes()
        prompt.write_text("changed", encoding="utf-8")
        self.assertIn("seed", self.invoke("--export", self.output, ok=False).lower())
        self.assertFalse(self.output.exists())
        prompt.write_bytes(original)
        patch = self.adapter / "variants/glm53-r1b.patch"
        text = patch.read_text(encoding="utf-8").replace("+verify_before_done = true", "+verify_before_done = false")
        patch.write_text(text, encoding="utf-8")
        self.assertIn("digest", self.invoke("--export", self.output, ok=False).lower())
        self.assertFalse(self.output.exists())
