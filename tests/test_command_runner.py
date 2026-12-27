"""The path a real benchmark takes: `runner.kind = "command"`. A workspace command receives
NANORSI_REQUEST and answers NANORSI_RESULT, and may fuse the verification into `score.json`
in the rollout directory (no [eval] command). The Terminal-Bench adapter is exactly this, so
the protocol is exercised offline with a scripted command instead of Docker."""
import sys
import types
import unittest
from pathlib import Path

from nanorsi import cli, harness, runner
from nanorsi.config import load
from nanorsi.ledger import Ledger
from tests._stub import MARKER, StubTransport
from tests.test_loop import _events, _json, _workspace

STUB_RUNNER = '''"""A stand-in for a benchmark runner, the shape of examples/benchmarks/terminal_bench/runner.py."""
import json, os
from pathlib import Path

request = json.loads(Path(os.environ["NANORSI_REQUEST"]).read_text(encoding="utf-8"))
out = Path(request["output_dir"])
solved = "{marker}" in (Path(request["harness_dir"]) / "memory.md").read_text(encoding="utf-8")
dead = "rotate-logs" in request["task"]["task_id"]  # the model endpoint failed this rollout at its first turn
(out / "sandbox.txt").write_text("ran", encoding="utf-8")
Path(os.environ["NANORSI_RESULT"]).write_text(json.dumps(
    {{"ok": not dead, "finished": solved and not dead, "trajectory": "trajectory of " + request["label"],
     "usage": {{}} if dead else {{"calls": 3, "input_tokens": 30, "output_tokens": 6}},
     "error": "model call failed" if dead else "", "steps": 0 if dead else 3, "seconds": 1.5}}), encoding="utf-8")
if not dead:  # fused verification: the reward arrives with the rollout, pass or fail
    (out / "score.json").write_text(json.dumps({{"n_passed": int(solved), "n_criteria": 1, "all_pass": solved}}), encoding="utf-8")
'''


def _command_workspace(test) -> Path:
    root = _workspace(test)
    (root / "stub_runner.py").write_text(STUB_RUNNER.format(marker=MARKER), encoding="utf-8")
    path = root / "nanorsi.toml"
    text = path.read_text(encoding="utf-8")
    for section, key, value in (("runner", "kind", "command"), ("runner", "command", [sys.executable, str(root / "stub_runner.py")]),
                                ("eval", "command", []), ("evolve", "max_missing_frac", 0.5)):
        text = cli._set_key(text, section, key, value)
    path.write_text(text, encoding="utf-8")
    config = load(root)
    assert (config.runner.kind, config.eval_command) == ("command", [])
    return root


class CommandRunnerTests(unittest.TestCase):
    def test_command_runner_with_fused_scores_drives_the_whole_loop(self):
        stub = StubTransport()
        root = _command_workspace(self)
        result = _json(["evolve", "--workspace", str(root)], stub)
        # the dead trial is missing, not zero: it is retried once and then left out of the score
        self.assertEqual((result["harness"], result["evolve"]["S"]), ("r0A", 1.0))
        self.assertFalse([call for call in stub.calls if call[0] == "agent"])  # the built-in agent never runs
        evals = {row["job"]: row for row in _events(root, "eval") if row["split"] == "train"}
        self.assertEqual((evals["base"]["S"], evals["base"]["missing"]), (0.0, 1))
        self.assertEqual(next(row for job, row in evals.items() if job.startswith("r0A"))["missing"], 1)
        dead = [row for row in _events(root, "scored") if row["task"] == "rotate-logs"]
        self.assertEqual(len(dead), 2 * 5)  # every measurement runs it twice: once more after it had no verdict
        self.assertTrue(all((row["graded"], row["reward"], row["score"]) == (False, None, None) for row in dead))
        rollout = next(row for row in _events(root, "scored") if row["task"] == "wordcount" and row["job"] != "base")["rollout"]
        self.assertEqual((rollout["steps"], rollout["usage"]["calls"], rollout["trajectory_chars"]),
                         (3, 3, len("trajectory of " + rollout["label"])))
        self.assertTrue((Path(rollout["run_dir"]) / "harness" / "memory.md").is_file())  # the command saw the candidate's tree
        self.assertEqual(Ledger(root / ".nanorsi" / "ledger.jsonl").usage()["rollouts"], 25)  # 5 per measurement: 4 tasks and one retry
        _json(["freeze", "--workspace", str(root)], stub)
        scored = _json(["eval", "--workspace", str(root)], stub)
        self.assertEqual({label: item["S"] for label, item in scored.items() if "S" in item}, {"seed": 0.0, "r0A": 1.0})

    def test_a_command_that_answers_nothing_is_an_error_not_a_rollout(self):
        root = _workspace(self)
        tree = harness.read_tree(root / "harness")
        task = {"task_id": "t", "instruction": "", "setup": "", "extra": {}}

        def run(command: list[str], label: str, timeout_s: int = 30):
            settings = types.SimpleNamespace(kind="command", command=command, timeout_s=timeout_s, workers=1)
            return runner.run(types.SimpleNamespace(runner=settings), None, root, task, tree, label, root / ".nanorsi" / "runs" / label)

        missing = run(["true"], "missing")
        self.assertEqual((missing.ok, missing.finished, missing.error), (False, False, "runner exit 0 without result.json"))
        slow = run(["sleep", "5"], "slow", timeout_s=1)
        self.assertEqual((slow.ok, slow.error), (False, "runner timed out"))
        broken = run(["sh", "-c", 'echo not json > "$NANORSI_RESULT"'], "broken")
        self.assertTrue(broken.error.startswith("runner protocol error"))
        self.assertFalse((root / ".nanorsi" / "runs" / "missing" / "score.json").exists())  # an error is ungraded, never zero


if __name__ == "__main__":
    unittest.main()
