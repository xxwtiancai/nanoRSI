"""The path a real benchmark takes: `runner.kind = "command"`. A workspace command receives
NANORSI_REQUEST and answers NANORSI_RESULT, and may fuse the verification into `score.json`
in the rollout directory (no [eval] command). The Terminal-Bench adapter is exactly this, so
the protocol is exercised offline with a scripted command instead of Docker."""
import json
import sys
import types
import unittest
from pathlib import Path

from nanorsi import harness, runner
from nanorsi.config import load_config
from tests._stub import MARKER, StubTransport
from tests.test_loop import _cli, _run, _workspace

STUB_RUNNER = '''"""A stand-in for a benchmark runner, the shape of examples/benchmarks/terminal_bench/runner.py."""
import json, os
from pathlib import Path

request = json.loads(Path(os.environ["NANORSI_REQUEST"]).read_text(encoding="utf-8"))
out = Path(request["output_dir"])
solved = "{marker}" in (Path(request["harness_dir"]) / "memory.md").read_text(encoding="utf-8")
ungradable = "dedupe-errors" in request["task"]["task_id"]  # this task's verifier never runs here
dead = "rotate-logs" in request["task"]["task_id"]  # the model endpoint failed this rollout at its first turn
(out / "sandbox.txt").write_text("ran", encoding="utf-8")
Path(os.environ["NANORSI_RESULT"]).write_text(json.dumps(
    {{"ok": not dead, "finished": solved and not dead, "trajectory": "trajectory of " + request["label"],
     "usage": {{}} if dead else {{"calls": 3, "input_tokens": 30, "output_tokens": 6}},
     "error": "model call failed" if dead else "", "steps": 0 if dead else 3, "seconds": 1.5}}), encoding="utf-8")
if not ungradable:  # fused verification: the reward arrives with the rollout, pass or fail
    (out / "score.json").write_text(json.dumps({{"n_passed": int(solved), "n_criteria": 1, "all_pass": solved}}), encoding="utf-8")
'''


def _command_workspace(test) -> Path:
    root = _workspace(test)
    (root / "stub_runner.py").write_text(STUB_RUNNER.format(marker=MARKER), encoding="utf-8")
    path = root / "nanorsi.toml"
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[lines.index("kind = \"agent\"")] = f'kind = "command"\ncommand = {json.dumps([sys.executable, str(root / "stub_runner.py")])}'
    lines[lines.index("[eval]") + 1] = "command = []"  # the runner fuses the verification: nothing left to call
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert load_config(path).eval_command == []
    return root


class CommandRunnerTests(unittest.TestCase):
    def test_command_runner_with_fused_scores_drives_the_whole_loop(self):
        stub = StubTransport()
        root = _command_workspace(self)
        result, session, config, ledger = _run(root, stub)
        self.assertEqual([record["decision"] for record in result["generations"]], ["accept", "stall", "stall"])
        self.assertIn(MARKER, result["final"]["memory.md"])
        self.assertFalse([call for call in stub.calls if call[0] == "agent"])  # the built-in agent never runs

        scored = [row for row in ledger.events() if row.get("event") == "scored"]
        ungraded = [row for row in scored if row["task"].endswith("dedupe-errors")]
        self.assertTrue(ungraded)
        self.assertTrue(all((row["graded"], row["reward"], row["score"]) == (False, None, None) for row in ungraded))
        # the verifier still graded the workspace the dead rollout left behind; that zero is not the harness's
        dead = [row for row in scored if row["task"].endswith("rotate-logs")]
        self.assertTrue(dead)
        self.assertTrue(all((row["graded"], row["reward"], row["score"]) == (False, None, None) for row in dead))
        first = result["generations"][0]["children"][0]
        self.assertEqual((first["val_passed"], first["parent_passed"], first["graded_n"]), (1.0, 0.0, 1))  # compared on the one task graded for both
        rollout = next(row for row in scored if row["label"] == "g1/c1" and row["graded"])["rollout"]
        self.assertEqual((rollout["steps"], rollout["usage"]["calls"], rollout["trajectory_chars"]), (3, 3, len("trajectory of g1/c1")))
        self.assertTrue((Path(rollout["run_dir"]) / "harness" / "memory.md").is_file())  # the command saw the child's tree
        self.assertEqual(ledger.usage()["rollouts"], 2 + 3 * (4 + 2 + 2 + 2))
        self.assertEqual(ledger.verify(), len(ledger.events()))

        self.assertEqual(_cli(["freeze", "--workspace", str(root)]), 0)
        self.assertEqual(_cli(["eval", "--workspace", str(root)]), 0)
        rows = [row for row in ledger.events() if row.get("event") == "scored" and row.get("split") == "test"]
        self.assertEqual(sorted((row["label"], row["reward"]) for row in rows),
                         [("final/test", 1.0), ("final/test", 1.0), ("seed/test", 0.0), ("seed/test", 0.0)])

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
