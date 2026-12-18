"""The Terminal-Bench runner's grading discipline, without Harbor: a trial whose verifier could
not run, or whose host went to sleep while the agent worked, is left ungraded and gets exactly
one fresh trial; a graded trial — pass or fail — is never repeated, so the retry cannot shop for
a better result."""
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


def _trial(jobs: Path, reward, verifier_output: str, agent: dict | None = None) -> None:
    """What Harbor leaves behind: result.json plus the verifier's own output and the agent's own result
    (every trial whose agent ran leaves one)."""
    root = jobs / "trial" / "task__id"
    (root / "verifier").mkdir(parents=True)
    (root / "agent").mkdir()
    verifier = {"rewards": {"reward": reward}} if reward is not None else None
    (root / "result.json").write_text(json.dumps({"verifier_result": verifier}), encoding="utf-8")
    (root / "verifier" / "test-stdout.txt").write_text(verifier_output, encoding="utf-8")
    (root / "agent" / "trajectory.md").write_text("trajectory", encoding="utf-8")
    (root / "agent" / "nano-result.json").write_text(json.dumps(agent or {"finished": True, "steps": 3}), encoding="utf-8")


class TerminalBenchRunnerTests(unittest.TestCase):
    def test_a_command_is_ended_by_the_container_itself(self):
        bounded = runner.bounded("echo 'a b'; sleep 100", 300)
        self.assertEqual(bounded, "timeout -k 5 300 bash -c " + shlex.quote("echo 'a b'; sleep 100"))
        self.assertEqual(shlex.split(bounded), ["timeout", "-k", "5", "300", "bash", "-c", "echo 'a b'; sleep 100"])

    def test_a_sleeping_host_shows_as_a_jump_between_the_two_clocks(self):
        awake = runner.Awake()
        self.assertLess(abs(awake.gap()), 1)
        self.assertEqual(awake.slept(), "")
        real_time = runner.time.time
        with mock.patch.object(runner.time, "time", lambda: real_time() + 600):  # the wall clock moved on; monotonic did not
            self.assertGreater(awake.gap(), 599)
            self.assertTrue(awake.slept().startswith(runner.HOST_SLEPT))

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
                attempt = attempts[len(calls) - 1]
                _trial(jobs, *attempt[:2], agent=attempt[2] if len(attempt) > 2 else None)  # None: an agent that ran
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

    def test_a_rollout_that_took_no_step_is_not_a_score(self):
        """Zero steps and no `done` means the agent never acted — the endpoint, the container or the upload failed.
        Harbor still runs the verifier, and its zero would go against a harness that never ran."""
        silent = {"finished": False, "steps": 0, "error": "Agent execution timed out after 900.0 seconds"}
        score, calls, marker = self._run([(0.0, "tests ran", silent), (0.0, "tests ran")])
        self.assertEqual((calls, score["n_passed"], marker), (["harbor", "harbor-2"], 0, None))  # a real zero after a real retry stands
        score, calls, marker = self._run([(0.0, "tests ran", silent), (0.0, "tests ran", silent)])
        self.assertEqual((calls, score, marker), (["harbor", "harbor-2"], None, runner.NO_STEP))

    def test_a_trial_frozen_by_a_sleeping_host_is_not_a_score(self):
        """Harbor still runs the verifier on the container the agent left; a zero from a frozen trial is not a measurement."""
        slept = {"finished": False, "error": f"{runner.HOST_SLEPT} (412 s)"}
        score, calls, marker = self._run([(0.0, "tests ran", slept), (1.0, "tests ran")])
        self.assertEqual((calls, score["n_passed"], marker), (["harbor", "harbor-2"], 1, None))
        score, calls, marker = self._run([(0.0, "tests ran", slept), (0.0, "tests ran", slept)])
        self.assertEqual((calls, score, marker), (["harbor", "harbor-2"], None, runner.HOST_SLEPT))


if __name__ == "__main__":
    unittest.main()
