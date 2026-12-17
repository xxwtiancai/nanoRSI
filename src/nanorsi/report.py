"""Reports are derived views over the ledger: the generation table, the accepted edits,
the frozen test result with its noise band, and the budget. They select nothing and are
regenerated from scratch each time."""
from __future__ import annotations

import json
import random
from pathlib import Path

SEED_LABEL = "seed/test"


def _mean(values: list[float]):
    return sum(values) / len(values) if values else None


def _bootstrap(values: list[float], resamples: int = 2000, seed: int = 0) -> list[float] | None:
    """Percentile bootstrap of the mean over tasks: the noise band of one measurement."""
    if not values:
        return None
    rng, means = random.Random(seed), []
    for _ in range(resamples):
        means.append(_mean([rng.choice(values) for _ in values]))
    means.sort()
    return [means[int(0.025 * resamples)], means[min(resamples - 1, int(0.975 * resamples))]]


def _test(events: list[dict]) -> dict:
    """Per harness: graded count, mean reward, noise band; plus the paired comparison against the seed."""
    rows = [row for row in events if row.get("event") == "scored" and row.get("split") == "test"]
    labels = {}
    for label in dict.fromkeys(row["label"] for row in rows):
        items = [row for row in rows if row["label"] == label]
        rewards = [row["reward"] for row in items if row["graded"]]
        labels[label] = {"tasks": len(items), "graded": len(rewards), "mean": _mean(rewards), "ci95": _bootstrap(rewards),
                         "steps": _mean([row["rollout"]["steps"] for row in items]) or 0.0,
                         "seconds": round(sum(row["seconds"] for row in items), 1)}
    seed = {row["task"]: row["reward"] for row in rows if row["label"] == SEED_LABEL and row["graded"]}
    pairs = {}
    for label in labels:
        other = {row["task"]: row["reward"] for row in rows if row["label"] == label and row["graded"]}
        deltas = [other[task] - seed[task] for task in other if task in seed]
        if label != SEED_LABEL and deltas:
            pairs[label] = {"n": len(deltas), "delta": _mean(deltas), "ci95": _bootstrap(deltas),
                            "wins": sum(d > 0 for d in deltas), "ties": sum(d == 0 for d in deltas),
                            "losses": sum(d < 0 for d in deltas)}
    return {"labels": labels, "versus_seed": pairs,
            "rows": [{key: row[key] for key in ("task", "label", "graded", "reward")} for row in rows]}


def summarize(ledger) -> dict:
    events = ledger.events()
    parents: dict[str, list] = {}
    for row in events:
        if row.get("event") == "scored" and row.get("split") == "val" and row["label"].endswith("/parent"):
            stat = parents.setdefault(row["label"], [0.0, 0])
            if row["graded"]:
                stat[0] += row["reward"]
                stat[1] += 1
    generations = [{**row, "parent_val": parents.get(f"g{row['generation']}/parent")}
                   for row in events if row.get("event") == "generation"]
    accepted = [{"generation": row["generation"], "chosen": row["chosen"], "files": child["files"],
                 "hypothesis": child["hypothesis"]}
                for row in generations if row["decision"] == "accept"
                for child in row["children"] if child.get("adopted")]
    freezes = [row for row in events if row.get("event") == "freeze"]
    return {"generations": generations, "accepted": accepted, "test": _test(events), "usage": ledger.usage(),
            "frozen": {key: value for key, value in freezes[-1].items() if key != "tree"} if freezes else None,
            "improver_errors": [{"name": row["name"], "error": row["error"]} for row in events
                                if row.get("event") == "improver" and row.get("error")],
            "events": len(events)}


def _fmt(value) -> str:
    return "—" if value is None else f"{value:.3f}"


def _child(cell: dict) -> str:
    if cell.get("error"):
        return f"c{cell['index']}: invalid edit — {cell['error'][:90]}"
    verdict = "adopted" if cell.get("adopted") else "rejected"
    return (f"c{cell['index']}: {cell['hypothesis'][:120]} → val {cell['val_passed']:g}/{cell['graded_n']} "
            f"vs parent {cell['parent_passed']:g} ({verdict})")


def render(summary: dict, config) -> str:
    lines = [f"# nanoRSI report — {config.experiment_id}", "",
             f"mode `{config.experiment.mode}` · {config.experiment.generations} generations × "
             f"{config.experiment.children} children · model `{config.model.model}` · runner `{config.runner.kind}` · "
             f"{'frozen' if summary['frozen'] else 'not frozen'} · {summary['events']} ledger events", ""]
    test = summary["test"]
    if test["labels"]:
        lines += ["## Test split — scored once, after freeze", "",
                  "| harness | graded / tasks | mean reward | 95% band | mean steps | agent time |",
                  "| --- | ---: | ---: | --- | ---: | ---: |"]
        for label, stat in test["labels"].items():
            band = f"[{stat['ci95'][0]:.3f}, {stat['ci95'][1]:.3f}]" if stat["ci95"] else "—"
            lines.append(f"| {label.split('/')[0]} | {stat['graded']} / {stat['tasks']} | {_fmt(stat['mean'])} | {band} | "
                         f"{stat['steps']:.1f} | {stat['seconds'] / 60:.0f} min |")
        lines.append("")
        for label, pair in test["versus_seed"].items():
            lines.append(f"- **{label.split('/')[0]} − seed: {pair['delta'] * 100:+.1f} pp** over {pair['n']} paired tasks "
                         f"(95% band {pair['ci95'][0] * 100:+.1f} to {pair['ci95'][1] * 100:+.1f}), "
                         f"{pair['wins']}W/{pair['ties']}T/{pair['losses']}L")
        lines.append("")
    lines += ["## Generations — val split, parent re-measured in the same session", "",
              "| gen | failure families | parent val | children: hypothesis → val vs parent | improver self-edit | decision |",
              "| --- | --- | ---: | --- | --- | --- |"]
    for row in summary["generations"]:
        parent = row["parent_val"]
        pv = f"{parent[0]:g}/{parent[1]}" if parent and parent[1] else "—"
        note = f" ⚠ {row['diagnose_error'][:60]}" if row.get("diagnose_error") else ""
        kids = "<br>".join(_child(child) for child in row["children"]) or "(no valid child)"
        edit = ", ".join(name.split("/")[-1] for name in row["self_edit"]["files"]) if row.get("self_edit") else "—"
        chosen = f" → {row['chosen']}" if row.get("chosen") else ""
        lines.append(f"| {row['generation']} | {', '.join(row['families']) or '—'}{note} | {pv} | {kids} | {edit} | "
                     f"**{row['decision']}**{chosen} |")
    lines.append("")
    if summary["accepted"]:
        lines += ["## What the loop changed in the harness", ""]
        lines += [f"- generation {row['generation']} ({row['chosen']}): `{', '.join(row['files'])}` — {row['hypothesis'][:220]}"
                  for row in summary["accepted"]] + [""]
    if summary["improver_errors"]:
        lines += [f"Improver calls that failed: {len(summary['improver_errors'])} (see the ledger)", ""]
    use = summary["usage"]
    lines += [f"Budget used: {use['rollouts']} rollouts · {use['improver_calls']} improver calls · "
              f"{use['input_tokens']:,} input / {use['output_tokens']:,} output tokens", ""]
    return "\n".join(lines)


def write(workspace: Path, ledger, config) -> Path:
    summary = summarize(ledger)
    out = Path(workspace) / "reports"
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    path = out / "report.md"
    path.write_text(render(summary, config), encoding="utf-8")
    return path
