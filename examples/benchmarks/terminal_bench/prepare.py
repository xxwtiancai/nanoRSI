"""Prepare Terminal-Bench 2.0 using the committed split or a custom draw from health.py."""
from __future__ import annotations

import argparse
import hashlib
import importlib.resources
import json
import os
import shlex
import shutil
import subprocess
import sys
import tomllib
from collections import defaultdict
from pathlib import Path

import seed_uv

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[2] / "src"  # the nanorsi package of this checkout, as the runner hands it to Harbor
DATASET = "terminal-bench/terminal-bench-2"
SIZES = {"train": 8, "val": 6, "test": 12}
QUICK = {  # chosen from the study's train and validation outcomes and rollout times only; test tasks are the first four, unlooked-at
    "train": ["sparql-university", "regex-log"],
    "val": ["password-recovery", "git-multibranch"],
}
QUICK_TEST = 4
SETTINGS = {"mini": (2, 48, 62), "nano": (6, 400, 300)}  # rounds, max rollouts, max search calls
GOAL = ("Make the terminal agent pass more Terminal-Bench tasks: finish tasks completely, "
        "follow every stated requirement and verify the result before finishing")


def dataset_dir(cache: Path) -> Path:
    root = cache / "terminal-bench-2"
    if len(list(root.glob("*/task.toml"))) >= 89:
        return root
    harbor = os.environ.get("NANORSI_HARBOR", "harbor")
    if not shutil.which(harbor):
        raise SystemExit("Harbor is missing from PATH. Install Harbor and check `harbor --version`.")
    cache.mkdir(parents=True, exist_ok=True)
    for _attempt in range(8):  # the download resumes; the network may reset connections
        subprocess.run([harbor, "datasets", "download", DATASET, "-o", str(cache)], check=False,
                       env={**os.environ, "HARBOR_TELEMETRY": "off"}, capture_output=True, text=True)
        if len(list(root.glob("*/task.toml"))) >= 89:
            return root
    raise SystemExit(f"could not download {DATASET} into {cache}; run `harbor datasets download {DATASET} -o {cache}` by hand")


def draw(health: dict, dataset: Path, seed: int, out: Path) -> dict:
    """Category-stratified, seeded draw over healthy tasks; assignments cycle train, val, test."""
    rank = lambda key: hashlib.sha256(f"{seed}:{key}".encode()).hexdigest()
    by_category = defaultdict(list)
    for task in sorted(dataset.iterdir()):
        if health.get(task.name, {}).get("reward") == 1.0:
            config = tomllib.loads((task / "task.toml").read_text(encoding="utf-8"))
            by_category[config.get("metadata", {}).get("category", "uncategorised")].append(task.name)
    categories = sorted(by_category, key=rank)
    pools: dict[str, list[str]] = {split: [] for split in SIZES}
    for round_index in range(99):
        for category in categories:
            ranked = sorted(by_category[category], key=lambda name: rank(f"{category}:{name}"))
            if round_index < len(ranked):
                pools[list(SIZES)[round_index % len(SIZES)]].append(ranked[round_index])
    splits = {split: pools[split][:size] for split, size in SIZES.items()}
    if not all(splits.values()):
        raise ValueError("--health has too few passing tasks per category to populate train, val and test")
    taken = {name for group in splits.values() for name in group}
    healthy = {name for name, row in health.items() if row.get("reward") == 1.0 and (dataset / name / "task.toml").is_file()}
    splits["holdout"] = sorted(healthy - taken)  # only tasks that can grade themselves; the rest are listed
    record = {"dataset": DATASET, "seed": seed,
              "rule": "healthy tasks only; category-stratified sha256 order; train, val, test cycling",
              "health": {name: health[name] for split in SIZES for name in splits[split]}, "splits": splits,
              "rejected_by_health": {name: row for name, row in sorted(health.items()) if name not in healthy}}
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(record, indent=1) + "\n")
    return record


def profile_splits(profile: str, splits: dict[str, list[str]]) -> dict[str, list[str]]:
    """The tasks a profile runs: train, val, test and, for `nano`, the holdout. `mini` is defined on the committed split."""
    if profile == "mini":
        chosen = {**QUICK, "test": splits["test"][:QUICK_TEST]}
        unknown = [name for split in ("train", "val") for name in chosen[split] if name not in splits[split]]
        if unknown:
            raise SystemExit(f"profile mini needs the committed split; {', '.join(unknown)} is not in it")
        return chosen
    return {"train": splits["train"], "val": splits["val"], "test": splits["test"], "holdout": splits.get("holdout", [])}


def manifest(dataset: Path, splits: dict[str, list[str]]) -> dict:
    tasks = []
    for split, names in splits.items():
        for name in names:
            task = dataset / name
            config = tomllib.loads((task / "task.toml").read_text(encoding="utf-8"))
            metadata = config.get("metadata", {})
            tasks.append({"task_id": f"terminal-bench/{name}", "split": split,
                          "instruction": (task / "instruction.md").read_text(encoding="utf-8"), "setup": "",
                          "extra": {"task_dir": str(task), "agent_timeout_s": config["agent"]["timeout_sec"],
                                    "verifier_timeout_s": config["verifier"]["timeout_sec"],
                                    "category": metadata.get("category", ""), "difficulty": metadata.get("difficulty", "")}})
    return {"schema_version": 2, "benchmark": {"name": "Terminal-Bench", "version": "2.0", "dataset": DATASET}, "tasks": tasks}


def seed_loop() -> Path:
    """The seed harness's loop: the template's `agent.py`, the first thing the search may rewrite. It comes from
    this checkout when there is one — the same package the runner imports — and else from the installed package:
    an editable install may point at another checkout, as the first v0.7 smoke found."""
    checkout = SOURCE / "nanorsi" / "templates" / "default" / "harness" / "agent.py"
    return checkout if checkout.is_file() else Path(str(importlib.resources.files("nanorsi").joinpath(
        "templates", "default", "harness", "agent.py")))


def write_config(destination: Path, args) -> None:
    command = json.dumps([sys.executable, str(HERE / "runner.py")], ensure_ascii=False)
    (destination / "nanorsi.toml").write_text(f'''[experiment]
id = {json.dumps(destination.name, ensure_ascii=False)}
goal = "{GOAL}"

[evolve]
rounds = {args.rounds}
trials = {args.trials}
candidates = {args.candidates}
explore_slots = {int(args.candidates > 1)}
fail_traces = {args.fail_traces}
success_traces = 4
delta = {json.dumps(args.delta)}
calibration_runs = {args.calibration_runs}
repair_rounds = 5

[model]
model = {json.dumps(args.model, ensure_ascii=False)}
base_url = {json.dumps(args.base_url, ensure_ascii=False)}
api_key_file = {json.dumps(str(Path(args.api_key_file).expanduser().resolve()), ensure_ascii=False)}
max_tokens = 8192
timeout_s = 900
thinking = "disabled"
temperature = 0.0

[runner]
kind = "command"
command = {command}
timeout_s = {args.runner_timeout_s}
workers = {args.workers}

[harness]
root = "harness"

[tasks]
manifest = "tasks/manifest.json"

[eval]
command = []

[budget]
max_rollouts = {args.max_rollouts}
max_calls = {args.max_calls}
max_seconds = 0

[search]
briefs = "search/briefs.md"
constitution = "search/constitution.md"
''', encoding="utf-8")
    example = (HERE / "harbor_config.example.yaml").read_text(encoding="utf-8")
    if args.proxy:
        harbor = example.replace("http://host.docker.internal:7897", args.proxy)
    else:
        harbor = "# No proxy: this machine's containers reach the internet directly.\nenvironment:\n  env: {}\n"
    (destination / "harbor_config.yaml").write_text(harbor, encoding="utf-8")


def positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def noise_band(value: str) -> str | float:
    if value == "calibrate":
        return value
    number = float(value)
    if not 0 <= number <= 1:
        raise argparse.ArgumentTypeError('expected "calibrate" or a fraction between 0 and 1')
    return number


def read_json(path: Path, option: str) -> dict:
    try:
        data = json.loads(path.expanduser().read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"{option}: {error}") from error
    if not isinstance(data, dict):
        raise TypeError(f"{option}: expected a JSON object")
    return data


def parser_for_cli() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    draw_parser = sub.add_parser("draw-splits", help="save a custom split from health-check results")
    draw_parser.add_argument("--health", type=Path, required=True)
    draw_parser.add_argument("--cache", default="~/.cache/nanorsi")
    draw_parser.add_argument("--seed", type=int, default=0)
    draw_parser.add_argument("--out", type=Path, default=Path("split.json"), help="new file (default: split.json)")
    build = sub.add_parser("prepare", help="create a new workspace without running the model")
    build.add_argument("destination", type=Path, help="a new workspace directory")
    build.add_argument("--profile", choices=["mini", "nano"], default="mini", help="quick run (mini, default) or study (nano)")
    build.add_argument("--split-file", type=Path, default=HERE / "splits" / "nano.json")
    build.add_argument("--cache", default="~/.cache/nanorsi")
    build.add_argument("--model", required=True)
    build.add_argument("--base-url", required=True)
    build.add_argument("--api-key-file", type=Path, required=True, help="file outside the workspace containing only the key")
    build.add_argument("--rounds", type=positive, help="rounds of the search; default: 2 for mini, 6 otherwise")
    build.add_argument("--trials", type=positive, default=2, help="trials per task and measurement")
    build.add_argument("--candidates", type=int, choices=range(1, 9), default=2, help="candidates drafted per round")
    build.add_argument("--fail-traces", type=positive, default=12, help="failed tasks whose traces the analyst reads")
    build.add_argument("--delta", type=noise_band, default=0.017,
                       help='RRSI coding preset (0.017), a fraction, or "calibrate" for the local seed')
    build.add_argument("--calibration-runs", type=positive, default=1, help="baseline evaluations with --delta calibrate")
    build.add_argument("--harness", type=Path, default=HERE / "harness", help="the seed harness directory")
    build.add_argument("--workers", type=positive, default=3)
    build.add_argument("--runner-timeout-s", type=positive, default=3000)  # agent 900 + verifier 900 + setup, with margin
    build.add_argument("--max-rollouts", type=positive, help="default: 48 for mini, 400 otherwise")
    build.add_argument("--max-calls", type=int, help="search-role calls; default: 62 for mini, 300 otherwise")
    build.add_argument("--proxy", default="", help="proxy for task containers on this machine, e.g. http://host.docker.internal:7897")
    return parser


def build_workspace(args, cache: Path) -> None:
    if args.destination.exists():
        raise ValueError(f"destination already exists: {args.destination}. Choose a new directory.")
    if not args.api_key_file.expanduser().is_file():
        raise ValueError("--api-key-file must point to an existing file outside the workspace")
    if not args.harness.is_dir():
        raise ValueError("--harness must point to the seed harness directory")
    if any(path.resolve().is_relative_to(args.harness.resolve()) for path in (args.destination, args.api_key_file.expanduser())):
        raise ValueError("Keep the workspace and key file outside --harness. Its entire directory gets copied.")
    if args.calibration_runs > 1 and args.delta != "calibrate":
        raise ValueError("Use --delta calibrate with --calibration-runs greater than one")
    rounds, rollouts, calls = SETTINGS[args.profile]
    args.rounds = args.rounds or rounds
    args.max_rollouts = args.max_rollouts or rollouts
    args.max_calls = calls if args.max_calls is None else args.max_calls
    if args.max_calls < 0:
        raise ValueError("--max-calls cannot be negative")
    splits = read_json(args.split_file, "--split-file").get("splits")
    if (not isinstance(splits, dict) or any(not splits.get(key) for key in SIZES)
            or any(not isinstance(group, list) for group in splits.values())):
        raise ValueError("--split-file needs nonempty train, val and test lists under 'splits'")
    chosen = profile_splits(args.profile, splits)
    names = [name for group in splits.values() for name in group]
    if any(not isinstance(name, str) or not name or Path(name).name != name or name == ".." for name in names):
        raise ValueError("--split-file must contain task names, not paths")
    if len(names) != len(set(names)):
        raise ValueError("--split-file has duplicate task names")
    dataset = dataset_dir(cache)
    tasks = manifest(dataset, chosen)
    for version in seed_uv.versions(dataset):
        print(f"uv {version} cached at {seed_uv.seed(version, cache)}")
    args.destination.mkdir(parents=True)
    (args.destination / "tasks").mkdir()
    (args.destination / "tasks" / "manifest.json").write_text(json.dumps(tasks, indent=1) + "\n", encoding="utf-8")
    shutil.copytree(args.harness, args.destination / "harness")
    if not (args.destination / "harness" / "agent.py").exists():
        shutil.copyfile(seed_loop(), args.destination / "harness" / "agent.py")
    shutil.copytree(HERE / "search", args.destination / "search")
    write_config(args.destination, args)
    counts = ", ".join(f"{split} {len(items)}" for split, items in chosen.items())
    workspace = shlex.quote(str(args.destination))
    print(f"Workspace ready: {args.destination} ({args.profile}, {counts})")
    print(f"Check locally: nanorsi doctor --workspace {workspace}")
    print("Use an isolated host. Candidate Python runs on the host, even with Docker.")
    print(f"Start the model run: nanorsi run --workspace {workspace}")


def main() -> int:
    parser = parser_for_cli()
    args = parser.parse_args()
    cache = Path(args.cache).expanduser().resolve()
    try:
        if args.command == "draw-splits":
            if args.out.exists():
                raise ValueError(f"--out already exists: {args.out}. Choose a new file.")
            health = read_json(args.health, "--health")
            if any(not isinstance(row, dict) for row in health.values()):
                raise ValueError("--health needs an object per task")
            record = draw(health, dataset_dir(cache), args.seed, args.out)
            print(json.dumps(record["splits"], indent=1))
            print(f"Saved {args.out}. Use --profile nano --split-file {shlex.quote(str(args.out))}")
        else:
            build_workspace(args, cache)
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    sys.exit(main())
