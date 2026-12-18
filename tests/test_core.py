import json
import shutil
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from nanorsi import harness, tasks
from nanorsi.config import ConfigError, load_config
from nanorsi.ledger import Ledger, LedgerError
from nanorsi.model import Model, ModelError, ask, parse_reply
from nanorsi.scoring import parse_score
from nanorsi.templates import render


ORIGINAL = Path(tempfile.mkdtemp()) / "ws"


def _workspace(test):
    tmp = Path(tempfile.mkdtemp())
    test.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
    root = tmp / "ws"
    render(root, goal="g")
    return root


def render_text(root: Path) -> str:
    global ORIGINAL
    if not ORIGINAL.exists():
        render(ORIGINAL, goal="g")
    return (ORIGINAL / "nanorsi.toml").read_text(encoding="utf-8")


class ConfigTests(unittest.TestCase):
    def test_template_config_and_validation(self):
        root = _workspace(self)
        config = load_config(root / "nanorsi.toml")
        self.assertEqual((config.experiment.mode, config.experiment.generations, config.runner.kind), ("recursive", 3, "agent"))
        self.assertEqual(len(config.eval_command), 2)
        for old, new, message in (('mode = "recursive"', 'mode = "tree"', "recursive or iterative"),
                                  ("generations = 3", "generations = 0", "between 1 and 50"),
                                  ('kind = "agent"', 'kind = "loopback"', "agent or command"),
                                  ("children = 2", "children = 9", "between 1 and 6")):
            path = root / "nanorsi.toml"
            path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
            with self.assertRaisesRegex(ConfigError, message):
                load_config(path)
            path.write_text(render_text(root), encoding="utf-8")

    def test_the_built_in_agent_needs_an_evaluator_and_a_command_runner_does_not(self):
        root = _workspace(self)
        path = root / "nanorsi.toml"
        lines = path.read_text(encoding="utf-8").splitlines()
        lines[lines.index("[eval]") + 1] = "command = []"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        with self.assertRaisesRegex(ConfigError, r"\[eval\] command is required"):
            load_config(path)
        lines[lines.index('kind = "agent"')] = 'kind = "command"\ncommand = ["true"]'
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.assertEqual((load_config(path).runner.kind, load_config(path).eval_command), ("command", []))


class LedgerTests(unittest.TestCase):
    def test_append_verify_usage_and_tamper_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(Path(tmp) / "ledger.jsonl")
            ledger.append("configured", x=1)
            ledger.append("reserved", kind="rollout")
            ledger.append("rollout", task="t", usage={"input_tokens": 5, "output_tokens": 1})
            ledger.append("reserved", kind="improver")
            self.assertEqual(ledger.verify(), 4)
            self.assertEqual((ledger.usage()["rollouts"], ledger.usage()["improver_calls"], ledger.usage()["input_tokens"]), (1, 1, 5))
            later = Ledger(Path(tmp) / "ledger.jsonl")  # a second process continues the same chain
            self.assertEqual(later.append("generation", n=1)["seq"], 4)
            self.assertEqual(ledger.verify(), 5)
            lines = ledger.path.read_text().splitlines()
            lines[0] = lines[0].replace('"x": 1', '"x": 2')
            ledger.path.write_text("\n".join(lines) + "\n")
            with self.assertRaises(LedgerError):
                Ledger(ledger.path).verify()
            with self.assertRaisesRegex(LedgerError, "reserved"):
                Ledger(Path(tmp) / "other.jsonl").append("freeze", digest="not allowed")


class HarnessTests(unittest.TestCase):
    def test_policy_schema(self):
        self.assertEqual(harness.validate_policy({}), harness.POLICY_DEFAULTS)
        self.assertEqual(harness.validate_policy({"max_steps": 7})["max_steps"], 7)
        for bad in ({"max_steps": 0}, {"max_steps": True}, {"loop_limit": 99}, {"verify_before_done": "yes"}, {"reminder_text": 5}, {"typo": 1}):
            with self.subTest(bad=bad), self.assertRaises(harness.HarnessError):
                harness.validate_policy(bad)

    def test_validate_edit_render(self):
        tree = {"systemprompt.md": "Be careful.\n", "policy.toml": "max_steps = 5\n",
                "improver/improver.md": "# Improve\n", "skills/verify/SKILL.md": "description: verify\n\nRun checks.\n"}
        harness.validate(tree)
        self.assertEqual(harness.policy(tree)["max_steps"], 5)
        self.assertIn("`verify`: verify", harness.render_always_on(tree))
        self.assertEqual(harness.render_improver(tree), "# improver/improver.md\n# Improve")
        updated = harness.apply_edit(tree, "guardrails.md", "- Read twice")
        self.assertEqual(harness.diff_summary(tree, updated)["added"], ["guardrails.md"])
        updated = harness.apply_edit(tree, "policy.toml", "recent_steps = 20\n")
        self.assertEqual(harness.policy(updated)["recent_steps"], 20)
        for rel, body in (("evaluator/evaluate.py", "x"), ("improver/notes.md", "x"), ("policy.toml", "max_steps = 999\n"),
                          ("improver/lessons.md", "  \n"), ("skills/a/SKILL.md", "only\n")):
            with self.subTest(rel=rel), self.assertRaises(harness.HarnessError):
                harness.apply_edit(tree, rel, body)
        self.assertNotIn("# Improve", harness.describe(tree, "agent"))
        self.assertIn("# Improve", harness.describe(tree))

    def test_template_harness_validates_and_write_read_roundtrip(self):
        root = _workspace(self)
        tree = harness.read_tree(root / "harness")
        harness.validate(tree)
        self.assertIn(harness.IMPROVER_PROMPT, tree)
        out = Path(tempfile.mkdtemp()) / "h"
        harness.write_tree(tree, out)
        self.assertEqual(harness.read_tree(out), tree)


class TaskTests(unittest.TestCase):
    def test_manifest_rules_and_splits(self):
        root = _workspace(self)
        loaded = tasks.load_tasks(root, "tasks/manifest.json")
        splits = tasks.split_ids(loaded)
        self.assertEqual([len(splits[name]) for name in tasks.SPLITS], [4, 2, 2])
        self.assertEqual(len(tasks.by_split(loaded, "train")), 4)
        manifest = root / "tasks" / "manifest.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        for mutate, message in ((lambda d: d["tasks"].append(dict(d["tasks"][0])), "duplicated"),
                                (lambda d: d["tasks"][0].update(split="dev"), "split must be"),
                                (lambda d: d["tasks"].__setitem__(slice(None), [t for t in d["tasks"] if t["split"] != "test"]), "empty: test"),
                                (lambda d: d.update(schema_version=1), "schema_version 2")):
            mutated = json.loads(json.dumps(data))
            mutate(mutated)
            manifest.write_text(json.dumps(mutated), encoding="utf-8")
            with self.assertRaisesRegex(tasks.TaskError, message):
                tasks.load_tasks(root, "tasks/manifest.json")


class ScoreTests(unittest.TestCase):
    def test_parse_score(self):
        self.assertEqual(parse_score({"n_passed": 2, "n_criteria": 2}), {"n_passed": 2, "n_criteria": 2, "all_pass": True})
        self.assertEqual(parse_score({"n_passed": 1, "n_criteria": 2})["all_pass"], False)
        for bad in ({"n_passed": 0, "n_criteria": 0}, {"n_passed": 3, "n_criteria": 2}, {"n_passed": True, "n_criteria": 1},
                    {"n_passed": 1, "n_criteria": 1, "all_pass": "yes"}, [], None):
            with self.subTest(bad=bad):
                self.assertIsNone(parse_score(bad))


class ReplyGrammarTests(unittest.TestCase):
    def test_header_and_fences(self):
        header, bodies = parse_reply('{"component": "guardrails.md"}\n```markdown\n- a\n```\n```python\nprint(1)\n```')
        self.assertEqual(header["component"], "guardrails.md")
        self.assertEqual(bodies, ["- a\n", "print(1)\n"])
        with self.assertRaises(ModelError):
            parse_reply("no header here")

    def test_model_retries_and_reports_usage(self):
        calls = {"n": 0}

        def transport(payload):
            calls["n"] += 1
            return {"choices": [{"message": {"content": "OK"}}], "usage": {"prompt_tokens": 3, "completion_tokens": 1}}

        config = load_config(_workspace(self) / "nanorsi.toml")
        text, usage = Model(config.model, api_key="k", transport=transport).call([{"role": "user", "content": "hi"}])
        self.assertEqual((text, usage["input_tokens"], calls["n"]), ("OK", 3, 1))

    def test_a_rate_limit_is_waited_out_and_a_client_error_is_not(self):
        limited, waits = {"n": 0}, []

        def transport(payload):
            limited["n"] += 1
            if limited["n"] <= 3:
                raise urllib.error.HTTPError("https://api", 429, "Too Many Requests", {}, None)
            return {"choices": [{"message": {"content": "OK"}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}

        model = Model(load_config(_workspace(self) / "nanorsi.toml").model, api_key="k", transport=transport)
        with mock.patch("nanorsi.model.time.sleep", side_effect=waits.append):
            self.assertEqual(model.call([{"role": "user", "content": "hi"}])[0], "OK")
        self.assertEqual((limited["n"], waits), (4, [6, 12, 24]))

        def refusing(payload):
            raise urllib.error.HTTPError("https://api", 401, "Unauthorized", {}, None)

        with mock.patch("nanorsi.model.time.sleep") as sleep, self.assertRaisesRegex(ModelError, "HTTP 401"):
            Model(model.config, api_key="k", transport=refusing).call([{"role": "user", "content": "hi"}])
        self.assertFalse(sleep.called)

    def test_a_deadline_caps_each_attempt_and_ends_the_waits(self):
        """An endpoint that stops answering must not hold the rollout past the time its caller has left."""
        seen = []

        class Silent(Model):
            def _send(self, payload, timeout):
                seen.append(round(timeout))
                raise urllib.error.URLError("no answer")

        model, messages = Silent(load_config(_workspace(self) / "nanorsi.toml").model, api_key="k"), [{"role": "user", "content": "hi"}]
        ticks, clock = iter(range(0, 100000, 450)), {"now": 0.0}

        def passing():
            clock["now"] = next(ticks)
            return clock["now"]

        with mock.patch("nanorsi.model.time.monotonic", side_effect=passing), mock.patch("nanorsi.model.time.sleep") as sleep:
            with self.assertRaisesRegex(ModelError, "time budget reached"):
                model.call(messages, deadline=1000.0, timeout_s=300)
        self.assertEqual((seen, [call.args[0] for call in sleep.call_args_list]), ([300, 300, 100], [6, 12, 24]))  # capped, then what is left

        waits = []
        with mock.patch("nanorsi.model.time.sleep", side_effect=waits.append):
            with self.assertRaisesRegex(ModelError, "no answer"):
                model.call(messages, deadline=time.monotonic() + 20)
        self.assertEqual([round(wait) for wait in waits], [6, 12, 20, 20, 20])  # a pause never runs past the deadline
        seen.clear()
        with self.assertRaisesRegex(ModelError, "time budget reached"):
            model.call(messages, deadline=time.monotonic() - 1)
        self.assertEqual(seen, [])  # nothing is sent once the time is gone

    def test_ask_files_the_whole_exchange_including_an_invalid_first_reply(self):
        def scripted(*replies: str):
            queue = iter(replies)
            transport = lambda payload: {"choices": [{"message": {"content": next(queue)}}],
                                         "usage": {"prompt_tokens": 3, "completion_tokens": 1}}
            return Model(load_config(_workspace(self) / "nanorsi.toml").model, api_key="k", transport=transport)

        kept = Path(tempfile.mkdtemp()) / "deep" / "001-diagnose.md"
        header, bodies, usage = ask(scripted("no header here", '{"files": ["memory.md"]}\n```markdown\n# Memory\n```'), "S", "U", keep=kept)
        self.assertEqual((header["files"], bodies, usage["calls"]), (["memory.md"], ["# Memory\n"], 2))
        filed = kept.read_text(encoding="utf-8")
        self.assertTrue(filed.startswith("# SYSTEM\n\nS\n\n# USER\n\nU\n\n# REPLY, INVALID (reply has no JSON header line)\n\nno header here"))
        self.assertTrue(filed.endswith("# REPLY\n\n" + '{"files": ["memory.md"]}\n```markdown\n# Memory\n```'))
        with self.assertRaises(ModelError):
            ask(scripted("x", "y"), "S", "U", keep=kept)  # invalid twice: still filed, then raised
        self.assertTrue(kept.read_text(encoding="utf-8").endswith("# REPLY\n\ny"))


if __name__ == "__main__":
    unittest.main()
