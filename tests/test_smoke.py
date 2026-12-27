"""The shipped smoke benchmark is verified in both directions: an empty sandbox must fail
every task and the reference solution must pass every check. A check that passes a
vacuous sandbox or that no correct work can satisfy is a broken benchmark."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests._solutions import SOLUTIONS

TEMPLATE = Path(__file__).resolve().parents[1] / "src" / "nanorsi" / "templates" / "default"


def _checks(task_id: str, sandbox: Path) -> list[list]:
    proc = subprocess.run([sys.executable, str(TEMPLATE / "tasks" / task_id / "check.py"), str(sandbox)],
                          capture_output=True, check=False, text=True)
    try:
        return json.loads(proc.stdout.strip().splitlines()[-1])["checks"]
    except (ValueError, IndexError, KeyError):
        return [["the check script crashed", False]]


class SmokeBenchmarkTests(unittest.TestCase):
    def test_every_task_fails_empty_and_passes_its_reference_solution(self):
        manifest = json.loads((TEMPLATE / "tasks" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(task["task_id"] for task in manifest["tasks"]), sorted(SOLUTIONS))
        for task in manifest["tasks"]:
            with self.subTest(task=task["task_id"]), tempfile.TemporaryDirectory() as tmp:
                sandbox = Path(tmp) / "sb"
                sandbox.mkdir()
                subprocess.run(["bash", "-c", task["setup"]], cwd=str(TEMPLATE), check=True,
                               env={**os.environ, "NANORSI_SANDBOX": str(sandbox)})
                empty = _checks(task["task_id"], sandbox)
                self.assertTrue(empty, "the check produced no verdict")
                self.assertTrue(any(not ok for _name, ok in empty), "an empty sandbox must not pass")
                proc = subprocess.run(["bash", "-c", SOLUTIONS[task["task_id"]]], cwd=str(sandbox), capture_output=True, check=False, text=True)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                solved = _checks(task["task_id"], sandbox)
                self.assertEqual([name for name, ok in solved if not ok], [])


if __name__ == "__main__":
    unittest.main()
