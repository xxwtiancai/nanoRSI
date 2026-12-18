import shutil
import tempfile
import time
import unittest
from pathlib import Path

from nanorsi import agent, harness
from nanorsi.config import load_config
from nanorsi.model import Model, ModelError
from nanorsi.runner import LocalShell
from nanorsi.templates import render

POLICY = dict(harness.POLICY_DEFAULTS, max_steps=20)


def _sandbox(test):
    tmp = Path(tempfile.mkdtemp())
    test.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
    return tmp


def _model(test, replies):
    config = load_config(_template_config()).model
    seen = []

    def transport(payload):
        seen.append([dict(message) for message in payload["messages"]])  # like a real endpoint, the payload is serialised at call time
        reply = replies[len(seen) - 1] if len(seen) <= len(replies) else '{"tool": "done"}'
        return {"choices": [{"message": {"content": reply}}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
    return Model(config, api_key="k", transport=transport), seen


def _template_config() -> Path:
    root = Path(tempfile.mkdtemp()) / "ws"
    render(root, goal="g")
    return root / "nanorsi.toml"


def _run(model, cwd, policy=None, tree=None):
    return agent.run_agent(model, "say hello", tree or {"systemprompt.md": "Be brief.\n"}, LocalShell(cwd),
                           harness_dir="harness", policy=policy or POLICY)


class AgentTests(unittest.TestCase):
    def test_write_read_edit_done_on_a_real_shell(self):
        cwd = _sandbox(self)
        model, _seen = _model(self, [
            '{"tool": "write", "path": "notes.txt"}\n```text\nhello world\nhello there\n```',
            '{"tool": "read", "path": "notes.txt"}',
            '{"tool": "edit", "path": "notes.txt"}\n```text\nhello world\n```\n```text\nhello mars\n```',
            '{"tool": "done"}'])
        result = _run(model, cwd)
        self.assertEqual((result.finished, result.steps, result.error), (True, 4, ""))
        self.assertEqual((cwd / "notes.txt").read_text(), "hello mars\nhello there\n")
        self.assertIn("[exit 0]\nhello world\nhello there", result.trajectory)
        self.assertEqual(result.usage["calls"], 4)

    def test_edit_must_match_exactly_once_and_reports_errors(self):
        cwd = _sandbox(self)
        (cwd / "a.txt").write_text("x\nx\n", encoding="utf-8")
        model, _seen = _model(self, ['{"tool": "edit", "path": "a.txt"}\n```text\nx\n```\n```text\ny\n```',
                                      '{"tool": "edit", "path": "missing.txt"}\n```text\nx\n```\n```text\ny\n```',
                                      '{"tool": "write", "path": "b.txt"}', '{"tool": "done"}'])
        result = _run(model, cwd)
        self.assertIn("matches 2 times", result.trajectory)
        self.assertIn("cannot read missing.txt", result.trajectory)
        self.assertIn("exactly one fenced block", result.trajectory)
        self.assertEqual((cwd / "a.txt").read_text(), "x\nx\n")

    def test_a_model_failure_past_the_time_budget_is_the_budget_not_a_fault(self):
        """A call cut by the time the caller has left ends the rollout as `time budget reached`, like any other
        turn that overruns: scored on the container, not left ungraded as an endpoint failure."""
        class Cut:
            def call(self, messages):
                time.sleep(0.05)
                raise ModelError("time budget reached while waiting for the model")

        run = lambda budget: agent.run_agent(Cut(), "say hello", {"systemprompt.md": "Be brief.\n"}, LocalShell(_sandbox(self)),
                                             harness_dir="harness", policy=POLICY, time_budget_s=budget)
        spent, fault = run(0.01), run(30)
        self.assertEqual((spent.error, spent.finished, spent.steps), ("time budget reached", False, 0))
        self.assertEqual((fault.error, fault.steps), (agent.MODEL_FAILED, 1))

    def test_verify_before_done_nudges_once(self):
        cwd = _sandbox(self)
        model, _seen = _model(self, ['{"tool": "done"}', '{"tool": "bash", "cmd": "ls"}', '{"tool": "done"}'])
        result = _run(model, cwd, policy=dict(POLICY, verify_before_done=True))
        self.assertEqual((result.finished, result.steps), (True, 3))
        self.assertEqual(result.trajectory.count(agent.VERIFY_NUDGE), 1)

    def test_loop_limit_reminder_and_truncation(self):
        cwd = _sandbox(self)
        model, _seen = _model(self, ['{"tool": "bash", "cmd": "true"}'] * 3 + ['{"tool": "done"}'])
        result = _run(model, cwd, policy=dict(POLICY, loop_limit=2))
        self.assertEqual(result.trajectory.count(agent.LOOP_NUDGE), 1)
        cwd = _sandbox(self)
        model, _seen = _model(self, ['{"tool": "bash", "cmd": "python3 -c \'print(\\"x\\" * 2000)\'"}', '{"tool": "done"}'])
        result = _run(model, cwd, policy=dict(POLICY, tool_output_chars=400))
        self.assertIn("truncated", result.trajectory)

    def test_invalid_reply_is_corrected_and_step_limit_stops_the_run(self):
        cwd = _sandbox(self)
        model, _seen = _model(self, ["I would rather not use JSON.", '{"tool": "done"}'])
        result = _run(model, cwd)
        self.assertEqual((result.finished, result.steps), (True, 2))
        self.assertIn("INVALID REPLY", result.trajectory)
        cwd = _sandbox(self)
        model, _seen = _model(self, ['{"tool": "bash", "cmd": "true"}'] * 5)
        result = _run(model, cwd, policy=dict(POLICY, max_steps=3))
        self.assertEqual((result.finished, result.steps), (False, 3))
        self.assertEqual(result.error, "max_steps 3 reached")

    def test_the_malformed_replies_a_real_model_produced_are_read_rather_than_wasted(self):
        # Shapes observed 1,463 times in the first Terminal-Bench run (GLM-5.3), one of each kind.
        newline, fence = "\n", "```"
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
                self.assertEqual(agent.parse_action(reply), (head, bodies))
        for garbage in ("bash_tool_use_callback_error_handler_placeholder", "I would rather not use JSON.",
                        '{"path": "/app/a.py", "content": "print(1)"}'):  # no tool, no native call, nothing to act on
            with self.subTest(garbage=garbage[:40]), self.assertRaises(agent.ModelError):
                agent.parse_action(garbage)
        # a garbled write still names its file; the loop answers with what is missing rather than a rejection
        self.assertEqual(agent.parse_action('<tool_call>write}{path": /app/app.py}'), ({"tool": "write", "path": "/app/app.py"}, []))

    def test_a_rejected_reply_is_kept_for_the_record_but_not_shown_to_the_model_again(self):
        cwd = _sandbox(self)
        garbage = "bash_placeholder_invalid_placeholder " * 30
        model, seen = _model(self, [garbage, '{"tool": "bash", "cmd": "true"}', '{"tool": "done"}'])
        result = _run(model, cwd, policy=dict(POLICY, recent_steps=1))
        self.assertEqual((result.finished, result.steps), (True, 3))
        self.assertIn(garbage.strip(), result.trajectory)  # the improver still reads what the model actually said
        for payload in seen[1:]:
            for message in payload:
                self.assertNotIn(garbage.strip()[:60], message["content"])
        self.assertTrue(any(message["role"] == "assistant" and message["content"] == "[invalid reply discarded]" for message in seen[1]))

    def test_skills_load_on_demand_and_old_steps_condense(self):
        cwd = _sandbox(self)
        tree = {"systemprompt.md": "Be brief.\n", "skills/verify/SKILL.md": "description: how to verify\n\nRun the checks.\n"}
        model, seen = _model(self, ['{"tool": "load_skill", "name": "verify"}', '{"tool": "load_skill", "name": "nope"}']
                             + ['{"tool": "bash", "cmd": "true"}'] * 7 + ['{"tool": "done"}'])
        result = _run(model, cwd, policy=dict(POLICY, recent_steps=2), tree=tree)
        self.assertIn("# SKILL verify\ndescription: how to verify\n\nRun the checks.", result.trajectory)
        self.assertIn("no skill 'nope'. Available: verify", result.trajectory)
        final = seen[-1]
        self.assertTrue(any("# EARLIER STEPS (condensed" in message["content"] for message in final))
        self.assertTrue(final[1]["content"].startswith("# TASK\nsay hello"))
        self.assertEqual(sum(message["role"] == "assistant" for message in final), 2)  # only the recent window stays verbatim
        self.assertTrue((result.finished, result.steps), (True, 10))


if __name__ == "__main__":
    unittest.main()
