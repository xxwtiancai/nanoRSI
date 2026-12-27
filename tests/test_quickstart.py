"""First run, recovery and cost boundaries from the user's point of view."""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from nanorsi import cli, templates
from nanorsi.config import load
from nanorsi.ledger import Ledger
from nanorsi.session import BudgetExhausted, Session
from tests.test_loop import _cli, _events, _workspace


class QuickstartTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "my demo"

    def test_demo_runs_without_network_and_never_overwrites_a_workspace(self):
        output = io.StringIO()
        with patch("urllib.request.urlopen", side_effect=AssertionError("network")), contextlib.redirect_stdout(output):
            self.assertEqual(cli.main(["demo", str(self.root)]), 0)
        self.assertIn("scripted", output.getvalue().lower())
        self.assertIn("report.md", output.getvalue())
        report = json.loads((self.root / "reports/report.json").read_text())
        self.assertEqual(report["model"], "offline-demo")
        markdown = (self.root / "reports/report.md").read_text()
        self.assertIn("scripted", markdown.lower())
        self.assertIn("C = unavailable", markdown)
        self.assertEqual([row["winner"] for row in report["rounds"]], ["r0A"])
        self.assertIn("verify_before_done = true", (self.root / "harness.final/policy.toml").read_text())
        self.assertEqual([ev["S"] for ev in report["evaluations"] if ev["split"] == "test"], [0, 1])
        ledger = Ledger(self.root / ".nanorsi/ledger.jsonl")
        count = ledger.verify()
        self.assertEqual(_cli(["demo", str(self.root)])[0], 1)
        self.assertEqual(ledger.verify(), count)

    def test_demo_launcher_works_outside_checkout_without_install(self):
        source = Path(__file__).resolve().parents[1]
        proc = subprocess.run([sys.executable, "-I", "-S", str(source / "demo.py")], cwd=self.root.parent,
                              capture_output=True, check=False, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue((self.root.parent / "nano-demo/reports/report.md").is_file())

    def test_run_resumes_after_budget_stop_and_does_not_repeat_test(self):
        root = _workspace(self, ("budget", "max_rollouts", 2))
        args = ["run", "--workspace", str(root)]
        code, _, error = _cli(args)
        self.assertEqual(code, 1)
        self.assertIn("budget", error)
        self.assertFalse(_events(root, "freeze"))
        path = root / "nanorsi.toml"
        path.write_text(cli._set_key(path.read_text(), "budget", "max_rollouts", 60))
        code, out, err = _cli(args)
        self.assertEqual(code, 0, err)
        self.assertIn("report.md", out)
        self.assertEqual(len(_events(root, "freeze")), 1)
        self.assertEqual(_cli(args)[0], 0)
        self.assertEqual(len([e for e in _events(root, "eval") if e["split"] == "test"]), 2)
        self.assertEqual(len(_events(root, "reserved")), 40)

    def test_failed_first_run_can_be_configured_from_another_directory(self):
        templates.render(self.root, goal="g")
        common = ["--workspace", str(self.root)]
        self.assertEqual(_cli(["evolve", *common])[0], 1)
        self.assertFalse(_events(self.root, "configured"))
        key = self.root.parent / "key"
        key.write_text("example")
        with contextlib.chdir(self.root.parent):
            result = _cli(["configure", *common, "--model", "offline", "--base-url",
                           "http://localhost:8000/v1", "--api-key-file", "key"])
        self.assertEqual(result[0], 0, result)
        self.assertEqual(Path(load(self.root).model.api_key_file), key.resolve())

    def test_budget_reservations_are_atomic(self):
        root = _workspace(self, ("budget", "max_rollouts", 1))
        session = Session(load(root), None, root)
        original = session.ledger.append

        def delayed(*args, **kwargs):
            time.sleep(0.02)
            return original(*args, **kwargs)

        start = threading.Barrier(4)

        def spend(i):
            start.wait(timeout=10)
            try:
                session.rollout({"task_id": str(i)}, {}, "base", root)
                return True
            except BudgetExhausted:
                return False

        with patch.object(session.ledger, "append", delayed), patch("nanorsi.runner.run"), ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(spend, range(4))), 1)
        self.assertEqual(session.ledger.verify(), 1)

    def test_doctor_fails_when_a_required_file_is_missing(self):
        templates.render(self.root, goal="simple")
        (self.root / "search/constitution.md").unlink()
        code, _, error = _cli(["doctor", "--workspace", str(self.root)])
        self.assertEqual(code, 1)
        self.assertIn("constitution.md", error)

    def test_resume_checks_settings_and_recovers_missing_export(self):
        root = _workspace(self, ("evolve", "rounds", 1))
        args = ["--workspace", str(root)]
        self.assertEqual(_cli(["evolve", *args])[0], 0)
        config = root / "nanorsi.toml"
        original = config.read_text()
        config.write_text(original.replace("http://stub/v1", "http://changed/v1"))
        self.assertEqual(_cli(["freeze", *args])[0], 1)
        config.write_text(original)
        with patch("nanorsi.harness.write_tree", side_effect=OSError("full disk")):
            self.assertEqual(_cli(["freeze", *args])[0], 1)
        self.assertEqual(_cli(["run", *args])[0], 0)
        self.assertTrue((root / "harness.final/agent.py").is_file())
        self.assertEqual(len(_events(root, "freeze")), 1)

    def test_frozen_eval_missing_key_and_missing_verdict_remain_recoverable(self):
        root = _workspace(self, ("evolve", "rounds", 1))
        args = ["--workspace", str(root)]
        for command in ["evolve", "freeze"]:
            self.assertEqual(_cli([command, *args])[0], 0)
        before = len(_events(root, "reserved"))
        with contextlib.redirect_stderr(io.StringIO()), patch("urllib.request.urlopen", side_effect=AssertionError):
            self.assertEqual(cli.main(["run", *args]), 1)
        self.assertEqual(len(_events(root, "reserved")), before)
        with patch("nanorsi.evaluate._score", return_value=None):
            code, _, error = _cli(["run", *args])
            self.assertEqual(code, 1)
            self.assertIn("ungraded", error)
        self.assertFalse([row for row in _events(root, "eval") if row["split"] == "test"])
        self.assertEqual(_cli(["run", *args])[0], 0)
        self.assertEqual(len([row for row in _events(root, "eval") if row["split"] == "test"]), 2)

    def test_create_and_run_shortcut_checks_inputs_and_preserves_existing_work(self):
        key = self.root.parent / "outside"
        key.write_text("example")
        run = ["run", "--workspace", str(self.root)]
        create = [*run, "--model", "example", "--base-url", "http://localhost/v1", "--api-key-file", str(key)]
        self.assertEqual(_cli(create[:-2])[0], 1)
        self.assertFalse(self.root.exists())
        code, out, error = _cli(create)
        self.assertEqual(code, 0, error)
        self.assertIn("report.md", out)
        self.assertEqual(len(_events(self.root, "freeze")), 1)
        self.assertEqual(_cli(create)[0], 1)
        self.assertEqual(_cli(run)[0], 0)
        self.assertEqual(len(_events(self.root, "freeze")), 1)
