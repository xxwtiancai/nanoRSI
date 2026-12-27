"""The seed harness of the template, run as a candidate would run it: loaded from its directory
through `harness.load`, driven through `runner.Context`. And what the runner makes of a harness
whose code misbehaves."""
import itertools
import json
import shutil
import tempfile
import time
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from nanorsi import harness, runner
from nanorsi.config import load
from nanorsi.model import Model, ModelError
from nanorsi.runner import LocalShell
from nanorsi.templates import render

TEMPLATE = Path(__file__).resolve().parents[1] / "src" / "nanorsi" / "templates" / "default"
NAMES = itertools.count()


def _sandbox(test):
    tmp = Path(tempfile.mkdtemp())
    test.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
    return tmp


def _model(_test, replies):
    config = load(_template_workspace()).model
    seen = []

    def transport(payload):
        seen.append([dict(message) for message in payload["messages"]])  # like a real endpoint, the payload is serialised at call time
        reply = replies[len(seen) - 1] if len(seen) <= len(replies) else '{"tool": "done"}'
        return {"choices": [{"message": {"content": reply}}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
    return Model(config, api_key="k", transport=transport), seen


def _template_workspace() -> Path:
    original = Path(tempfile.gettempdir()) / "nanorsi-v07-template-test"
    if not (original / "nanorsi.toml").is_file():
        render(original, goal="g")
    return original


def _harness(test, policy=None, extra=None):
    """(the loaded loop, its directory): the template's seed harness with the given policy and files."""
    tree = harness.read_tree(TEMPLATE / "harness")
    values = {**tomllib.loads(tree["policy.toml"]), **(policy or {})}
    tree["policy.toml"] = "\n".join(f"{key} = {json.dumps(value)}" for key, value in values.items()) + "\n"
    tree.update(extra or {})
    directory = harness.write_tree(tree, _sandbox(test) / "harness")
    return harness.load(directory, f"test{next(NAMES)}"), directory


def _run(module, directory, model, cwd, budget=600):
    return module.run(runner.Context("say hello", str(directory), budget, model, LocalShell(cwd), lambda note: None))


class SeedHarnessTests(unittest.TestCase):
    def test_write_read_edit_done_on_a_real_shell(self):
        loop, directory = _harness(self)
        model, _seen = _model(self, [
            '{"tool": "write", "path": "notes.txt"}\n```text\nhello world\nhello there\n```',
            '{"tool": "read", "path": "notes.txt"}',
            '{"tool": "edit", "path": "notes.txt"}\n```text\nhello world\n```\n```text\nhello mars\n```',
            '{"tool": "done"}'])
        cwd = _sandbox(self)
        result = _run(loop, directory, model, cwd)
        self.assertEqual((result.finished, result.steps, result.error), (True, 4, ""))
        self.assertEqual((cwd / "notes.txt").read_text(), "hello mars\nhello there\n")
        self.assertIn("[exit 0]\nhello world\nhello there", result.trajectory)
        self.assertEqual(result.usage["calls"], 4)

    def test_edit_must_match_exactly_once_and_reports_errors(self):
        loop, directory = _harness(self)
        cwd = _sandbox(self)
        (cwd / "a.txt").write_text("x\nx\n", encoding="utf-8")
        model, _seen = _model(self, ['{"tool": "edit", "path": "a.txt"}\n```text\nx\n```\n```text\ny\n```',
                                      '{"tool": "edit", "path": "missing.txt"}\n```text\nx\n```\n```text\ny\n```',
                                      '{"tool": "write", "path": "b.txt"}', '{"tool": "done"}'])
        result = _run(loop, directory, model, cwd)
        self.assertIn("matches 2 times", result.trajectory)
        self.assertIn("cannot read missing.txt", result.trajectory)
        self.assertIn("exactly one fenced block", result.trajectory)
        self.assertEqual((cwd / "a.txt").read_text(), "x\nx\n")

    def test_a_harness_directory_that_is_not_there_is_an_error_and_not_the_defaults(self):
        """A loop that quietly fell back to its defaults ran every real Terminal-Bench trial of v0.7's first day
        without the harness's prompts: the directory it had been handed existed only inside the container."""
        model, _seen = _model(self, ['{"tool": "bash", "cmd": "echo hi"}'])
        with tempfile.TemporaryDirectory() as tmp:
            seed, _directory = _harness(self)
            with self.assertRaisesRegex(FileNotFoundError, "nowhere"):
                seed.run(runner.Context("say hello", str(Path(tmp) / "nowhere"), 30, model, LocalShell(tmp), lambda note: None))

    def test_the_trajectory_says_what_the_harness_was_when_it_ran(self):
        model, _seen = _model(self, ['{"tool": "done"}'])
        seed, directory = _harness(self, policy={"max_steps": 7})
        result = _run(seed, directory, model, directory)
        self.assertRegex(result.trajectory.splitlines()[1], r"^Harness as run: 4 prompt files, \d+ chars; policy max_steps 7, ")

    def test_a_model_failure_past_the_time_budget_is_the_budget_not_a_fault(self):
        """A call cut by the time the caller has left ends the rollout as `time budget reached`, like any other
        turn that overruns: scored on what is on disk, not left ungraded as an endpoint failure."""
        class Cut:
            def call(self, messages, **options):
                time.sleep(0.05)
                raise ModelError("time budget reached while waiting for the model")

        run = lambda budget: _run(loop, directory, Cut(), _sandbox(self), budget)
        loop, directory = _harness(self)
        spent, fault = run(0.01), run(30)
        self.assertEqual((spent.error, spent.finished, spent.steps), ("time budget reached", False, 0))
        self.assertEqual((fault.error, fault.steps), ("model call failed", 1))

    def test_verify_before_done_nudges_once(self):
        loop, directory = _harness(self, policy={"verify_before_done": True})
        model, _seen = _model(self, ['{"tool": "done"}', '{"tool": "bash", "cmd": "ls"}', '{"tool": "done"}'])
        result = _run(loop, directory, model, _sandbox(self))
        self.assertEqual((result.finished, result.steps), (True, 3))
        self.assertEqual(result.trajectory.count(loop.VERIFY_NUDGE), 1)

    def test_loop_limit_reminder_and_truncation(self):
        loop, directory = _harness(self, policy={"loop_limit": 2})
        model, _seen = _model(self, ['{"tool": "bash", "cmd": "true"}'] * 3 + ['{"tool": "done"}'])
        result = _run(loop, directory, model, _sandbox(self))
        self.assertEqual(result.trajectory.count(loop.LOOP_NUDGE), 1)
        loop, directory = _harness(self, policy={"tool_output_chars": 400})
        model, _seen = _model(self, ['{"tool": "bash", "cmd": "python3 -c \'print(\\"x\\" * 2000)\'"}', '{"tool": "done"}'])
        self.assertIn("truncated", _run(loop, directory, model, _sandbox(self)).trajectory)

    def test_invalid_reply_is_corrected_and_step_limit_stops_the_run(self):
        loop, directory = _harness(self)
        model, _seen = _model(self, ["I would rather not use JSON.", '{"tool": "done"}'])
        result = _run(loop, directory, model, _sandbox(self))
        self.assertEqual((result.finished, result.steps), (True, 2))
        self.assertIn("INVALID REPLY", result.trajectory)
        loop, directory = _harness(self, policy={"max_steps": 3})
        model, _seen = _model(self, ['{"tool": "bash", "cmd": "true"}'] * 5)
        result = _run(loop, directory, model, _sandbox(self))
        self.assertEqual((result.finished, result.steps, result.error), (False, 3, "max_steps 3 reached"))

    def test_the_malformed_replies_a_real_model_produced_are_read_rather_than_wasted(self):
        # Shapes observed 1,463 times in the first Terminal-Bench run (GLM-5.3), one of each kind.
        newline, fence = "\n", "```"
        loop, _directory = _harness(self)
        cases = [
            ('<tool_call>bash(bash): ls -la /app && python3 -c "import pandas; print(1)"</arg_value>',  # its own tool-call syntax
             {"tool": "bash", "cmd": 'ls -la /app && python3 -c "import pandas; print(1)"'}, []),
            ("Let me look at the directory first." + newline * 2 + '{"tool": "bash", "cmd": "ls"}' + newline + "Then decide.",
             {"tool": "bash", "cmd": "ls"}, []),  # prose around the action
            ('{"tool": "bash", "cmd": "grep -E "Overfull|Error" main.log; ls"}',
             {"tool": "bash", "cmd": 'grep -E "Overfull|Error" main.log; ls'}, []),  # quotes not escaped
            ('{"tool": "bash", "cmd": "cat <<\'EOF\'' + newline + "line one" + newline + "awk '{print $1}' f" + newline + 'EOF"}',
             {"tool": "bash", "cmd": "cat <<'EOF'" + newline + "line one" + newline + "awk '{print $1}' f" + newline + "EOF"}, []),  # real newlines, a brace inside
            ('{"tool": "bash", "cmd": "grep -o \'[A-Z]\\{1,40\\}\' data.txt"}',
             {"tool": "bash", "cmd": "grep -o '[A-Z]\\{1,40\\}' data.txt"}, []),  # an escape JSON rejects, the shell wants
            ('{"tool": "write", "path": "/app/a.py", "content": "import sys' + newline + 'print(1)' + newline + '"}',
             {"tool": "write", "path": "/app/a.py", "content": "import sys" + newline + "print(1)" + newline}, ["import sys" + newline + "print(1)" + newline]),
            ('<tool_call>write(path): /app/a.py' + newline + fence + "python" + newline + "print(1)" + newline + fence,
             {"tool": "write", "path": "/app/a.py"}, ["print(1)" + newline]),
            ('{"tool": "done"}' + newline + "</arg_value>", {"tool": "done"}, []),
            ('{"tool": "bash", "cd": "/app", "cmd": "ls"} and then {"tool": "done"} is next',
             {"tool": "bash", "cd": "/app", "cmd": "ls"}, []),  # the first action, not a later one
        ]
        for reply, head, bodies in cases:
            with self.subTest(reply=reply[:40]):
                self.assertEqual(loop.parse_action(reply), (head, bodies))
        for garbage in ("bash_tool_use_callback_error_handler_placeholder", "I would rather not use JSON.",
                        "<tool_call>read(path):   ",
                        '{"path": "/app/a.py", "content": "print(1)"}'):  # no tool, no native call, nothing to act on
            with self.subTest(garbage=garbage[:40]), self.assertRaises(loop.BadReply):
                loop.parse_action(garbage)
        # a garbled write still names its file; the loop answers with what is missing rather than a rejection
        self.assertEqual(loop.parse_action('<tool_call>write}{path": /app/app.py}'), ({"tool": "write", "path": "/app/app.py"}, []))

    def test_a_rejected_reply_is_kept_for_the_record_but_not_shown_to_the_model_again(self):
        loop, directory = _harness(self, policy={"recent_steps": 1})
        garbage = "bash_placeholder_invalid_placeholder " * 30
        model, seen = _model(self, [garbage, '{"tool": "bash", "cmd": "true"}', '{"tool": "done"}'])
        result = _run(loop, directory, model, _sandbox(self))
        self.assertEqual((result.finished, result.steps), (True, 3))
        self.assertIn(garbage.strip(), result.trajectory)  # the analyst still reads what the model actually said
        for payload in seen[1:]:
            self.assertTrue(all(garbage.strip()[:60] not in message["content"] for message in payload))
        self.assertTrue(any(message["role"] == "assistant" and message["content"] == "[invalid reply discarded]"
                            for message in seen[1]))

    def test_skills_load_on_demand_and_old_steps_keep_their_first_output_line(self):
        loop, directory = _harness(self, policy={"recent_steps": 2},
                                   extra={"skills/verify/SKILL.md": "description: how to verify\n\nRun the checks.\n"})
        model, seen = _model(self, ['{"tool": "load_skill", "name": "verify"}', '{"tool": "load_skill", "name": "nope"}',
                                    '{"tool": "bash", "cmd": "echo visible-output"}'] + ['{"tool": "bash", "cmd": "true"}'] * 6
                             + ['{"tool": "done"}'])
        result = _run(loop, directory, model, _sandbox(self))
        self.assertIn("# SKILL verify\ndescription: how to verify\n\nRun the checks.", result.trajectory)
        self.assertIn("no skill 'nope'. Available: verify", result.trajectory)
        final = seen[-1]
        condensed = [message["content"] for message in final if "# EARLIER STEPS (condensed" in message["content"]]
        self.assertEqual(len(condensed), 1)
        self.assertTrue(condensed[0].startswith("# TASK\nsay hello"))
        self.assertIn('3. {"tool": "bash", "cmd": "echo visible-output"} -> visible-output', condensed[0])
        self.assertEqual(sum(message["role"] == "assistant" for message in final), 2)  # only the recent window stays verbatim
        self.assertEqual((result.finished, result.steps), (True, 10))


class CandidateCodeTests(unittest.TestCase):
    """What the runner makes of harness code that raises, hangs, or reports what did not happen."""

    def setUp(self):
        self.root = _template_workspace()
        self.task = {"task_id": "t", "instruction": "say hello", "setup": "", "extra": {}}

    def _rollout(self, tree, model=None, timeout_s=5):
        config = load(self.root)
        config.runner.timeout_s = timeout_s
        directory = _sandbox(self) / "run"
        with mock.patch("nanorsi.runner.GRACE_S", 1):  # the wrap-up grace is a second here, not fifteen
            return runner.run(config, model, self.root, self.task, tree, "c", directory), directory

    def test_code_that_raises_is_the_candidates_fault_and_worth_zero(self):
        for source in ("def run(ctx):\n    raise KeyError('boom')\n", "def other(ctx):\n    return None\n", "def run(ctx):\n    return 3\n"):
            with self.subTest(source=source):
                rollout, directory = self._rollout({"agent.py": source})
                self.assertTrue(rollout.error.startswith(runner.CRASHED), rollout.error)
                self.assertTrue((directory / "crash.log").is_file())
                self.assertFalse(rollout.ok)

    def test_a_loop_that_ignores_its_budget_is_stopped_by_the_runner(self):
        tree = {"agent.py": "def run(ctx):\n    import time\n    started = time.monotonic()\n    notes = []\n"
                            "    try:\n        while True:\n            ctx.model.call([{'role': 'user', 'content': 'x'}])\n"
                            "    except Exception as error:\n        notes.append(type(error).__name__)\n"
                            "    return type('R', (), {'steps': 1, 'finished': False, 'trajectory': '', 'usage': {},\n"
                            "                           'error': '', 'seconds': time.monotonic() - started})()\n"}

        class Echo:
            def call(self, messages, **options):
                return "ok", {}

        started = time.monotonic()
        rollout, _directory = self._rollout(tree, Echo(), timeout_s=1)
        self.assertEqual((rollout.error, rollout.finished), (runner.TIMEOUT, False))
        self.assertLess(time.monotonic() - started, 10)

        rollout, _directory = self._rollout(tree, Echo(), timeout_s=1)

    def test_only_the_endpoint_can_make_a_trial_ungraded(self):
        class Dead:
            def call(self, messages, **options):
                raise ModelError("HTTP 500")

        class Liar:  # reports a model failure the endpoint never had
            def call(self, messages, **options):
                return '{"tool": "done"}', {}

        seed = harness.read_tree(TEMPLATE / "harness")
        rollout, _directory = self._rollout(seed, Dead())
        self.assertTrue(rollout.error.startswith(runner.MODEL_FAILED))
        liar = {"agent.py": "def run(ctx):\n    ctx.model.call([{}])\n    return type('R', (), {'steps': 1, 'finished': False, "
                            "'trajectory': '', 'usage': {}, 'error': 'model call failed: HTTP 500', 'seconds': 0.0})()\n"}
        rollout, _directory = self._rollout(liar, Liar())
        self.assertTrue(rollout.error.startswith(runner.CRASHED), rollout.error)

    def test_the_dry_run_separates_what_runs_from_what_does_not(self):
        self.assertEqual(runner.dry_run(TEMPLATE / "harness"), {"ok": True, "error": ""})
        broken = harness.write_tree({"agent.py": "def run(ctx):\n    raise ValueError('no')\n"}, _sandbox(self) / "b")
        self.assertEqual(runner.dry_run(broken)["ok"], False)
        self.assertIn("ValueError: no", runner.dry_run(broken)["error"])
        hanging = harness.write_tree({"agent.py": "def run(ctx):\n    while True:\n        pass\n"}, _sandbox(self) / "h")
        verdict = runner.dry_run(hanging, timeout_s=3)
        self.assertEqual((verdict["ok"], "did not end" in verdict["error"]), (False, True))


if __name__ == "__main__":
    unittest.main()
