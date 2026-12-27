"""Health check for Terminal-Bench tasks on this machine.

    python examples/benchmarks/terminal_bench/health.py --cache ~/.cache/nanorsi --out health.json \
        [--tasks name,name,...] [--concurrent 3] [--config harbor_config.yaml]

Runs every task's own reference solution once (one Harbor trial per task) and records
the verifier's reward. A task whose reference solution does not pass here cannot grade
any agent fairly, so only tasks with reward 1 are eligible for the fixed split. The
check reads no agent output and is independent of any harness."""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

from runner import uv_seed

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[2] / "src"  # the nanorsi package, for the Harbor process
EXCLUDED = {"pytorch-model-recovery"}  # 6.1 GB image; not worth a laptop's disk


def candidates(dataset: Path, max_agent_timeout_s: float = 900) -> list[str]:
    names = []
    for task in sorted(dataset.iterdir()):
        config = task / "task.toml"
        if not config.is_file() or task.name in EXCLUDED:
            continue
        agent_timeout = tomllib.loads(config.read_text(encoding="utf-8")).get("agent", {}).get("timeout_sec") or 0
        if agent_timeout <= max_agent_timeout_s:
            names.append(task.name)
    return names


def check(dataset: Path, name: str, out: Path, harbor: str, config: Path | None) -> dict:
    run_dir = out / name
    run_dir.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "PYTHONPATH": f"{HERE}{os.pathsep}{SOURCE}", "NANORSI_WORKSPACE": str(HERE), "NANORSI_TASK_DIR": str(dataset / name),
           "NANORSI_UV_SEED": os.environ.get("NANORSI_UV_SEED") or uv_seed(), "HARBOR_TELEMETRY": "off"}
    command = [harbor, "run", "-p", str(dataset / name), "-a", "harbor_agent:PreparedOracle", "-n", "1",
               "-o", str(run_dir / "harbor"), "--job-name", "health"]
    if config:
        command += ["-c", str(config)]
    proc = subprocess.run(command, check=False, cwd=str(HERE), env=env, capture_output=True, text=True, timeout=4200)
    (run_dir / "health.log").write_text(proc.stdout[-20000:] + "\n--stderr--\n" + proc.stderr[-20000:], encoding="utf-8")
    results = [path for path in (run_dir / "harbor").glob("*/*/result.json")]
    if not results:
        return {"reward": None, "error": "no trial"}
    result = json.loads(results[0].read_text(encoding="utf-8"))
    reward = ((result.get("verifier_result") or {}).get("rewards") or {}).get("reward")
    own = results[0].parent / "agent" / "nano-result.json"
    return {"reward": reward, "solution_exit_code": json.loads(own.read_text()).get("solution_exit_code") if own.is_file() else None,
            "error": ((result.get("exception_info") or {}).get("exception_message") or "")[:200] or None}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cache", default="~/.cache/nanorsi", help="where prepare.py keeps the downloaded task set")
    parser.add_argument("--out", required=True, help="health.json to write")
    parser.add_argument("--tasks", default="", help="comma list of task names (default: every task with an agent timeout of at most 900 s)")
    parser.add_argument("--concurrent", type=int, default=3)
    parser.add_argument("--config", default=None, help="Harbor job config (proxy settings for this machine)")
    parser.add_argument("--harbor", default="harbor")
    args = parser.parse_args()
    dataset = Path(args.cache).expanduser() / "terminal-bench-2"
    names = args.tasks.split(",") if args.tasks else candidates(dataset)
    out = Path(args.out).with_suffix("")
    config = Path(args.config) if args.config else None
    sys.path.insert(0, str(HERE))
    from prepull import pull_many
    pull_many(dataset, names)
    health = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrent) as pool:
        for name, row in zip(names, pool.map(lambda n: check(dataset, n, out, args.harbor, config), names)):
            health[name] = row
            print(f"  {name:<36} reward={row.get('reward')} solution_exit={row.get('solution_exit_code')} {row.get('error') or ''}", flush=True)
    Path(args.out).write_text(json.dumps(health, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    healthy = [name for name, row in health.items() if row.get("reward") == 1.0]
    print(f"healthy: {len(healthy)}/{len(health)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
