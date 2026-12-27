"""The Terminal-Bench profiles choose their tasks without looking at a test result: the quick
profile is the committed train and validation tasks the seed harness failed in the study plus
the first four committed test tasks; the study profile is the committed split as it is. The uv
cache reads the versions the task test scripts pin and writes what their installer would."""
import hashlib
import importlib.util
import io
import json
import sys
import tarfile
import tempfile
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

BENCHMARK = Path(__file__).resolve().parents[1] / "examples" / "benchmarks" / "terminal_bench"
sys.path.insert(0, str(BENCHMARK))  # the adapter's files import each other as siblings, as Harbor loads them
spec = importlib.util.spec_from_file_location("tb_prepare", BENCHMARK / "prepare.py")
prepare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)
spec = importlib.util.spec_from_file_location("tb_seed_uv", BENCHMARK / "seed_uv.py")
seed_uv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seed_uv)
COMMITTED = json.loads((BENCHMARK / "splits" / "nano.json").read_text(encoding="utf-8"))["splits"]


class TerminalBenchProfiles(unittest.TestCase):
    def test_the_quick_profile_is_drawn_from_the_committed_train_and_validation_tasks(self):
        chosen = prepare.profile_splits("mini", COMMITTED)
        self.assertEqual((len(chosen["train"]), len(chosen["val"]), len(chosen["test"])), (2, 2, 4))
        for split in ("train", "val"):
            self.assertTrue(set(chosen[split]) <= set(COMMITTED[split]), split)
        self.assertEqual(chosen["test"], COMMITTED["test"][:4])

    def test_the_study_profile_is_the_committed_split_with_its_holdout(self):
        whole = prepare.profile_splits("nano", COMMITTED)
        self.assertEqual(whole, COMMITTED)  # the holdout is scored once after a freeze, like val and test

    def test_the_quick_profile_refuses_a_split_it_was_not_defined_on(self):
        with self.assertRaises(SystemExit):
            prepare.profile_splits("mini", {**COMMITTED, "val": ["some-other-task"]})


class WorkspaceTests(unittest.TestCase):
    def test_a_prepared_workspace_loads_with_its_charter_and_briefs(self):
        from nanorsi import analyze
        from nanorsi.config import load
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "tb"
            (root / "tasks").mkdir(parents=True)
            args = types.SimpleNamespace(rounds=2, trials=2, candidates=2, fail_traces=6, delta="calibrate", calibration_runs=1, model="m",
                                         base_url="http://x/v1", api_key_file="~/.nanorsi/keys/provider.key", workers=2,
                                         runner_timeout_s=3000, max_rollouts=40, max_calls=40, proxy="")
            prepare.write_config(root, args)
            config = load(root)
            self.assertEqual((config.runner.kind, config.evolve.rounds, config.evolve.trials, config.evolve.delta),
                             ("command", 2, 2, None))
            self.assertEqual((config.constitution, config.briefs, config.eval_command), ("search/constitution.md", "search/briefs.md", []))
            text = (root / "nanorsi.toml").read_text(encoding="utf-8")
            self.assertIn(str(Path("~/.nanorsi/keys/provider.key").expanduser()), text)  # as given, expanded
            self.assertEqual(sorted(analyze.briefs(BENCHMARK / "search" / "briefs.md")), ["analyst", "critic", "digester", "proposer"])
            self.assertEqual(prepare.seed_loop(), BENCHMARK.parents[2] / "src" / "nanorsi" / "templates" / "default" / "harness" / "agent.py")
            self.assertIn("def run(ctx)", prepare.seed_loop().read_text(encoding="utf-8"))


class PrepareCommandTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.dataset = self.root / "cache" / "terminal-bench-2"
        self.destination = self.root / 'new "workspace"'
        self.key = self.root / "test-key"
        self.key.write_text("offline-only", encoding="utf-8")
        self.args = ["prepare", str(self.destination), "--model", "offline", "--base-url", "https://example.com/v1",
                     "--api-key-file", str(self.key)]
        self.download = self.enterContext(mock.patch.object(prepare, "dataset_dir", return_value=self.dataset))

    def make_task(self, name):
        task = self.dataset / name
        task.mkdir(parents=True)
        (task / "task.toml").write_text("[agent]\ntimeout_sec = 60\n[verifier]\ntimeout_sec = 30\n", encoding="utf-8")
        (task / "instruction.md").write_text("Check the files.", encoding="utf-8")

    def invoke(self, *args):
        with mock.patch.object(sys, "argv", ["prepare.py", *args]), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(prepare.main(), 0)
        return output.getvalue()

    def test_prepare_writes_a_runnable_workspace_for_a_single_candidate(self):
        from nanorsi.config import load
        from nanorsi.tasks import load_tasks

        for names in prepare.profile_splits("mini", COMMITTED).values():
            for name in names:
                self.make_task(name)
        output = self.invoke(*self.args, "--candidates", "1")
        config = load(self.destination)
        self.assertEqual((config.evolve.candidates, config.evolve.explore_slots), (1, 0))
        self.assertEqual(config.evolve.delta, 0.017)
        self.assertEqual(config.evolve.repair_rounds, 5)
        self.assertEqual(config.experiment_id, self.destination.name)
        self.assertGreaterEqual(config.budget.max_rollouts, 44)
        self.assertEqual(len(load_tasks(self.destination, config.manifest)), 8)
        self.assertTrue((self.destination / "harness" / "agent.py").is_file())
        self.assertIn("nanorsi run --workspace", output)

    def test_calibration_is_explicit_and_respects_user_budgets(self):
        from nanorsi.config import load

        for names in prepare.profile_splits("mini", COMMITTED).values():
            for name in names:
                self.make_task(name)
        self.invoke(*self.args, "--delta", "calibrate", "--calibration-runs", "2", "--max-calls", "40")
        cfg = load(self.destination)
        self.assertEqual((cfg.evolve.delta, cfg.evolve.calibration_runs, cfg.budget.max_calls), (None, 2, 40))

    def test_prepare_refuses_invalid_options_before_downloading_or_creating_anything(self):
        for option, value in [("--calibration-runs", "2"), ("--trials", "0"), ("--rounds", "-3"), ("--candidates", "9"), ("--delta", "nan"),
                              ("--api-key-file", str(self.root / "missing")), ("--split-file", str(self.key)),
                              ("--harness", str(self.root))]:
            with self.subTest(option=option), redirect_stderr(io.StringIO()) as error:
                with self.assertRaises(SystemExit):
                    self.invoke(*self.args, option, value)
                self.assertIn(option, error.getvalue())
        self.download.assert_not_called()
        self.assertFalse(self.destination.exists())

    def test_custom_splits_must_be_lists_of_distinct_task_names(self):
        split_file = self.root / "custom.json"
        for test in ["xyz", ["../outside"], ["duplicate"], []]:
            splits = {"train": ["a"], "val": ["duplicate"], "test": test}
            split_file.write_text(json.dumps({"splits": splits}), encoding="utf-8")
            with self.subTest(test=test), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.invoke(*self.args, "--profile", "nano", "--split-file", str(split_file))
        self.download.assert_not_called()

    def test_prepare_leaves_existing_data_intact_and_missing_task_files_do_not_create_a_workspace(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.invoke(*self.args)
        self.assertFalse(self.destination.exists())
        self.destination.mkdir()
        marker = self.destination / "nanorsi.toml"
        marker.write_text("keep", encoding="utf-8")
        self.download.reset_mock()
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.invoke(*self.args)
        self.download.assert_not_called()
        self.assertEqual(marker.read_text(encoding="utf-8"), "keep")

    def test_draw_splits_does_not_require_a_profile_or_overwrite_a_prior_draw(self):
        for name in ("a", "b", "c", "d"):
            self.make_task(name)
        health, out = self.root / "health.json", self.root / "splits.json"
        health.write_text(json.dumps({name: {"reward": 1} for name in ("a", "b", "c", "d")}), encoding="utf-8")
        args = ["draw-splits", "--health", str(health), "--out", str(out)]
        self.invoke(*args)
        splits = json.loads(out.read_text(encoding="utf-8"))["splits"]
        self.assertTrue(all(splits[split] for split in ("train", "val", "test")))
        self.assertEqual(sorted(name for names in splits.values() for name in names), ["a", "b", "c", "d"])
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.invoke(*args)

    def test_insufficient_health_data_does_not_produce_an_unusable_split(self):
        self.make_task("only")
        health, out = self.root / "health.json", self.root / "split.json"
        health.write_text('{"only": {"reward": 1}}', encoding="utf-8")
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.invoke("draw-splits", "--health", str(health), "--out", str(out))
        self.assertFalse(out.exists())


class UvSeedTests(unittest.TestCase):
    def test_the_versions_the_test_scripts_pin(self):
        with tempfile.TemporaryDirectory() as tmp:
            dataset = Path(tmp)
            for task, script in (("a", "curl -LsSf https://astral.sh/uv/0.9.5/install.sh | sh\nuvx pytest\n"),
                                 ("b", "curl -LsSf https://astral.sh/uv/0.8.4/install.sh | sh\n"),
                                 ("c", "pip install pytest\n"), ("d", "curl -LsSf https://astral.sh/uv/install.sh | sh\n")):
                (dataset / task / "tests").mkdir(parents=True)
                (dataset / task / "tests" / "test.sh").write_text(script, encoding="utf-8")
            self.assertEqual(seed_uv.versions(dataset), ["0.8.4", "0.9.5"])  # the unversioned "latest" is not pinned

    def _archive(self) -> bytes:
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
            for name in ("uv", "uvx"):
                data = f"binary {name}".encode()
                info = tarfile.TarInfo(f"uv-x86_64-unknown-linux-gnu/{name}")
                info.size, info.mode = len(data), 0o755
                tar.addfile(info, io.BytesIO(data))
        return buffer.getvalue()

    def test_the_seed_is_downloaded_once_and_checked_against_its_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache, archive = Path(tmp), self._archive()
            downloads = []

            def fetch(url, attempts=4):
                downloads.append(url.rsplit("/", 1)[-1])
                return archive if not url.endswith(".sha256") else f"{hashlib.sha256(archive).hexdigest()}  file".encode()

            with mock.patch.object(seed_uv, "_fetch", side_effect=fetch):
                folder = seed_uv.seed("0.9.5", cache)
                seed_uv.seed("0.9.5", cache)
            self.assertEqual((folder / "uv").read_text(), "binary uv")
            self.assertEqual((folder / "uvx").read_bytes(), b"binary uvx")
            self.assertEqual((folder / "env").read_text(), seed_uv.ENV_SCRIPT)
            self.assertEqual(downloads, ["uv-x86_64-unknown-linux-gnu.tar.gz", "uv-x86_64-unknown-linux-gnu.tar.gz.sha256"])  # once
            with mock.patch.object(seed_uv, "_fetch", return_value=b"tampered"), self.assertRaises(SystemExit):
                seed_uv.seed("0.8.4", cache)


if __name__ == "__main__":
    unittest.main()
