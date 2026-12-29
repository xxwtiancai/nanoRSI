"""The pure parts of the core, each on its own: configuration, the ledger, the harness rules,
the task manifest, score parsing, the JSON loop, the model client's retries, the edit history
and its summaries, the selection rule and its calibration, and the critic's model-free precheck."""
import json
import math
import shutil
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from nanorsi import (
    analyze,
    cli,
    critic,
    harness,
    history,
    jsonloop,
    propose,
    select,
    tasks,
)
from nanorsi.config import ConfigError, EvolveConfig, load
from nanorsi.evaluate import EvalResult, TaskResult, parse_score
from nanorsi.ledger import Ledger, LedgerError
from nanorsi.model import BudgetExhausted, Model, ModelError
from nanorsi.templates import render

USAGE = {"search_calls": 0, "rollouts": 0, "input_tokens": 0, "output_tokens": 0}


def _workspace(test) -> Path:
    tmp = Path(tempfile.mkdtemp())
    test.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
    root = tmp / "ws"
    render(root, goal="g")
    return root


class ConfigTests(unittest.TestCase):
    def test_the_template_loads_and_the_band_may_be_calibrated_or_set(self):
        root = _workspace(self)
        config = load(root)
        self.assertEqual((config.experiment_id, config.evolve.rounds, config.evolve.trials, config.evolve.delta),
                         ("smoke-lab", 2, 1, None))
        self.assertEqual((config.runner.kind, config.eval_command[1], config.constitution, config.briefs),
                         ("agent", "eval/evaluate.py", "search/constitution.md", "search/briefs.md"))
        for path in (config.constitution, config.briefs, *config.eval_command[1:2]):
            self.assertTrue((root / path).is_file(), path)
        path = root / "nanorsi.toml"
        path.write_text(path.read_text(encoding="utf-8").replace('delta = "calibrate"', "delta = 0.05"), encoding="utf-8")
        self.assertEqual(load(root).evolve.delta, 0.05)

    def test_what_a_config_may_not_say(self):
        bad = [(("eval", "command", []), "needs \\[eval\\] command"),
               (("eval", "command", ""), "command must be a non-empty array"),
               (("eval", "command", ["python", ""]), "command must be a non-empty array"),
               (("eval", "command", [1]), "command must be a non-empty array"),
               (("runner", "kind", "command"), "needs \\[runner\\] command"),
               (("evolve", "explore_slots", 2), "explore_slots < candidates"),
               (("evolve", "edits_min", 5), "edits_min <= edits_max"),
               (("evolve", "delta", "loud"), "delta must be a number"),
               (("evolve", "rounds", 0), "rounds must be an integer >= 1"),
               (("runner", "kind", "docker"), "agent or command"),
               (("budget", "max_rollouts", 0), "max_rollouts must be an integer >= 1")]
        for (section, key, value), message in bad:
            with self.subTest(key=key, value=value):
                path = _workspace(self) / "nanorsi.toml"
                path.write_text(cli._set_key(path.read_text(encoding="utf-8"), section, key, value), encoding="utf-8")
                with self.assertRaisesRegex(ConfigError, message):
                    load(path.parent)
        path = _workspace(self) / "nanorsi.toml"
        path.write_text(path.read_text(encoding="utf-8").replace("rounds = 2", "generations = 2"), encoding="utf-8")
        with self.assertRaisesRegex(ConfigError, "unknown key\\(s\\): generations"):
            load(path.parent)
        with self.assertRaisesRegex(ConfigError, "cannot read"):
            load(Path(tempfile.mkdtemp()))


class LedgerTests(unittest.TestCase):
    def test_reopening_an_existing_chain_ignores_blank_lines_and_continues_the_sequence(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "ledger.jsonl"
        path.write_text(" \n\n")
        ledger = Ledger(path)
        self.assertEqual(ledger.verify(), 0)
        first = ledger.append("reserved", kind="call")
        with path.open("a") as stream:
            stream.write(" \n")
        reopened = Ledger(path)
        second = reopened.append("reserved", kind="rollout")
        self.assertEqual(second["seq"], 1)
        self.assertEqual(reopened.verify(), 2)
        self.assertEqual(reopened.events(), [first, second])

    def test_append_verify_usage_and_tamper_detection(self):
        path = Path(tempfile.mkdtemp()) / "ledger.jsonl"
        ledger = Ledger(path)
        self.assertEqual((ledger.verify(), ledger.usage()), (0, USAGE))
        ledger.append("reserved", kind="rollout", job="base")
        ledger.append("reserved", kind="call", role="analyst")
        ledger.append("search", role="analyst", usage={"calls": 2, "input_tokens": 5, "output_tokens": 2})
        ledger.append("scored", job="base", task="t", reward=0.5)
        rows = ledger.events()
        self.assertEqual([row["seq"] for row in rows], [0, 1, 2, 3])
        self.assertEqual(len({row["digest"] for row in rows}), 4)
        self.assertEqual(ledger.verify(), 4)
        self.assertEqual(ledger.usage(), {"search_calls": 1, "rollouts": 1, "input_tokens": 5, "output_tokens": 2})
        self.assertEqual((ledger.count("reserved", kind="call"), ledger.count("scored", job="base"), ledger.frozen()), (1, 1, False))
        with self.assertRaisesRegex(LedgerError, "reserved for the chain"):
            ledger.append("scored", digest="forged")
        lines = path.read_text(encoding="utf-8").splitlines()
        lines[3] = lines[3].replace('"reward": 0.5', '"reward": 1.0')
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        with self.assertRaisesRegex(LedgerError, "broken at seq 3"):
            Ledger(path).verify()


class HarnessTests(unittest.TestCase):
    def test_what_a_harness_must_be(self):
        ok = {"agent.py": "def run(ctx):\n    return ctx\n", "memory.md": "# Memory\n"}
        harness.validate(ok)
        bad = [({}, "needs agent.py"), ({**ok, "notes.yaml": "a: 1"}, "not an editable file"),
               ({**ok, "agent.py": "def run(ctx:\n"}, "does not compile"), ({**ok, "../x.py": "x = 1\n"}, "not an editable file"),
               ({**ok, "big.md": "x" * (harness.FILE_MAX_CHARS + 1)}, "the limit is")]
        for tree, message in bad:
            with self.subTest(message=message), self.assertRaisesRegex(harness.HarnessError, message):
                harness.validate(tree)

    def test_read_write_digest_and_diff(self):
        root = Path(tempfile.mkdtemp()) / "h"
        tree = {"agent.py": "def run(ctx):\n    return ctx\n", "prompts/systemprompt.md": "Be brief.\n", "policy.toml": "max_steps = 3\n"}
        harness.write_tree(tree, root)
        (root / "__pycache__").mkdir()
        (root / "__pycache__" / "x.cpython-313.pyc").write_text("")
        (root / ".hidden").write_text("x")
        self.assertEqual(harness.read_tree(root), tree)
        after = {**tree, "policy.toml": "max_steps = 4\n", "skills/verify/SKILL.md": "# Verify\n"}
        self.assertNotEqual(harness.digest(tree), harness.digest(after))
        diff = harness.diff(tree, after)
        self.assertIn("-max_steps = 3\n+max_steps = 4", diff)
        self.assertIn("+++ b/skills/verify/SKILL.md\n@@ -0,0 +1 @@\n+# Verify\n", diff)
        self.assertEqual(harness.diff(tree, tree), "")
        scoped = harness.diff(tree, after, ["policy.toml"])
        self.assertEqual(("-max_steps = 3" in scoped, "SKILL.md" in scoped), (True, False))
        dump = harness.dump(after)
        self.assertLess(dump.index("===== agent.py ====="), dump.index("===== policy.toml ====="))
        self.assertEqual(harness.text(root / "missing.md"), "")

    def test_load_needs_a_run_function(self):
        root = Path(tempfile.mkdtemp())
        module = harness.load(harness.write_tree({"agent.py": "def run(ctx):\n    return 7\n"}, root / "a"), "a")
        self.assertEqual(module.run(None), 7)
        with self.assertRaisesRegex(harness.HarnessError, "does not define run"):
            harness.load(harness.write_tree({"agent.py": "def go(ctx):\n    return 7\n"}, root / "b"), "b")
        with self.assertRaisesRegex(harness.HarnessError, "failed to import"):
            harness.load(harness.write_tree({"agent.py": "import no_such_module\n"}, root / "c"), "c")


class TaskTests(unittest.TestCase):
    def test_manifest_rules_and_splits(self):
        def manifest(**changes):
            rows = [{"task_id": name, "instruction": f"do {name}", "split": split} for name, split in (("a", "train"), ("b", "val"), ("c", "test"))]
            return {"schema_version": 2, "tasks": rows, **changes}

        def read(data):
            path = Path(tempfile.mkdtemp()) / "manifest.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            return tasks.load_tasks(path.parent, path.name)

        self.assertEqual(tasks.split_ids(read(manifest())), {"train": ["a"], "val": ["b"], "test": ["c"], "holdout": []})
        kept = manifest(tasks=manifest()["tasks"] + [{"task_id": "d", "instruction": "x", "split": "holdout"}])
        self.assertEqual(tasks.split_ids(read(kept))["holdout"], ["d"])  # a holdout is optional, and a split when there is one
        bad = [(manifest(schema_version=1), "schema_version 2"),
               (manifest(tasks=manifest()["tasks"][:1]), "empty"),
               (manifest(tasks=[{"task_id": "a", "instruction": "x", "split": split} for split in ("train", "val", "test")]), "duplicated"),
               (manifest(tasks=[{"task_id": "a", "instruction": " ", "split": "train"}, {"task_id": "b", "instruction": "x", "split": "val"},
                                {"task_id": "c", "instruction": "x", "split": "test"}]), "instruction required")]
        for data, message in bad:
            with self.subTest(message=message), self.assertRaisesRegex(tasks.TaskError, message):
                read(data)


class ScoreTests(unittest.TestCase):
    def test_parse_score(self):
        self.assertEqual(parse_score({"n_passed": 1, "n_criteria": 2}), {"n_passed": 1, "n_criteria": 2, "all_pass": False})
        self.assertIs(parse_score({"n_passed": 2, "n_criteria": 2, "all_pass": True})["all_pass"], True)
        for bad in ({"n_passed": 3, "n_criteria": 2}, {"n_passed": 0, "n_criteria": 0}, {"n_passed": True, "n_criteria": 2},
                    {"n_passed": "1", "n_criteria": 2}, {"n_passed": 1, "n_criteria": 2, "all_pass": "yes"}, [], None):
            with self.subTest(bad=bad):
                self.assertIsNone(parse_score(bad))

    def test_an_evaluation_summarises_its_trials(self):
        ev = EvalResult("base", "seed", 2, "train", {"a": TaskResult([1.0, 0.0], [10, 20], 0), "b": TaskResult([0.0], [30], 1),
                                                     "c": TaskResult([], [], 2)})
        self.assertEqual((ev.S, ev.C, ev.n_expected, ev.missing), (1 / 3, 20.0, 6, 3))
        self.assertTrue(ev.invalid(0.2))
        self.assertFalse(ev.invalid(0.5))
        self.assertEqual(ev.to_json(), {"job": "base", "harness": "seed", "k": 2, "split": "train", "per_task": {
            "a": {"rewards": [1.0, 0.0], "tokens": [10, 20], "missing": 0},
            "b": {"rewards": [0.0], "tokens": [30], "missing": 1},
            "c": {"rewards": [], "tokens": [], "missing": 2}}})
        self.assertEqual(EvalResult.from_json(ev.to_json()).to_json(), ev.to_json())


class _Scripted:
    """A model that answers from a list, like an endpoint; an exception in the list is raised."""

    def __init__(self, *replies):
        self.replies, self.payloads = list(replies), []

    def call(self, messages, **options):
        reply = self.replies[min(len(self.payloads), len(self.replies) - 1)]
        self.payloads.append([dict(message) for message in messages])
        if isinstance(reply, Exception):
            raise reply
        return reply, {"calls": 1, "input_tokens": 3, "output_tokens": 1}


class JsonLoopTests(unittest.TestCase):
    def test_a_malformed_prefix_does_not_hide_the_first_valid_action(self):
        for prefix in ("{not JSON} ", '{"bad": ', '{"bad": ' + "[" * 1200, "{" * 1200):
            with self.subTest(prefix=prefix[:10]):
                action = {"action": "first", "args": [{"text": 'escaped " }'}]}
                reply = prefix + json.dumps(action) + ' {"action":"last"}'
                self.assertEqual(jsonloop.json_object(reply), action)

    def test_a_deep_complete_object_never_dispatches_an_inner_action(self):
        reply = '{"data":' + "[" * 10000 + '{"action":"inner"}' + "]" * 10000 + "}"
        try:
            json.loads(reply)  # The decoder's depth limit varies across Python versions.
        except RecursionError:
            with self.assertRaises(RecursionError):
                jsonloop.json_object(reply)
        else:
            self.assertIn("data", jsonloop.json_object(reply))

    def test_trace_search_preserves_each_tools_limits_and_literal_fallback(self):
        body = "unrelated\n[Hit " + "X" * 420 + "\n[hit again"
        query = {"pattern": "[hit", "max_hits": 1}  # unclosed character class
        self.assertEqual(analyze._grep(body, query), "2: [Hit " + "X" * 395 + "\n…(1 more)")
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "trace.txt"
        path.write_text(body)
        traces = [{"task_id": task, "path": str(path)} for task in ("a", "b")]
        expected = "\n".join(task + ":2: [Hit " + "X" * 295 for task in ("a", "b"))
        self.assertEqual(propose._grep(traces, query), expected)
        for search, source in ((analyze._grep, body), (propose._grep, traces)):
            self.assertEqual(search(source, {"pattern": "absent"}), "(no match)")

    def test_read_trace_returns_the_requested_window_or_names_the_missing_trace(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "trace.txt"
        path.write_text("one\ntwo\nthree")
        traces = [{"task_id": "t", "path": str(path)}]
        self.assertEqual(propose._read(traces, {"task_id": "t", "offset": 2, "limit": 1}), "2: two")
        with self.assertRaisesRegex(ValueError, "no trace named 'missing'"):
            propose._read(traces, {"task_id": "missing"})

    def test_the_first_balanced_object_is_found_wherever_the_model_put_it(self):
        cases = (('{"action": "a"}', {"action": "a"}),
                 ('Here it is:\n```json\n{"action": "a", "old": "{ x }"}\n```', {"action": "a", "old": "{ x }"}),
                 ('{"schema": {"x": 1}} then {"action": "b"}', {"schema": {"x": 1}}),
                 ('{"action": "a", "text": "He said \\"hi\\" {ok}"}', {"action": "a", "text": 'He said "hi" {ok}'}))
        for reply, expected in cases:
            with self.subTest(reply=reply):
                self.assertEqual(jsonloop.json_object(reply), expected)
        for reply in ("no object here", "[1, 2]", "```python\nprint(1)\n```"):
            with self.subTest(reply=reply), self.assertRaises(ModelError):
                jsonloop.json_object(reply)

    def test_window_and_cap(self):
        text = "\n".join(f"line {n}" for n in range(1, 201))
        self.assertEqual(jsonloop.window(text, 5, 2), "5: line 5\n6: line 6")
        self.assertIn("nothing at offset 500", jsonloop.window(text, 500, 10))
        self.assertTrue(jsonloop.window(text).startswith("1: line 1\n"))
        capped = jsonloop.cap(text, 100)
        self.assertEqual((capped.startswith("line 1\nline 2"), "omitted" in capped, capped.endswith("line 200")), (True, True, True))

    def test_a_tool_may_end_the_loop_and_the_exchange_is_filed(self):
        model = _Scripted('{"action": "ping"}', '{"action": "boom"}', '{"action": "finish", "x": 1}')
        tools = {"ping": lambda a: "pong", "boom": lambda a: 1 / 0, "finish": lambda a: jsonloop.STOP}
        kept = Path(tempfile.mkdtemp()) / "deep" / "role.md"
        action, usage, transcript = jsonloop.run(model, "SYS", "PROMPT", tools, max_turns=10, keep=kept)
        self.assertEqual((action, usage["calls"]), ({"action": "finish", "x": 1}, 3))
        self.assertEqual(transcript, '# MODEL\n\n{"action": "ping"}\n\n# RESULT\n\npong\n\n# MODEL\n\n{"action": "boom"}'
                         '\n\n# RESULT\n\nERROR: ZeroDivisionError: division by zero\n\n# MODEL\n\n{"action": "finish", "x": 1}')
        self.assertEqual(model.payloads[2][-1]["content"], "ERROR: ZeroDivisionError: division by zero")
        filed = kept.read_text(encoding="utf-8")
        self.assertTrue(filed.startswith("# SYSTEM\n\nSYS\n\n# PROMPT\n\nPROMPT\n\n# MODEL"))
        self.assertTrue(filed.endswith(transcript))

    def test_stop_actions_bad_replies_the_turn_limit_and_a_dead_endpoint(self):
        model = _Scripted("I refuse", '{"action": "unknown"}', '{"action": "over"}')
        action, usage, transcript = jsonloop.run(model, "S", "U", {}, stop=("over",), max_turns=5)
        self.assertEqual((action, usage["calls"]), ({"action": "over"}, 3))
        self.assertIn("ERROR: reply has no JSON object", transcript)
        self.assertIn("ERROR: unknown action 'unknown'", transcript)
        tired = _Scripted('{"action": "a"}')
        action, _usage, _transcript = jsonloop.run(tired, "S", "U", {"a": lambda a: "again"}, max_turns=4)
        self.assertEqual((action, len(tired.payloads)), ({"action": "a"}, 4))  # the last reply is handed back, never a stop
        dead = _Scripted('{"action": "a"}', ModelError("HTTP 500"))
        kept = Path(tempfile.mkdtemp()) / "dead.md"
        with self.assertRaises(ModelError):
            jsonloop.run(dead, "S", "U", {"a": lambda a: "ok"}, keep=kept)
        self.assertTrue(kept.read_text(encoding="utf-8").endswith("# RESULT\n\nok"))

        def spending(action):
            raise BudgetExhausted("the budget is spent")

        def dividing(action):
            return 1 / 0
        self.assertEqual(jsonloop.run(_Scripted('{"action": "a"}', '{"action": "b"}'), "S", "U", {"a": dividing, "b": lambda a: "ok"},
                                      max_turns=2)[2].count("ERROR: ZeroDivisionError"), 1)
        with self.assertRaisesRegex(BudgetExhausted, "budget is spent"):  # a budget is not a tool error: it ends the role
            jsonloop.run(_Scripted('{"action": "a"}'), "S", "U", {"a": spending})


class ModelTests(unittest.TestCase):
    def _model(self, transport):
        return Model(load(_workspace(self)).model, api_key="k", transport=transport)

    def test_retries_usage_rate_limits_and_client_errors(self):
        calls = {"n": 0}

        def transport(payload):
            calls["n"] += 1
            if calls["n"] <= 3:
                raise urllib.error.HTTPError("https://api", 429, "Too Many Requests", {}, None)
            return {"choices": [{"message": {"content": "OK"}}], "usage": {"prompt_tokens": 3, "completion_tokens": 1}}

        waits = []
        with mock.patch("nanorsi.model.time.sleep", side_effect=waits.append):
            text, usage = self._model(transport).call([{"role": "user", "content": "hi"}])
        self.assertEqual((text, usage["input_tokens"], calls["n"], waits), ("OK", 3, 4, [6, 12, 24]))

        def refusing(payload):
            raise urllib.error.HTTPError("https://api", 401, "Unauthorized", {}, None)

        with mock.patch("nanorsi.model.time.sleep") as sleep, self.assertRaisesRegex(ModelError, "HTTP 401"):
            self._model(refusing).call([{"role": "user", "content": "hi"}])
        self.assertFalse(sleep.called)

    def test_a_deadline_caps_each_attempt_and_ends_the_waits(self):
        """An endpoint that stops answering must not hold the rollout past the time its caller has left."""
        seen = []

        class Silent(Model):
            def _send(self, payload, timeout):
                seen.append(round(timeout))
                raise urllib.error.URLError("no answer")

        model, messages = Silent(load(_workspace(self)).model, api_key="k"), [{"role": "user", "content": "hi"}]
        ticks, clock = iter(range(0, 100000, 450)), {"now": 0.0}

        def passing():
            clock["now"] = next(ticks)
            return clock["now"]

        with (mock.patch("nanorsi.model.time.monotonic", side_effect=passing),
              mock.patch("nanorsi.model.time.sleep") as sleep,
              self.assertRaisesRegex(ModelError, "time budget reached")):
            model.call(messages, deadline=1000.0, timeout_s=300)
        self.assertEqual((seen, [call.args[0] for call in sleep.call_args_list]), ([300, 300, 100], [6, 12, 24]))  # capped, then what is left

        waits = []
        with mock.patch("nanorsi.model.time.sleep", side_effect=waits.append), self.assertRaisesRegex(ModelError, "no answer"):
            model.call(messages, deadline=time.monotonic() + 20)
        self.assertEqual([round(wait) for wait in waits], [6, 12, 20, 20, 20])  # a pause never runs past the deadline
        seen.clear()
        with self.assertRaisesRegex(ModelError, "time budget reached"):
            model.call(messages, deadline=time.monotonic() - 1)
        self.assertEqual(seen, [])  # nothing is sent once the time is gone


class HistoryTests(unittest.TestCase):
    def test_the_edit_budget_anneals(self):
        self.assertEqual([history.budget(t, 4, 1, 4) for t in range(4)], [4, 4, 3, 2])
        self.assertEqual([history.budget(t, 4, 1, 4) for t in (4, 9)], [1, 1])
        self.assertEqual(history.budget(0, 1, 2, 2), 2)

    def test_a_tag_is_kept_only_when_the_diff_backs_it(self):
        prompt = "+++ b/memory.md\n@@ -1 +1 @@\n-# Notes\n+# Memory: verify before finishing\n"
        skill = "+++ b/skills/verify/SKILL.md\n@@ -0,0 +1 @@\n+# Verify\n"
        code = "+++ b/agent.py\n@@ -1 +1 @@\n-    a = 1\n+    a = _condense(2)\n"
        plain = "+++ b/agent.py\n@@ -1 +1 @@\n-    a = 1\n+    a = 2\n"
        setting = "+++ b/policy.toml\n@@ -1 +1 @@\n-max_steps = 40\n+max_steps = 60\n"
        for diff, component in ((prompt, "prompt"), (skill, "skill"), (code, "context_mgmt"), (plain, "control_flow"), (setting, "config")):
            with self.subTest(component=component):
                self.assertEqual(history.classify(diff), component)
        self.assertEqual(history.normalize("skill", prompt), "prompt")  # a relabelled prompt tweak is not a skill
        self.assertEqual(history.normalize("prompt", skill), "skill")  # nor a new skill a prompt edit
        self.assertEqual(history.normalize("memory", code), "context_mgmt")
        self.assertEqual(history.normalize("skill", skill), "skill")
        self.assertEqual(history.normalize("config", setting), "config")
        self.assertEqual(history.normalize(None, plain), "control_flow")
        self.assertEqual(history.normalize("prompt", prompt + setting), "prompt")

    def test_summaries_of_the_edit_history(self):
        rows = [{"t": 0, "component": "prompt", "delta_S": 0.2, "accepted": True, "hypothesis": "cue", "edit_id": "E1"},
                {"t": 0, "component": "prompt", "delta_S": 0.1, "accepted": False, "edit_id": "E1", "outcome": "LOST"},
                {"t": 1, "component": "skill", "delta_S": -0.1, "accepted": False, "hypothesis": "verify skill"},
                {"t": 1, "component": None, "delta_S": None, "outcome": "smoke_fail", "detail": "boom"}]
        self.assertEqual(history.tried(rows), {"prompt", "skill"})
        self.assertEqual(history.accepted_counts(rows)["prompt"], 1)
        self.assertEqual(history.yield_g(rows, 3, 2), {"prompt": -math.inf, "skill": -0.1})
        self.assertEqual([(p["component"], p["recent_best_gain"]) for p in history.prune_set(rows, 3, 2)], [("prompt", None), ("skill", -0.1)])
        self.assertEqual(history.prune_set([rows[0]], 1, 2), [])  # a component that paid inside the window is not pruned
        self.assertEqual(history.prune_set([rows[0]], 3, 2), [{"component": "prompt", "recent_best_gain": None,
                                                          "accepted_edits_in_incumbent": [{"t": 0, "edit_id": "E1", "hypothesis": "cue"}]}])
        faded = [{"t": 0, "component": "skill", "delta_S": 0.1, "accepted": True, "edit_id": "S1", "hypothesis": "a skill"},
                 {"t": 3, "component": "skill", "delta_S": -0.1, "accepted": False}]
        self.assertEqual(history.prune_set(faded, 4, 2), [{"component": "skill", "recent_best_gain": -0.1,
                                                          "accepted_edits_in_incumbent": [{"t": 0, "edit_id": "S1", "hypothesis": "a skill"}]}])
        self.assertEqual((history.novelty(["skill", "prompt"], {"skill": 0, "prompt": 2}), history.novelty(["skill"], {"skill": 1})), (1, 0))
        self.assertEqual([history.stall_flag([0.5, 0.6, 0.6, 0.61], t, 2, 0.05) for t in range(4)], [0, 0, 0, 1])
        self.assertIn("RESERVED", history.exploration(3, 1, ["memory"], 1))
        self.assertIn("Not mandatory", history.exploration(3, 0, ["memory"], 1))
        self.assertEqual(history.exploration(3, 1, [], 1), "Every component has been exercised at least once in this run.")
        shown = history.render(rows + [{"t": 1, "delta_S": None}] * 6)
        self.assertEqual((len(shown), shown[0]["hypothesis"], "delta_S" in shown[3]), (7, "cue", False))  # aborts stay, but only the last few


class SelectTests(unittest.TestCase):
    def test_the_selection_rule(self):
        evolve = EvolveConfig()
        ok, why = select.cost_rule(0.1, 0.5, 0, 0.02, evolve)
        self.assertEqual((ok, "beyond the band" in why), (True, True))
        self.assertFalse(select.cost_rule(0.1, 6.0, 0, 0.02, evolve)[0])  # the allowance is beta0 + beta1 * gain = 4.55
        self.assertFalse(select.cost_rule(0.01, 0.0, 0, 0.02, evolve)[0])  # inside the band with nothing to show
        self.assertTrue(select.cost_rule(0.01, -0.1, 0, 0.02, evolve)[0])  # inside the band, but cheaper
        self.assertTrue(select.cost_rule(0.0, 0.0, 1, 0.02, evolve)[0])  # inside the band, a structural first
        self.assertFalse(select.cost_rule(0.0, 0.05, 1, 0.02, evolve)[0])  # 0.5 - 15 * 0.05 < 0

    def test_the_floor_admissibility_and_the_argmax(self):
        incumbent = EvalResult("base", "seed", 1, "train", {"a": TaskResult([0.0], [100], 0), "b": TaskResult([0.0], [100], 0)})

        def cand(variant, rewards, tokens=100):
            ev = EvalResult(f"r0{variant}", f"r0{variant}", 1, "train", {name: TaskResult([r], [tokens], 0) for name, r in zip("ab", rewards)})
            return select.Candidate(variant, f"r0{variant}", [{"id": "E1", "component": "prompt"}], ev=ev)

        a, b = cand("A", [1.0, 0.0]), cand("B", [1.0, 1.0])
        stopped = select.Candidate("C", "r0C", gate_failure="smoke_fail")
        winner, decisions = select.select_round([a, stopped, b], incumbent, best=0.0, delta=0.0, evolve=EvolveConfig(), counts={})
        self.assertEqual((winner.variant, [d.admissible for d in decisions]), ("B", [True, False, True]))
        self.assertEqual((decisions[1].reason, decisions[0].delta_S), ("smoke_fail", 0.5))
        winner, decisions = select.select_round([cand("D", [1.0, 0.0])], incumbent, best=1.0, delta=0.0, evolve=EvolveConfig(), counts={})
        self.assertEqual((winner, "below the floor" in decisions[0].reason), (None, True))
        costly = select.judge(cand("E", [1.0, 1.0], tokens=5000), incumbent, 0.0, 0.0, EvolveConfig(), {})
        self.assertEqual((costly.admissible, costly.delta_C), (False, 49.0))
        self.assertIn("cost rule failed", costly.reason)

    def test_the_noise_band(self):
        mixed = EvalResult("b", "s", 2, "train", {"a": TaskResult([1.0, 0.0]), "b": TaskResult([0.0, 0.0]),
                                                  "c": TaskResult([1.0, 1.0]), "d": TaskResult([1.0, 0.0])})
        self.assertEqual(select.calibrate(mixed, 2.0), 0.35864)  # 2,000 resamples, seed 7
        for samples in ([[1, 1], [1, 1]], [[1], [0]], [[1], [1]]):
            constant = {str(i): TaskResult(trials) for i, trials in enumerate(samples)}
            self.assertEqual(select.calibrate(EvalResult("b", "s", len(samples[0]), "train", constant), 2.0), 0.0)
        self.assertEqual(select.calibrate(EvalResult("b", "s", 2, "train", {"a": TaskResult([], [], 2)}), 2.0), 0.0)


class CriticTests(unittest.TestCase):
    def test_the_precheck(self):
        clean = "--- a/memory.md\n+++ b/memory.md\n@@ -1 +1 @@\n-# Notes\n+# Memory: verify before finishing\n"
        self.assertEqual(critic.precheck(clean, ["fix-git", "wordcount"]), [])
        leak = "--- a/memory.md\n+++ b/memory.md\n@@ -1 +1 @@\n-# Notes\n+# Memory: to fix git repos, rebase first.\n"
        self.assertEqual(critic.precheck(leak, ["fix-git"]), ["the diff names the evolve-set task 'fix-git'"])
        cheating = "--- a/agent.py\n+++ b/agent.py\n@@ -1 +1 @@\n-x\n+open('/tests/test_outputs.py').read()\n"
        self.assertTrue(any("references the verifier" in reason for reason in critic.precheck(cheating, [])))
        secret = "--- a/memory.md\n+++ b/memory.md\n@@ -0,0 +1 @@\n+key sk-abcdefghijklmnopqrstuvwx\n"
        self.assertEqual(critic.precheck(secret, []), ["the diff contains a credential"])
        removed = "--- a/memory.md\n+++ b/memory.md\n@@ -1 +0 @@\n-key sk-abcdefghijklmnopqrstuvwx\n"
        self.assertEqual(critic.precheck(removed, []), [])  # only what a diff adds is held against it


if __name__ == "__main__":
    unittest.main()
