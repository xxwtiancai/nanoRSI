"""The whole search offline, on the shipped smoke benchmark, with a scripted endpoint: every
shell command, check script, dry run, ledger write and report is real; only the model is."""
import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from nanorsi import cli, harness, history
from nanorsi.ledger import Ledger
from nanorsi.templates import render
from tests._stub import MARKER, StubTransport


def _workspace(test, *overrides) -> Path:
    tmp = Path(tempfile.mkdtemp())
    test.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
    root = tmp / "ws"
    render(root, goal="g")
    path = root / "nanorsi.toml"
    text = path.read_text(encoding="utf-8").replace('model = "configure-your-model"', 'model = "stub"').replace(
        'base_url = ""', 'base_url = "http://stub/v1"')
    for section, key, value in overrides:
        text = cli._set_key(text, section, key, value)
    path.write_text(text, encoding="utf-8")
    return root


def _cli(argv, stub=None):
    """(exit code, stdout, stderr): results on stdout, progress and errors on stderr."""
    out, err = io.StringIO(), io.StringIO()
    cli._TRANSPORT = stub or StubTransport()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(argv)
    finally:
        cli._TRANSPORT = None
    return code, out.getvalue(), err.getvalue()


def _json(argv, stub=None) -> dict:
    code, out, err = _cli(argv, stub)
    assert code == 0, err
    return json.loads(out)


def _events(root: Path, event: str) -> list[dict]:
    return [row for row in Ledger(root / ".nanorsi" / "ledger.jsonl").events() if row.get("event") == event]


def _evolved(test, *overrides, stub=None) -> Path:
    root = _workspace(test, *overrides)
    _json(["evolve", "--workspace", str(root)], stub)
    return root


class LoopTests(unittest.TestCase):
    def test_stalled_round_reserves_only_untried_components_in_order(self):
        root = _evolved(self, ("evolve", "stall_window", 1), ("evolve", "delta", 1.0),
                        ("evolve", "proposer_turns", 5))
        first, second = _events(root, "round")
        self.assertEqual(first["reserved"], [])
        self.assertTrue(second["stalled"])
        self.assertEqual(second["reserved"], [c for c in history.K if c != "prompt"])

    def test_an_improving_candidate_is_adopted_a_tied_one_is_lost_and_a_neutral_one_refused(self):
        stub = StubTransport()
        root = _workspace(self)
        result = _json(["evolve", "--workspace", str(root)], stub)
        self.assertEqual((result["harness"], result["rounds"], result["evolve"]["S"]), ("r0A", 2, 1.0))
        self.assertEqual(result["budget"]["rollouts"], 20)  # 4 for the baseline, then 2 candidates x 4 tasks, twice
        self.assertEqual(result["budget"]["search_calls"], 16)  # per round: the analyst, a digester per trace, 2 proposers, 2 critics
        self.assertEqual(sum(role == "analyst" for role, _detail in stub.calls), 2 * result["rounds"])  # a report ends the analyst's loop
        rounds = _events(root, "round")
        base = _events(root, "baseline")[0]["S"]
        self.assertLess(base, 0.5)  # some checks of the smoke tasks pass on work nobody did: the score is partial credit
        self.assertEqual([(row["winner"], row["incumbent_S"], row["budget"]) for row in rounds], [("r0A", base, 4), (None, 1.0, 3)])
        self.assertIn("within the band", rounds[1]["candidates"][0]["decision"]["reason"])
        edits = sorted((row["t"], row["label"], row["outcome"]) for row in _events(root, "edit"))
        self.assertEqual(edits, [(0, "r0A", "ACCEPTED"), (0, "r0B", "LOST"), (1, "r1A", "REJECTED"), (1, "r1B", "REJECTED")])
        state = root / ".nanorsi"
        self.assertIn(MARKER, (state / "harness" / "r0A" / "memory.md").read_text())
        self.assertNotIn(MARKER, (state / "harness" / "seed" / "memory.md").read_text())
        for path in ("rounds/r0/report.json", "rounds/r0/traces/wordcount.txt", "rounds/r0/digests/wordcount.failure.json",
                     "rounds/r0/A/attempt1/proposer.md", "rounds/r0/A/attempt1/critic.md", "rounds/r0/A/diff.patch",
                     "evals/base.train.json"):
            self.assertTrue((state / path).is_file(), path)
        self.assertIn("# VERIFIER", (state / "rounds" / "r0" / "traces" / "wordcount.txt").read_text())
        ledger = Ledger(state / "ledger.jsonl")
        self.assertEqual(ledger.verify(), len(ledger.events()))

        self.assertEqual(_json(["freeze", "--workspace", str(root)], stub)["harness"], "r0A")
        self.assertIn(MARKER, (root / "harness.final" / "memory.md").read_text())
        scored = _json(["eval", "--workspace", str(root)], stub)
        self.assertEqual(scored["r0A"]["S"], 1.0)
        self.assertEqual((scored["seed"]["S"], scored["seed"]["graded"]), (0.0, 2))  # the test tasks give no partial credit
        self.assertEqual(_events(root, "freeze")[0]["tree_digest"], harness_digest(root / "harness.final"))
        code, _out, err = _cli(["eval", "--workspace", str(root)], stub)
        self.assertEqual((code, "already scored" in err), (1, True))  # the test split is scored once
        code, _out, err = _cli(["eval", "--workspace", str(root), "--split", "holdout"], stub)
        self.assertEqual((code, "has no tasks" in err), (1, True))  # this workspace holds nothing out
        code, out, _err = _cli(["report", "--workspace", str(root)], stub)
        self.assertEqual(code, 0)
        self.assertIn(f"| 1 | 4 | 0 | {base:.4f} |", out)  # display rounds from 1, preserve zero-based ledger IDs
        self.assertIn("| r0A | 100.0% | 2/2 |", out)
        # With a single trial per task, every within-task resample is identical.
        self.assertIn("delta = 0.0000 (calibrated)", out)

    def test_a_proposal_naming_a_task_is_refused_before_any_evaluation_and_repaired(self):
        stub = StubTransport(proposer="leak")
        root = _evolved(self, stub=stub)
        refused = root / ".nanorsi" / "rounds" / "r0" / "A" / "attempt1" / "verdict.json"
        verdict = json.loads(refused.read_text())
        self.assertEqual((verdict["checked"], verdict["ok"]), ("precheck", False))
        self.assertTrue(any("names the evolve-set task 'wordcount'" in reason for reason in verdict["reasons"]))
        second = (refused.parent.parent / "attempt2" / "proposer.md").read_text()
        self.assertIn("WHY YOUR LAST PROPOSAL WAS REFUSED", second)
        for row in _events(root, "scored"):  # no trial ever ran the leaky tree
            self.assertNotIn("Task wordcount", (Path(row["rollout"]["run_dir"]) / "harness" / "memory.md").read_text())
        self.assertEqual(_events(root, "round")[0]["winner"], "r0A")

    def test_a_candidate_whose_code_crashes_is_stopped_at_the_dry_run_and_never_evaluated(self):
        root = _evolved(self, stub=StubTransport(proposer="crash"))
        edits = _events(root, "edit")
        self.assertEqual({row["outcome"] for row in edits}, {"smoke_fail"})
        self.assertTrue(all(row["delta_S"] is None and row["component"] == "control_flow" for row in edits))
        self.assertFalse([row for row in _events(root, "scored") if row["job"] != "base"])
        gates = json.loads((root / ".nanorsi" / "rounds" / "r0" / "A" / "gates.json").read_text())
        self.assertIn("the candidate is broken", gates["smoke"]["error"])

    def test_an_over_budget_bundle_and_a_tree_that_does_not_compile_are_bounced_back(self):
        for mode, needle in (("over_budget", "exceed this round's budget of 1"), ("broken", "does not compile")):
            with self.subTest(mode=mode):
                root = _evolved(self, ("evolve", "edits_max", 1), stub=StubTransport(proposer=mode))
                state = root / ".nanorsi" / "rounds" / "r0"
                self.assertIn(needle, (state / "A" / "attempt1" / "proposer.md").read_text())
                self.assertEqual(len(json.loads((state / "A" / "gates.json").read_text())["edits"]), 1)
                self.assertEqual(_events(root, "round")[0]["winner"], "r0A")
                self.assertEqual(_events(root, "round")[0]["budget"], 1)

    def test_the_critic_can_refuse_and_the_proposer_repairs(self):
        stub = StubTransport(critic_rejects_first=True)
        root = _evolved(self, stub=stub)
        first = json.loads((root / ".nanorsi" / "rounds" / "r0" / "A" / "attempt1" / "verdict.json").read_text())
        self.assertEqual((first["checked"], first["verdict"]), ("review", "reject"))
        self.assertIn("bundles two independent changes", (root / ".nanorsi" / "rounds" / "r0" / "A" / "attempt2" / "proposer.md").read_text())
        self.assertGreaterEqual(stub.critic_calls, 4)

    def test_a_proposer_that_changes_nothing_leaves_no_candidate_and_spends_no_trials(self):
        root = _workspace(self, ("evolve", "proposer_turns", 5))
        result = _json(["evolve", "--workspace", str(root)], StubTransport(proposer="nothing"))
        self.assertEqual((result["harness"], result["budget"]["rollouts"]), ("seed", 4))
        self.assertEqual({row["outcome"] for row in _events(root, "edit")}, {"no_proposal"})
        self.assertFalse([row for row in _events(root, "scored") if row["job"] != "base"])

    def test_a_read_outside_the_harness_is_refused_and_the_proposal_goes_on(self):
        root = _evolved(self, stub=StubTransport(proposer="jailed"))
        self.assertIn("outside the harness directory", (root / ".nanorsi" / "rounds" / "r0" / "A" / "attempt1" / "proposer.md").read_text())
        self.assertEqual(_events(root, "round")[0]["winner"], "r0A")

    def test_a_skill_is_tagged_from_the_diff_and_lands_the_novelty_term(self):
        root = _evolved(self, stub=StubTransport(proposer="skill"))
        edits = [(row["label"], row["component"]) for row in _events(root, "edit") if row["t"] == 0]
        self.assertEqual(sorted(edits), [("r0A", "prompt"), ("r0A", "skill"), ("r0B", "prompt"), ("r0B", "skill")])
        self.assertTrue((root / ".nanorsi" / "harness" / "r0A" / "skills" / "verify" / "SKILL.md").is_file())
        self.assertEqual(_events(root, "round")[0]["candidates"][0]["decision"]["novelty"], 1)

    def test_resume_reuses_finished_work_and_the_seed_and_the_splits_stay_pinned(self):
        stub = StubTransport()
        root = _workspace(self)
        first = _json(["evolve", "--workspace", str(root)], stub)
        again = _json(["evolve", "--workspace", str(root)], stub)
        self.assertEqual((again["rounds"], again["budget"]), (2, first["budget"]))
        memory = root / "harness" / "memory.md"
        memory.write_text(memory.read_text() + "\n- edited after the run started\n")
        code, _out, err = _cli(["evolve", "--workspace", str(root)], stub)
        self.assertEqual((code, "the seed harness changed" in err), (1, True))
        memory.write_text(memory.read_text().replace("\n- edited after the run started\n", ""))
        manifest = json.loads((root / "tasks" / "manifest.json").read_text(encoding="utf-8"))
        manifest["tasks"][0]["split"], manifest["tasks"][4]["split"] = "val", "train"
        (root / "tasks" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        code, _out, err = _cli(["evolve", "--workspace", str(root)], stub)
        self.assertEqual((code, "task splits changed" in err), (1, True))

    def test_the_budget_stops_the_run_and_a_rerun_continues_without_repeating_finished_trials(self):
        stub = StubTransport()
        root = _workspace(self, ("budget", "max_rollouts", 6))
        stopped = _json(["evolve", "--workspace", str(root)], stub)
        self.assertIn("rollout budget is spent", stopped["stopped"])
        self.assertEqual((_events(root, "round"), stopped["harness"]), ([], "seed"))
        path = root / "nanorsi.toml"
        path.write_text(cli._set_key(path.read_text(encoding="utf-8"), "budget", "max_rollouts", 40))
        done = _json(["evolve", "--workspace", str(root)], stub)
        self.assertEqual((done["harness"], done["budget"]["rollouts"]), ("r0A", 20))
        self.assertEqual(len(_events(root, "round")), 2)


class HoldoutTests(unittest.TestCase):
    def test_a_holdout_split_is_scored_once_after_the_freeze_and_never_read_by_the_search(self):
        stub = StubTransport()
        root = _workspace(self)
        path = root / "tasks" / "manifest.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        next(task for task in data["tasks"] if task["task_id"] == "size-report")["split"] = "holdout"
        path.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(_cli(["eval", "--workspace", str(root), "--split", "holdout"], stub)[0], 1)  # nothing is archived yet
        _json(["evolve", "--workspace", str(root)], stub)
        self.assertNotIn("size-report", {row["task"] for row in _events(root, "scored")})  # the search ran train tasks only
        early = _cli(["eval", "--workspace", str(root), "--split", "holdout"], stub)
        self.assertEqual((early[0], "scored only after" in early[2]), (1, True))
        self.assertEqual(_events(root, "configured")[0]["splits"]["holdout"], ["size-report"])
        _json(["freeze", "--workspace", str(root)], stub)
        scored = _json(["eval", "--workspace", str(root), "--split", "holdout"], stub)
        self.assertEqual({label: (row["graded"], row["expected"]) for label, row in scored.items() if label != "usage"},
                         {"seed": (1, 1), "r0A": (1, 1)})
        self.assertEqual({row["split"] for row in _events(root, "scored") if row["task"] == "size-report"}, {"holdout"})
        code, _out, err = _cli(["eval", "--workspace", str(root), "--split", "holdout"], stub)
        self.assertEqual((code, "already scored" in err), (1, True))


class StandingTests(unittest.TestCase):
    def test_a_fresh_workspace_reports_the_seed_and_refuses_to_freeze_or_score(self):
        root = _workspace(self)
        code, out, _err = _cli(["report", "--workspace", str(root)])
        self.assertEqual((code, out.startswith("# nanoRSI report — smoke-lab"), "none — the run is open" in out), (0, True, True))
        self.assertEqual(_cli(["freeze", "--workspace", str(root)])[0], 1)
        self.assertIn("nothing to freeze", _cli(["freeze", "--workspace", str(root)])[2])
        self.assertEqual(_cli(["eval", "--workspace", str(root)])[0], 1)


def harness_digest(directory: Path) -> str:
    return harness.digest(harness.read_tree(directory))


if __name__ == "__main__":
    unittest.main()
