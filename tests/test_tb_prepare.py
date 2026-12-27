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
import unittest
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

    def test_the_study_and_holdout_profiles_are_the_committed_split(self):
        whole = prepare.profile_splits("nano", COMMITTED)
        self.assertEqual(whole, {split: COMMITTED[split] for split in ("train", "val", "test")})
        self.assertEqual(prepare.profile_splits("holdout", COMMITTED)["test"], COMMITTED["holdout"])

    def test_the_quick_profile_refuses_a_split_it_was_not_defined_on(self):
        with self.assertRaises(SystemExit):
            prepare.profile_splits("mini", {**COMMITTED, "val": ["some-other-task"]})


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
