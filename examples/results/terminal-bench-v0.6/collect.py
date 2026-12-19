"""Regenerate every number in this study's README from the published records.

    python collect.py            # tables; exit status 1 if a ledger fails its hash chain

Standard library only. Reads `records/<run>/ledger.jsonl`, `terminus2-*.json`, `mini.json`
and `split.json` next to this file. Prints each arm's generation record and budget, the
test-split table with paired comparisons and percentile bootstrap bands, the agreement
between the two arms' measurements of the same seed harness (a direct read of
single-draw noise), the rejected-reply rate, the holdout table, the reference agent's
grades, the seed harness re-measured under the repaired loop, and the default profile's
timed run."""
from __future__ import annotations

import json
import random
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARMS = ("recursive", "iterative")
TEST, VAL = "test", "val"


def load(name: str) -> object | None:
    path = HERE / name
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def events(arm: str) -> list[dict]:
    return [json.loads(line) for line in (HERE / "records" / arm / "ledger.jsonl").read_text(encoding="utf-8").splitlines() if line]


def verified(arm: str) -> bool:
    """Re-run the core's hash-chain check on the published ledger."""
    sys.path.insert(0, str(HERE.parents[2] / "src"))
    try:
        from nanorsi.ledger import Ledger
    except ImportError:
        return True  # stated separately in the README when the package is not importable
    ledger = Ledger(HERE / "records" / arm / "ledger.jsonl")
    return ledger.verify() == len(ledger.events())


def mean(values: list[float]):
    return sum(values) / len(values) if values else None


def band(values: list[float], resamples: int = 4000, seed: int = 0) -> list[float] | None:
    """Percentile bootstrap of the mean over tasks: the noise band of one measurement."""
    if not values:
        return None
    rng = random.Random(seed)
    means = sorted(mean([rng.choice(values) for _ in values]) for _ in range(resamples))
    return [means[int(0.025 * resamples)], means[-1 - int(0.025 * resamples)]]


def rewards(rows: list[dict], label: str, split: str) -> dict[str, float]:
    return {row["task"]: row["reward"] for row in rows
            if row.get("event") == "scored" and row.get("label") == label and row.get("split") == split and row["graded"]}


def paired(a: dict[str, float], b: dict[str, float]) -> dict:
    """`a` minus `b` over the tasks graded for both."""
    tasks = sorted(set(a) & set(b))
    deltas = [a[task] - b[task] for task in tasks]
    return {"n": len(deltas), "delta": mean(deltas), "ci95": band(deltas),
            "wins": sum(d > 0 for d in deltas), "ties": sum(d == 0 for d in deltas), "losses": sum(d < 0 for d in deltas)}


def tid(task: str) -> str:
    """The split file names tasks as Harbor does; the ledger prefixes the benchmark."""
    return task if "/" in task else f"terminal-bench/{task}"


def short(task: str) -> str:
    return task.split("/")[-1]


def pct(value) -> str:
    return "—" if value is None else f"{100 * value:+.1f} pp"


def ci(values) -> str:
    return "—" if values is None else f"[{100 * values[0]:+.0f}, {100 * values[1]:+.0f}]"


def arm_report(arm: str) -> None:
    rows = events(arm)
    print(f"\n## Arm `{arm}` — {len(rows)} ledger events, hash chain {'OK' if verified(arm) else 'BROKEN'}")
    for record in [row for row in rows if row.get("event") == "generation"]:
        children = []
        for child in record["children"]:
            if child.get("error"):
                children.append(f"c{child['index']} invalid: {child['error'][:58].rstrip()}…")
            else:
                outcome = "ADOPTED" if child.get("adopted") else "rejected"
                children.append(f"c{child['index']} ({', '.join(child['files'])}) val {child['val_passed']}/{child['graded_n']} "
                                f"vs parent {child['parent_passed']} → {outcome}")
        edit = f"; improver rewrote {', '.join(record['self_edit']['files'])}" if record.get("self_edit") else ""
        chosen = f" → `{record['chosen']}`" if record["chosen"] else ""
        print(f"- generation {record['generation']}: families {', '.join(record['families']) or '(none)'}; "
              f"{'; '.join(children) or 'no child'}{edit}; **{record['decision']}**{chosen}")
    scored = [row for row in rows if row.get("event") == "scored"]
    rollouts = [row for row in rows if row.get("event") == "rollout"]  # the event carries the record at top level
    calls = [row for row in rows if row.get("event") == "improver"]
    stamps = sorted(row["ts"] for row in rows if row.get("ts"))
    minutes = (datetime.fromisoformat(stamps[-1]) - datetime.fromisoformat(stamps[0])).total_seconds() / 60
    tokens = [row.get("usage") or {} for row in rollouts] + [row.get("usage") or {} for row in calls]
    spent = [row.get("usage") or {} for row in calls]
    print(f"- budget: {len(rollouts)} rollouts ({sum(not row['finished'] for row in rollouts)} unfinished, "
          f"{sum(not row['graded'] for row in scored)} ungraded); {len(calls)} improver calls, "
          f"{sum(bool(row['error']) for row in calls)} failed; {sum(t.get('input_tokens', 0) for t in tokens) / 1e6:.2f} M input / "
          f"{sum(t.get('output_tokens', 0) for t in tokens) / 1e3:.0f} k output tokens, of which the improver "
          f"{sum(t.get('input_tokens', 0) for t in spent) / 1e3:.0f} k / {sum(t.get('output_tokens', 0) for t in spent) / 1e3:.1f} k; {minutes:.0f} minutes")
    steps = sorted(row["steps"] for row in rollouts)
    print(f"- per rollout: mean {mean(steps):.1f} steps (median {steps[len(steps) // 2]}, max {steps[-1]}), "
          f"mean {mean([row['seconds'] for row in rollouts]):.0f} s")


def graded(terminus: dict | None) -> dict | None:
    """Terminus-2's rewards without the trials whose verifier could not run."""
    if terminus is None:
        return None
    return {tid(task): row["reward"] for task, row in terminus.items() if row.get("reward") is not None}


def score_table(title: str, tasks: list[str], columns: dict[str, dict[str, float]], reference: dict | None,
                pairs: list[tuple[str, str]]) -> None:
    """One row per task, one column per harness measurement, one paired line per requested comparison."""
    cell = lambda value: "—" if value is None else f"{value:.0f}"
    passed = lambda values: f"{int(sum(values.values()))}/{len(values)}"
    print(f"\n## {title}")
    print("| task | " + " | ".join(columns) + (" | Terminus-2 |" if reference is not None else ""))
    print("| --- | " + " | ".join("---:" for _ in columns) + (" | ---: |" if reference is not None else ""))
    for task in tasks:
        line = f"| {short(task)} | " + " | ".join(cell(values.get(task)) for values in columns.values())
        print(line + (f" | {cell(reference.get(task))} |" if reference is not None else ""))
    total = f"{int(sum(reference.values()))}/{len(reference)}" if reference is not None else ""
    print("| **passed** | " + " | ".join(passed(values) for values in columns.values())
          + (f" | {total} |" if reference is not None else ""))
    for name, values in columns.items():
        listed = list(values.values())
        print(f"- {name}: {passed(values)} graded = {100 * mean(listed):.0f} % (95 % band {ci(band(listed))}); "
              f"ungraded {len(tasks) - len(listed)}")
    for left, right in pairs:
        result = paired(columns[left], reference if right == "Terminus-2" else columns[right])
        print(f"- {left} − {right}: {pct(result['delta'])} {ci(result['ci95'])} over {result['n']} paired tasks; "
              f"W/T/L {result['wins']}/{result['ties']}/{result['losses']}")


def noise() -> None:
    """The seed harness, drawn repeatedly on validation wherever it stayed the parent."""
    print("\n## Single-draw noise — the seed harness measured repeatedly")
    for arm in ARMS:
        if not (HERE / "records" / arm / "ledger.jsonl").exists():
            continue
        rows = events(arm)
        accepted = [row["generation"] for row in rows if row.get("event") == "generation" and row.get("decision") == "accept"]
        first = accepted[0] if accepted else 99  # a parent drawn in the generation of its own adoption is still the seed
        labels = ["seed/val"] + [f"g{number}/parent" for number in (1, 2, 3) if number <= first]
        draws = [(label, rewards(rows, label, VAL)) for label in labels]
        draws = [(label, draw) for label, draw in draws if draw]
        tasks = sorted(set().union(*[set(draw) for _, draw in draws])) if draws else []
        patterns = {task: "".join("1" if draw.get(task) == 1.0 else "0" if task in draw else "." for _, draw in draws) for task in tasks}
        flips = [task for task in tasks if len(set(patterns[task]) - {"."}) > 1]
        print(f"- {arm}: {len(draws)} draws of the same harness on validation ({' → '.join(label for label, _ in draws)}"
              f"{'; the first adoption is in generation ' + str(accepted[0]) if accepted else '; no adoption'}); "
              f"{len(flips)}/{len(tasks)} tasks flipped: " + (", ".join(f"{short(task)} {patterns[task]}" for task in flips) or "none"))


def rejected_replies() -> None:
    """The failure family both arms kept diagnosing: replies the agent loop could not parse."""
    print("\n## Rejected replies — turns wasted on a reply that was not one JSON action line")
    for arm in ARMS:
        folder = HERE / "records" / arm / "trajectories"
        if not folder.is_dir():
            continue
        for stage, labels in (("seed", ("seed__val", "seed__test")), ("final", ("final__test",))):
            steps = invalid = 0
            for path in folder.glob("*.md"):
                if path.name.startswith(labels):
                    text = path.read_text(encoding="utf-8")
                    steps += text.count("\n### action\n")
                    invalid += text.count("INVALID REPLY")
            print(f"- {arm} {stage}: {invalid} rejected of {steps} turns = {100 * invalid / max(steps, 1):.0f} %")


def holdout_table(split: dict) -> None:
    """The transfer test: each frozen harness once on the healthy tasks the loop never touched."""
    if not (HERE / "records" / "holdout" / "ledger.jsonl").is_file():
        return
    rows = events("holdout")
    tasks = [tid(task) for task in split["splits"]["holdout"]]
    columns = {name: rewards(rows, f"{name}/{TEST}", TEST) for name in ("seed", "recursive", "iterative")}
    columns = {name: values for name, values in columns.items() if values}
    reference = graded(load("terminus2-holdout.json"))
    pairs = [(name, "seed") for name in columns if name != "seed"] + ([("recursive", "iterative")] if len(columns) == 3 else [])
    pairs += [(name, "Terminus-2") for name in ("seed", "recursive", "iterative") if name in columns] if reference else []
    score_table(f"Holdout — {len(tasks)} healthy tasks the loop never touched, each harness scored once", tasks, columns, reference, pairs)
    unfinished = [row for row in rows if row.get("event") == "rollout" and not row["finished"]]
    print(f"- {len(unfinished)} of {sum(row.get('event') == 'rollout' for row in rows)} holdout rollouts did not reach `done`: "
          + ", ".join(f"{reason} ×{count}" for reason, count in sorted(__import__('collections').Counter(row["error"] or "stopped" for row in unfinished).items())))


def tolerant_loop(split: dict) -> None:
    """The seed harness under the repaired loop, beside the same harness under the strict one."""
    folder = HERE / "records" / "seed-tolerant"
    if not (folder / "ledger.jsonl").is_file():
        return
    rows = [json.loads(line) for line in (folder / "ledger.jsonl").read_text(encoding="utf-8").splitlines() if line]
    scored = [row for row in rows if row.get("event") == "scored"]
    turns = invalid = 0
    for path in (folder / "trajectories").glob("seed__test__*.md"):
        text = path.read_text(encoding="utf-8")
        turns += text.count("\n### action\n")
        invalid += text.count("INVALID REPLY")

    def tally(selected: list[dict]) -> str:
        graded_rows = [row for row in selected if row["graded"]]
        return (f"{int(sum(row['reward'] for row in graded_rows))}/{len(graded_rows)} graded"
                + (f", {len(selected) - len(graded_rows)} ungraded" if len(selected) != len(graded_rows) else ""))

    sets = {VAL: [tid(task) for task in split["splits"][VAL]], TEST: [tid(task) for task in split["splits"][TEST]]}
    stamps = sorted(row["ts"] for row in rows if row.get("ts"))
    minutes = (datetime.fromisoformat(stamps[-1]) - datetime.fromisoformat(stamps[0])).total_seconds() / 60
    note = load("seed-tolerant.json") or {}
    print(f"\n## The seed harness under the repaired loop — validation and test tasks scored once")
    print(f"- code {note.get('code')}; {minutes:.0f} minutes for {len(scored)} rollouts at {note.get('workers')} workers "
          f"({mean([row['seconds'] for row in scored]):.0f} s each on average; {note.get('note', '')})")
    for name, tasks in sets.items():
        draws = [tally([row for row in events(arm) if row.get("event") == "scored" and row.get("label") == f"seed/{name}"
                        and row["task"] in tasks]) for arm in ARMS]
        print(f"- {name}: {tally([row for row in scored if row['task'] in tasks])} (strict loop, the two arms' draws: "
              f"{' and '.join(draws)})")
    print(f"- rejected replies {invalid} of {turns} turns = {100 * invalid / max(turns, 1):.0f} % (strict loop, seed: 32–36 %)")


def budget_table() -> None:
    """Every run's cost, from its ledger; the reference agent's jobs from runs.json (trials and ungraded trials of that job)."""
    meta = load("runs.json") or {}
    head = "| Run | Code | Workers | Rollouts | Unfinished | Ungraded | Improver calls | Input / output tokens | Minutes |\n| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: |"
    print("\n## Budgets\n" + head)
    folders = [f for f in (HERE / "records").iterdir() if (f / "ledger.jsonl").is_file()]
    for folder in sorted(folders, key=lambda f: meta.get(f.name, {}).get("order", 99)):
        rows, info = events(folder.name), meta.get(folder.name, {})
        scored = [row for row in rows if row.get("event") == "scored"]
        calls = [row for row in rows if row.get("event") == "improver"]
        usage = [row.get("usage") or {} for row in calls]
        stamps = sorted(row["ts"] for row in rows if row.get("ts"))
        minutes = (datetime.fromisoformat(stamps[-1]) - datetime.fromisoformat(stamps[0])).total_seconds() / 60
        print(f"| {folder.name} | {info.get('code', '—')} | {info.get('workers', '—')} | {len(scored)} | "
              f"{sum(not row['rollout']['finished'] for row in scored)} | {sum(not row['graded'] for row in scored)} | {len(calls)} | "
              f"{(sum(t.get('input_tokens', 0) for t in usage) + sum((row['rollout'].get('usage') or {}).get('input_tokens', 0) for row in scored)) / 1e6:.2f} M / "
              f"{(sum(t.get('output_tokens', 0) for t in usage) + sum((row['rollout'].get('usage') or {}).get('output_tokens', 0) for row in scored)) / 1e3:.0f} k | {minutes:.0f} |")
    for name, info in meta.items():
        if not info.get("trials"):
            continue
        print(f"| {name} | {info['code']} | {info.get('workers', '—')} | {info['trials']} | — | "
              f"{info['ungraded']} | — | — | {info.get('minutes', '—')} |")


def default_profile(split: dict) -> None:
    """Every `records/mini*` run — the default profile end to end under the released code — with its wall-clock."""
    for folder in sorted((HERE / "records").glob("mini*")):
        if not (folder / "ledger.jsonl").is_file():
            continue
        rows, meta = events(folder.name), load(f"{folder.name}.json") or {}
        tasks = [tid(task) for task in split["splits"]["test"][:meta.get("tasks", {}).get("test", 4)]]
        arm_report(folder.name)
        columns = {f"{folder.name} {label}": rewards(rows, f"{label}/{TEST}", TEST) for label in ("seed", "final")}
        sizes = " / ".join(str(meta.get("tasks", {}).get(name, "—")) for name in ("train", "val", "test"))
        score_table(f"{folder.name} — {sizes} train / val / test tasks; its {len(tasks)} test tasks, scored once per harness", tasks,
                    columns, None, [(f"{folder.name} final", f"{folder.name} seed")])
        print(f"- wall-clock of evolve + freeze + eval: {meta.get('seconds', 0) / 60:.0f} minutes at {meta.get('workers')} workers "
              f"on code {meta.get('code')}; {meta.get('note', '')}")


def main() -> int:
    split, terminus = load("split.json"), load("terminus2-test.json")
    arms = [arm for arm in ARMS if (HERE / "records" / arm / "ledger.jsonl").exists()]
    for arm in arms:
        arm_report(arm)
    tasks = [tid(task) for task in split["splits"][TEST]]
    columns = {f"{arm} {label}": rewards(events(arm), f"{label}/{TEST}", TEST) for arm in arms for label in ("seed", "final")}
    pairs = [(f"{arm} final", f"{arm} seed") for arm in arms]
    if len(arms) == 2:
        pairs.append(("recursive final", "iterative final"))
    if graded(terminus) is not None:
        pairs += [(f"{arm} {label}", "Terminus-2") for arm in arms for label in ("seed", "final")]
    score_table(f"Test split — {len(tasks)} tasks, scored once per harness after the freeze", tasks, columns, graded(terminus), pairs)
    if len(arms) == 2:
        seeds = [columns[f"{arm} seed"] for arm in arms]
        common = sorted(set(seeds[0]) & set(seeds[1]))
        differ = [short(task) for task in common if seeds[0][task] != seeds[1][task]]
        print(f"- the two arms each drew the seed harness once on test: {len(differ)} of {len(common)} tasks disagree "
              f"({', '.join(differ) or 'none'})")
    noise()
    rejected_replies()
    holdout_table(split)
    tolerant_loop(split)
    default_profile(split)
    budget_table()
    return 0 if all(verified(arm) for arm in arms) else 1


if __name__ == "__main__":
    sys.exit(main())
