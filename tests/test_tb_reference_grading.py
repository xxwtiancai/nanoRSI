"""The reference agent's grading rule, as published with the Terminal-Bench study: a trial that passed
is graded whatever else its logs say; one that did not pass is graded only when the verifier ran, the
host stayed awake and the model endpoint answered; and the first graded trial of a task stands."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

STUDY = Path(__file__).resolve().parents[1] / "examples" / "results" / "terminal-bench-v0.6"
spec = importlib.util.spec_from_file_location("tb_reference_grading", STUDY / "terminus2_grade.py")
grading = importlib.util.module_from_spec(spec)
spec.loader.exec_module(grading)
RUNNER = grading.runner()


def _trial(job: Path, task: str, reward, output: str = "", exception: str = "") -> None:
    """What Harbor leaves behind for one trial: result.json and the verifier's own output."""
    trial = job / "job" / f"{task}__1"
    (trial / "verifier").mkdir(parents=True)
    result = {"task_name": f"terminal-bench/{task}",
              "verifier_result": {"rewards": {"reward": reward}} if reward is not None else None}
    if exception:
        result["exception_info"] = {"exception_type": exception}
    (trial / "result.json").write_text(json.dumps(result), encoding="utf-8")
    (trial / "verifier" / "test-stdout.txt").write_text(output, encoding="utf-8")


def _grade(*trials: tuple) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        jobs = []
        for number, trial in enumerate(trials):
            job = Path(tmp) / str(number)
            _trial(job, *trial)
            jobs.append(job)
        return grading.grade(jobs, RUNNER)


class ReferenceGradingTests(unittest.TestCase):
    def test_a_pass_is_graded_whatever_else_its_logs_say(self):
        self.assertEqual(_grade(("t", 1.0, "E: Could not get lock /var/lib/dpkg/lock-frontend\n6 passed")), {"terminal-bench/t": {"reward": 1.0}})

    def test_a_zero_is_graded_only_when_nothing_but_the_agent_can_be_blamed(self):
        self.assertEqual(_grade(("t", 0.0, "6 failed"))["terminal-bench/t"], {"reward": 0.0})
        self.assertEqual(_grade(("t", 0.0, "Agent execution timed out", "AgentTimeoutError"))["terminal-bench/t"], {"reward": 0.0})
        for output, exception in (("uvx: command not found", ""), ("", "RateLimitError")):
            self.assertIsNone(_grade(("t", 0.0, output, exception))["terminal-bench/t"]["reward"], (output, exception))

    def test_the_first_graded_trial_of_a_task_stands(self):
        self.assertEqual(_grade(("t", 0.0, "6 failed"), ("t", 1.0, "6 passed"))["terminal-bench/t"], {"reward": 0.0})
        self.assertEqual(_grade(("t", 0.0, "uvx: command not found"), ("t", 1.0, "6 passed"))["terminal-bench/t"], {"reward": 1.0})


if __name__ == "__main__":
    unittest.main()
