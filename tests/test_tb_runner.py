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
assert spec is not None and spec.loader is not None
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def _trial(jobs: Path, reward, verifier_output: str, agent: dict | None = None) -> None:
    """What Harbor leaves behind: result.json plus the verifier's own output and the agent's own result."""
    root = jobs / "trial" / "task__id"
    (root / "verifier").mkdir(parents=True)
    (root / "agent").mkdir()
    verifier = {"rewards": {"reward": reward}} if reward is not None else None
    (root / "result.json").write_text(json.dumps({"verifier_result": verifier}), encoding="utf-8")
    (root / "verifier" / "test-stdout.txt").write_text(verifier_output, encoding="utf-8")
    (root / "agent" / "trajectory.md").write_text("trajectory", encoding="utf-8")
    if agent is not None:
        (root / "agent" / "nano-result.json").write_text(json.dumps(agent), encoding="utf-8")


class TerminalBenchRunnerTests(unittest.TestCase):
    def test_a_command_is_ended_by_the_container_itself(self):
        bounded = runner.bounded("echo 'a b'; sleep 100", 300)
        self.assertEqual(bounded, "timeout -k 5 300 bash -c " + shlex.quote("echo 'a b'; sleep 100"))
        self.assertEqual(shlex.split(bounded), ["timeout", "-k", "5", "300", "bash", "-c", "echo 'a b'; sleep 100"])

    def test_the_cached_uv_is_used_only_when_exactly_one_version_is_cached(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            self.assertEqual(runner.uv_seed(cache), "")
            for version in ("0.9.5", "0.8.4"):
                (cache / "uv" / version).mkdir(parents=True)
                (cache / "uv" / version / "uv").write_text("binary")
                self.assertEqual(runner.uv_seed(cache), str(cache / "uv" / version) if version == "0.9.5" else "")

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
                _trial(jobs, *attempt)
                return ""

            with mock.patch.dict(os.environ, {"NANORSI_REQUEST": str(request)}), mock.patch.object(runner, "_harbor", harbor):
                self.assertEqual(runner.main(), 0)
            score, marker, tests = run_dir / "score.json", run_dir / "infra-failure.txt", run_dir / "verifier.txt"
            return ((json.loads(score.read_text()) if score.is_file() else None), calls,
                    (marker.read_text() if marker.is_file() else None), tests.read_text() if tests.is_file() else None)

    def test_a_graded_trial_is_never_repeated(self):
        for reward in (1.0, 0.0):
            with self.subTest(reward=reward):
                score, calls, marker, _tests = self._run([(reward, "tests ran")])
                self.assertEqual((calls, score["reward"], marker), (["harbor"], reward, None))

    def test_an_ungraded_trial_gets_one_fresh_trial(self):
        score, calls, marker, _tests = self._run([(None, DOWNLOAD_FAILED), (0.0, "tests ran")])
        self.assertEqual((calls, score["n_passed"], marker), (["harbor", "harbor-2"], 0, None))  # a graded zero stands

    def test_two_infra_flakes_leave_the_rollout_ungraded(self):
        score, calls, marker, _tests = self._run([(None, DOWNLOAD_FAILED), (None, "uvx: command not found")])
        self.assertEqual((calls, score, marker), (["harbor", "harbor-2"], None, "uvx: command not found"))

    def test_a_pass_is_graded_whatever_else_the_logs_say(self):
        """The reference line met a verifier whose tests all passed beside a package-manager lock it never needed."""
        score, calls, marker, tests = self._run([(1.0, "E: Could not get lock /var/lib/dpkg/lock-frontend\n6 passed")])
        self.assertEqual((calls, score["n_passed"], marker), (["harbor"], 1, None))
        self.assertEqual(tests, "E: Could not get lock /var/lib/dpkg/lock-frontend\n6 passed")  # kept for the analyst

    PREAMBLE = "Get:1 http://archive.ubuntu.com/ubuntu noble InRelease [256 kB]\nE: Failed to fetch http://archive.ubuntu.com/ubuntu/dists/noble/InRelease  502  Bad Gateway\n"
    TESTS = "============================= test session starts ==============================\n"

    def test_warning_flood_preserves_diagnostics_and_summary_without_copying_test_source(self):
        failure = "===== FAILURES =====\n>   assert actual == expected\nE   AssertionError: mismatch\nE     Extra row\n"
        warnings = "===== warnings summary =====\n" + "DeprecationWarning: old API\n" * 600
        summary = "===== short test summary info =====\nFAILED task - AssertionError\n===== 1 failed =====\n"
        raw = self.PREAMBLE + self.TESTS + failure + warnings + summary
        score, calls, marker, excerpt = self._run([(0.0, raw)])
        self.assertEqual((calls, score["reward"], marker), (["harbor"], 0.0, None))
        self.assertIn("E   AssertionError: mismatch\nE     Extra row", excerpt)
        self.assertNotIn("assert actual == expected", excerpt)
        self.assertTrue(excerpt.endswith(summary))
        self.assertLessEqual(len(excerpt), 12_000)

    def test_very_long_diagnostics_leave_room_for_the_final_verdict(self):
        raw = (self.TESTS + "===== FAILURES =====\nE   AssertionError: " + "x" * 16_000 +
               "\n===== warnings summary =====\n" + "warning\n" * 2000 +
               "===== short test summary info =====\nFAILED task\n")
        score, calls, marker, excerpt = self._run([(0.0, raw)])
        self.assertEqual((calls, score["reward"], marker), (["harbor"], 0.0, None))
        self.assertIn("E   AssertionError:", excerpt)
        self.assertTrue(excerpt.endswith("FAILED task\n"))
        self.assertLessEqual(len(excerpt), 12_000)

    def test_unrelated_long_logs_keep_their_tail_and_infra_checks_use_full_output(self):
        raw = "E   not a pytest result\n" + "warning\n" * 2000
        self.assertEqual(self._run([(0.0, raw)])[3], raw[-12_000:])
        failure = self.TESTS + "E: Failed to fetch package\n" + raw
        score, calls, marker, _ = self._run([(0.0, failure)] * 2)
        self.assertEqual((calls, score, marker), (["harbor", "harbor-2"], None, "E: Failed to fetch"))

    def test_incomplete_pytest_sections_do_not_displace_the_tail(self):
        failed = self.TESTS + "===== FAILURES =====\nE   AssertionError: mismatch\n"
        warnings = "===== warnings summary =====\n" + "warning\n" * 2000
        summary = "===== short test summary info =====\nFAILED task\n"
        for raw in (failed + warnings, self.TESTS + warnings + summary, failed + summary,
                    failed + "context\n" * 2000 + summary):
            with self.subTest(size=len(raw)):
                self.assertEqual(self._run([(0.0, raw)])[3], raw[-12_000:])

    def test_a_tests_phase_package_fetch_failure_is_not_a_zero(self):
        """git-multibranch, first v0.7 pilot: the test installs `expect` under `set -e`, the mirror answered 502, the
        script stopped before its first check and the trial was graded zero against the harness."""
        inside = self.TESTS + "E: Unable to fetch some archives, maybe run apt-get update or try with --fix-missing?\nFAILED ../tests/test_outputs.py::t - AssertionError"
        score, calls, marker, _tests = self._run([(0.0, self.PREAMBLE + inside), (0.0, self.TESTS + "1 failed")])
        self.assertEqual((calls, score["n_passed"], marker), (["harbor", "harbor-2"], 0, None))  # the fresh trial's zero stands
        score, calls, marker, tests = self._run([(0.0, inside), (0.0, inside)])
        self.assertEqual((calls, score, marker), (["harbor", "harbor-2"], None, "E: Unable to fetch some archives"))
        self.assertIn("Unable to fetch", tests)  # kept for the analyst, like every other word the verifier said
        score, calls, marker, _tests = self._run([(1.0, inside)])
        self.assertEqual((calls, score["n_passed"], marker), (["harbor"], 1, None))  # a pass is a pass

    def test_a_preamble_fetch_failure_does_not_void_a_graded_zero(self):
        """The test script's own preamble fetches `curl` to install uv; the uv is seeded, so a 502 there costs nothing,
        and three of the four apt errors in that pilot's baseline were exactly this, in front of genuine failures."""
        genuine = self.TESTS + "PASSED ../tests/test_outputs.py::test_a\nFAILED ../tests/test_outputs.py::test_b\n1 failed, 5 passed in 13.30s"
        score, calls, marker, _tests = self._run([(0.0, self.PREAMBLE + genuine)])
        self.assertEqual((calls, score["n_passed"], marker), (["harbor"], 0, None))
        score, calls, marker, _tests = self._run([(0.0, "no pytest header here\n" + "E: Unable to fetch some archives\n")])
        self.assertEqual((calls, score["n_passed"], marker), (["harbor"], 0, None))  # not a layout this reads: graded as it stands

    def test_a_trial_frozen_by_a_sleeping_host_is_not_a_score(self):
        """Harbor still runs the verifier on the container the agent left; a zero from a frozen trial is not a measurement."""
        slept = {"finished": False, "error": f"{runner.HOST_SLEPT} (412 s)"}
        score, calls, marker, _tests = self._run([(0.0, "tests ran", slept), (1.0, "tests ran")])
        self.assertEqual((calls, score["n_passed"], marker), (["harbor", "harbor-2"], 1, None))
        score, calls, marker, _tests = self._run([(0.0, "tests ran", slept), (0.0, "tests ran", slept)])
        self.assertEqual((calls, score, marker), (["harbor", "harbor-2"], None, runner.HOST_SLEPT))


if __name__ == "__main__":
    unittest.main()
