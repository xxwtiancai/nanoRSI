"""The Terminal-Bench runner's grading discipline, without Harbor: a trial whose verifier could
not run is left ungraded and gets exactly one fresh trial; a graded trial — pass or fail —
is never repeated, so the retry cannot shop for a better result."""
import importlib.util
import json
import os
import shlex
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RUNNER = Path(__file__).resolve().parents[1] / "examples" / "benchmarks" / "terminal_bench" / "runner.py"
DOWNLOAD_FAILED = "curl: (56) failed to download https://github.com/astral-sh/uv"
spec = importlib.util.spec_from_file_location("tb_runner", RUNNER)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def _trial(jobs: Path, reward, verifier_output: str) -> None:
    """What Harbor leaves behind: result.json plus the verifier's own output."""
    root = jobs / "trial" / "task__id"
    (root / "verifier").mkdir(parents=True)
    (root / "agent").mkdir()
    verifier = {"rewards": {"reward": reward}} if reward is not None else None
    (root / "result.json").write_text(json.dumps({"verifier_result": verifier}), encoding="utf-8")
    (root / "verifier" / "test-stdout.txt").write_text(verifier_output, encoding="utf-8")
    (root / "agent" / "trajectory.md").write_text("trajectory", encoding="utf-8")


class TerminalBenchRunnerTests(unittest.TestCase):
    def test_a_command_is_ended_by_the_container_itself(self):
        bounded = runner.bounded("echo 'a b'; sleep 100", 300)
        self.assertEqual(bounded, "timeout -k 5 300 bash -c " + shlex.quote("echo 'a b'; sleep 100"))
        self.assertEqual(shlex.split(bounded), ["timeout", "-k", "5", "300", "bash", "-c", "echo 'a b'; sleep 100"])

    def _run(self, attempts: list[tuple]) -> tuple:
        """(score or None, Harbor job directory names, infra marker text or None), read before the temporary dir goes."""
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "run"
            run_dir.mkdir()
            request = Path(tmp) / "request.json"
            task = {"extra": {"task_dir": "/task", "agent_timeout_s": 900}}
            request.write_text(json.dumps({"task": task, "harness_dir": "/h", "output_dir": str(run_dir), "label": "x"}), encoding="utf-8")
            calls: list[str] = []

            def harbor(jobs: Path, env: dict, task_dir: str, budget: int) -> str:
                calls.append(jobs.name)
                _trial(jobs, *attempts[len(calls) - 1])
                return ""

            with mock.patch.dict(os.environ, {"NANORSI_REQUEST": str(request)}), mock.patch.object(runner, "_harbor", harbor):
                self.assertEqual(runner.main(), 0)
            score, marker = run_dir / "score.json", run_dir / "infra-failure.txt"
            return (json.loads(score.read_text()) if score.is_file() else None), calls, (marker.read_text() if marker.is_file() else None)

    def test_a_graded_trial_is_never_repeated(self):
        for reward in (1.0, 0.0):
            with self.subTest(reward=reward):
                score, calls, marker = self._run([(reward, "tests ran")])
                self.assertEqual((calls, score["reward"], marker), (["harbor"], reward, None))

    def test_an_ungraded_trial_gets_one_fresh_trial(self):
        score, calls, marker = self._run([(None, DOWNLOAD_FAILED), (0.0, "tests ran")])
        self.assertEqual((calls, score["n_passed"], marker), (["harbor", "harbor-2"], 0, None))  # a graded zero stands

    def test_two_infra_flakes_leave_the_rollout_ungraded(self):
        score, calls, marker = self._run([(None, DOWNLOAD_FAILED), (None, "uvx: command not found")])
        self.assertEqual((calls, score, marker), (["harbor", "harbor-2"], None, "uvx: command not found"))


if __name__ == "__main__":
    unittest.main()
