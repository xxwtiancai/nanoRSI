"""Exercise the offline course as a learner with only a clean copy of the lab."""
import json
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from nanorsi.ledger import Ledger

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "docs/tutorial/lab"
STUDY = ROOT / "examples/results/terminal-bench-v0.6"


class CourseTests(unittest.TestCase):
    def setUp(self):
        self.lab = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for path in LAB.iterdir():
            if path.suffix in (".py", ".json") and path.name != "my_rsi.py":
                shutil.copyfile(path, self.lab / path.name)

    def cli(self, *args, ok=True):
        result = subprocess.run([sys.executable, "-EBS", "-X", "utf8", *args], cwd=self.lab,
                                check=False, capture_output=True, encoding="utf-8", timeout=20)
        text = result.stdout + result.stderr
        self.assertEqual(result.returncode == 0, ok, text)
        self.assertNotIn("Traceback", text)
        return text

    def test_first_exercise_gives_a_hint_and_reference_finishes_all_ten(self):
        shutil.copyfile(self.lab / "starter.py", self.lab / "my_rsi.py")
        self.assertIn("补完 run", self.cli("check.py", "1", ok=False))
        output = self.cli("check.py", "10", "--reference")
        for number in range(1, 11):
            self.assertIn(f"OK {number:02}", output)

    def test_jump_solves_only_previous_lessons_and_preserves_student_work(self):
        self.cli("check.py", "4", "--jump")
        self.cli("check.py", "3")
        self.assertIn("propose", self.cli("check.py", "4", ok=False))
        student = self.lab / "my_rsi.py"
        saved = student.read_bytes()
        self.cli("check.py", "5", "--jump", ok=False)
        self.assertEqual(student.read_bytes(), saved)

    def test_resume_keeps_completed_trials_and_refuses_a_different_experiment(self):
        cmd = ("run.py", "--out", "trial", "--reference")
        ledger = self.lab / "trial/ledger.jsonl"
        self.cli(*cmd, "--control", "--stop-after", "1")
        started = ledger.read_bytes()
        self.assertEqual(json.loads(started.splitlines()[-1])["event"], "round")
        self.cli(*cmd, ok=False)
        self.assertTrue((self.lab / "challenge.json").is_file())
        self.cli(*cmd, "--control", "--tasks", "challenge.json", ok=False)
        self.assertEqual(ledger.read_bytes(), started)
        self.cli(*cmd, "--control")
        finished = ledger.read_bytes()
        self.assertTrue(finished.startswith(started))
        self.cli(*cmd, "--control")
        self.assertEqual(ledger.read_bytes(), finished)
        self.check_run("trial", active=False)

    def test_only_active_revision_enables_retry_in_the_second_round(self):
        self.cli("run.py", "--out", "active", "--reference")
        self.check_run("active", active=True)

    def test_resume_rejects_changed_helpers_and_stale_comparisons(self):
        path = self.lab / "my_rsi.py"
        code = (self.lab / "reference.py").read_text(encoding="utf-8")
        path.write_text(code + "\ndef helper():\n    return 1\n", encoding="utf-8")
        cmd = ("run.py", "--out", "paused", "--control")
        self.cli(*cmd, "--stop-after", "1")
        path.write_text(code + "\ndef helper():\n    return 200\n", encoding="utf-8")
        self.cli(*cmd, ok=False)
        path.write_text(code, encoding="utf-8")
        self.cli("run.py", "--out", "final")
        before = (self.lab / "final/ledger.jsonl").read_bytes()
        path.write_text(code + "\ndef compare(seed, final):\n    return {}\n", encoding="utf-8")
        self.cli("run.py", "--out", "final", ok=False)
        self.assertEqual(before, (self.lab / "final/ledger.jsonl").read_bytes())

    def test_distinct_siblings_have_distinct_evidence(self):
        path = self.lab / "my_rsi.py"
        code = (self.lab / "reference.py").read_text(encoding="utf-8")
        path.write_text(code + '\ndef propose(traces):\n    return [{"verify": True}, {"retry": True}]\n',
                        encoding="utf-8")
        self.cli("run.py", "--control", "--out", "siblings")
        rows = [json.loads(line) for line in (self.lab / "siblings/ledger.jsonl").read_text().splitlines()]
        train = [r for r in rows if r.get("split") == "train"]
        self.assertEqual(len({row["path"] for row in train}), len(train))
        self.assertEqual(len({row["label"] for row in train}), 4)

    def test_capstone_removes_advantage_when_file_is_wrong(self):
        tasks = json.loads((self.lab / "challenge.json").read_text())
        for row in tasks:
            if row["split"] == "test" and row["behavior"] == "invalid":
                row["behavior"] = "wrong"
        (self.lab / "wrong.json").write_text(json.dumps(tasks))
        for name, options in [("fixed", ["--control"]), ("adaptive", [])]:
            self.cli("run.py", "--out", name, "--tasks", "wrong.json", "--reference", *options)
            result = json.loads((self.lab / name / "report.json").read_text())
            self.assertEqual(sum(r[0] for r in result["frozen"].values()), 1)

    def check_run(self, name, active):
        out = self.lab / name
        rows = [json.loads(line) for line in (out / "ledger.jsonl").read_text(encoding="utf-8").splitlines()]
        events = [r["event"] for r in rows]
        self.assertEqual([e for e in events if e != "trial"], ["configured", "round", "round", "freeze", "report"])
        first, second = [r for r in rows if r["event"] == "round"]
        final = "r2" if active else "r1"
        self.assertEqual((first["number"], first["parent"], first["standing"]), (1, "seed", "r1"))
        self.assertEqual((second["number"], second["parent"], second["standing"]), (2, "r1", final))
        self.assertEqual(first["winner"], "r1")
        self.assertIn("selected", first["decisions"])
        self.assertEqual("selected" in second["decisions"], active)
        self.assertFalse(first["rules"]["retry_invalid"])
        self.assertEqual(first["next_rules"]["retry_invalid"], active)
        self.assertEqual(second["rules"], first["next_rules"])
        self.assertEqual(second["policy"], {"verify": True, "retry": active})

        trials = [r for r in rows if r["event"] == "trial"]
        keys = {(t["split"], t["label"], t["task"]) for t in trials}
        self.assertEqual(len(keys), len(trials))
        self.assertEqual([r["split"] for r in rows[events.index("freeze") + 1:] if r["event"] == "trial"], ["test"] * 4)
        tests = [r for r in trials if r["split"] == "test"]
        self.assertEqual(len(tests), 4)
        self.assertEqual([sum(r["reward"] for r in tests if r["label"] == label) for label in ("seed", final)],
                         [0, 2 if active else 1])
        report = json.loads((out / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["final"], final)
        self.assertEqual(report["train_trials"], 6 if active else 4)
        self.assertEqual(report["test_trials"], 4)
        self.assertEqual(len(trials), report["train_trials"] + report["test_trials"])
        self.assertEqual(report["actions"], sum(len(t["actions"]) for t in trials))
        self.assertEqual(report["model_calls"], 0)
        self.assertEqual(report["paired"], {"wins": 2 if active else 1, "ties": 0 if active else 1,
                                            "losses": 0, "excluded": [], "delta": 1 if active else 0.5})


class CourseHistoryTests(unittest.TestCase):
    def test_six_generations_match_the_published_validation_trials(self):
        history = runpy.run_path(str(LAB / "history06.py"))["HISTORY"]
        split = json.loads((STUDY / "split.json").read_text(encoding="utf-8"))["splits"]
        tasks = ["terminal-bench/" + task for task in split["val"]]
        self.assertEqual(len(history), 6)
        for arm, offset in (("recursive", 0), ("iterative", 3)):
            ledger = Ledger(STUDY / "records" / arm / "ledger.jsonl")
            ledger.verify()
            rows = ledger.events()
            scores = {(r["label"], r["task"]): r["reward"] if r["graded"] else None
                      for r in rows if r["event"] == "scored" and r["split"] == "val"}
            generations = [r for r in rows if r["event"] == "generation"]
            self.assertEqual([r["generation"] for r in generations], [1, 2, 3])
            for record in generations:
                number = record["generation"]
                name, parent, children, chosen = history[offset + number - 1]
                self.assertIn(arm, name)
                self.assertIn(str(record["seq"]), name)
                self.assertEqual(parent, tuple(scores[f"g{number}/parent", t] for t in tasks))
                for child, actual in zip(record["children"], children, strict=True):
                    label = f"g{number}/c{child['index']}"
                    self.assertEqual(actual, None if child.get("error") else tuple(scores[label, t] for t in tasks))
                self.assertEqual(f"g{number}/c{chosen}" if chosen is not None else None, record["chosen"])


class ReaderTests(unittest.TestCase):
    def test_project_overview_uses_both_readmes_and_preserves_the_course(self):
        site = LAB.parent / "site"
        compiled = (site / "data.js").read_text(encoding="utf-8")
        book = json.loads(compiled.split("const BOOK = ", 1)[1].strip().removesuffix(";"))
        for lang, suffix in (("zh", ".zh-CN"), ("en", "")):
            readme = (ROOT / f"README{suffix}.md").read_text(encoding="utf-8")
            self.assertIn("python3 replay.py --export ./r1B", book["project"][lang])
            self.assertTrue(readme.endswith(book["project"][lang]))
            self.assertEqual(len(book[lang]), 10)

    def test_offline_package_tracks_source_and_excludes_learner_work(self):
        import zipfile

        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "book.zip"
            subprocess.run([sys.executable, "-BS", str(LAB.parent / "build.py"),
                            "--check", "--bundle", str(target)], check=True, timeout=20)
            with zipfile.ZipFile(target) as book:
                self.assertIsNone(book.testzip())
                members = book.namelist()
                self.assertTrue(all("my_rsi.py" not in name and ".omx" not in name for name in members))
                self.assertIn("nanoRSI/index.html", members)
                self.assertIn("nanoRSI/assets/brand/pilot.svg", members)
                self.assertIn("nanoRSI/lab/check.py", members)
                self.assertIn("nanoRSI/tutorial/site/data.js", members)
                self.assertEqual(len([s for s in members if "/lessons/" in s and s.endswith(".md")]), 20)
