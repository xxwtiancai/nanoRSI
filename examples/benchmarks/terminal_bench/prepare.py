"""Build a nanoRSI workspace on Terminal-Bench 2.0 (89 tasks, Harbor format).

    python examples/benchmarks/terminal_bench/prepare.py draw-splits --health health.json
    python examples/benchmarks/terminal_bench/prepare.py prepare ./tb-nano --model MODEL \\
        --base-url https://HOST/v1 --api-key-file ~/.nanorsi/keys/provider.key

`draw-splits` runs once per machine class. From the tasks whose reference solution
passes there (health.json, from health.py) it draws train / val / test with a seeded,
category-stratified order; the healthy tasks left over become the holdout split and the
tasks the health check rejected are listed, never drawn. `prepare` downloads the task
set once per machine, writes the task manifest with that fixed split, copies the seed
harness and writes the Harbor config. The loop only ever reads train and val.

Profiles: `nano` scores up to 12 held-out tasks (a complete run in about two hours on one
laptop; the committed split has 10, because many categories hold fewer than three healthy
tasks); `holdout` shares the train and val split and scores the healthy tasks the loop
never touched — evaluate an evolved harness there with `nanorsi eval --harness NAME=DIR`."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tomllib
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATASET = "terminal-bench/terminal-bench-2"
SIZES = {"train": 8, "val": 6, "test": 12}
GOAL = ("Make the terminal agent pass more Terminal-Bench tasks: finish tasks completely, "
        "follow every stated requirement and verify the result before finishing")


def dataset_dir(cache: Path) -> Path:
    root = cache / "terminal-bench-2"
    if len(list(root.glob("*/task.toml"))) >= 89:
        return root
    cache.mkdir(parents=True, exist_ok=True)
    for _attempt in range(8):  # the download resumes; the network may reset connections
        subprocess.run(["harbor", "datasets", "download", DATASET, "-o", str(cache)],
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
    taken = set(sum(splits.values(), []))
    healthy = {name for name, row in health.items() if row.get("reward") == 1.0 and (dataset / name / "task.toml").is_file()}
    splits["holdout"] = sorted(healthy - taken)  # only tasks that can grade themselves; the rest are listed
    record = {"dataset": DATASET, "seed": seed,
              "rule": "healthy tasks only; category-stratified sha256 order; train, val, test cycling",
              "health": {name: health[name] for split in SIZES for name in splits[split]}, "splits": splits,
              "rejected_by_health": {name: row for name, row in sorted(health.items()) if name not in healthy}}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    return record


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


def write_config(destination: Path, args) -> None:
    command = json.dumps([sys.executable, str(HERE / "runner.py")])
    (destination / "nanorsi.toml").write_text(f'''[experiment]
id = "{destination.name}"
goal = "{GOAL}"
mode = "{args.mode}"
generations = {args.generations}
children = 2
seed = 0

[model]
model = "{args.model}"
base_url = "{args.base_url}"
api_key_file = "{Path(args.api_key_file).expanduser()}"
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
max_improver_calls = {args.max_improver_calls}
max_seconds = 0
''', encoding="utf-8")
    example = (HERE / "harbor_config.example.yaml").read_text(encoding="utf-8")
    if args.proxy:
        harbor = example.replace("http://host.docker.internal:7897", args.proxy)
    else:
        harbor = "# No proxy: this machine's containers reach the internet directly.\nenvironment:\n  env: {}\n"
    (destination / "harbor_config.yaml").write_text(harbor, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    draw_parser = sub.add_parser("draw-splits")
    draw_parser.add_argument("--health", required=True)
    draw_parser.add_argument("--cache", default="~/.cache/nanorsi")
    draw_parser.add_argument("--seed", type=int, default=0)
    draw_parser.add_argument("--out", default=str(HERE / "splits" / "nano.json"))
    build = sub.add_parser("prepare")
    build.add_argument("destination", type=Path)
    build.add_argument("--profile", choices=["nano", "holdout"], default="nano")
    build.add_argument("--split-file", default=str(HERE / "splits" / "nano.json"))
    build.add_argument("--cache", default="~/.cache/nanorsi")
    build.add_argument("--model", required=True)
    build.add_argument("--base-url", required=True)
    build.add_argument("--api-key-file", required=True)
    build.add_argument("--mode", choices=["recursive", "iterative"], default="recursive")
    build.add_argument("--generations", type=int, default=3)
    build.add_argument("--workers", type=int, default=3)
    build.add_argument("--runner-timeout-s", type=int, default=3000)  # agent 900 + verifier 900 + setup, with margin
    build.add_argument("--max-rollouts", type=int, default=120)
    build.add_argument("--max-improver-calls", type=int, default=20)
    build.add_argument("--proxy", default="", help="proxy for task containers on this machine, e.g. http://host.docker.internal:7897")
    args = parser.parse_args()
    cache = Path(args.cache).expanduser()
    if args.command == "draw-splits":
        health = json.loads(Path(args.health).read_text(encoding="utf-8"))
        record = draw(health, dataset_dir(cache), args.seed, Path(args.out))
        print(json.dumps({split: names for split, names in record["splits"].items()}, indent=1))
        return 0
    if args.destination.exists():
        raise SystemExit(f"destination already exists: {args.destination}")
    record = json.loads(Path(args.split_file).read_text(encoding="utf-8"))
    splits = record["splits"]
    chosen = {"train": splits["train"], "val": splits["val"], "test": splits["holdout" if args.profile == "holdout" else "test"]}
    dataset = dataset_dir(cache)
    (args.destination / "tasks").mkdir(parents=True)
    (args.destination / "tasks" / "manifest.json").write_text(json.dumps(manifest(dataset, chosen), indent=1) + "\n", encoding="utf-8")
    shutil.copytree(HERE / "harness", args.destination / "harness")
    write_config(args.destination, args)
    print(f"workspace written to {args.destination} ({args.profile}: train {len(chosen['train'])}, val {len(chosen['val'])}, "
          f"test {len(chosen['test'])}); next: nanorsi doctor --workspace {args.destination} --check-model")
    return 0


if __name__ == "__main__":
    sys.exit(main())
