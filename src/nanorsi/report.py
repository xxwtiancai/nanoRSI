"""Rebuild the experiment report from the ledger without influencing selection."""
from __future__ import annotations

import json
from dataclasses import asdict
from math import comb
from pathlib import Path
from statistics import mean

from . import evaluate
from .ledger import Ledger


def write(root: Path, ledger: Ledger, config) -> str:
    rows = ledger.events()
    pinned = rows[0] if rows else {}
    data = {"experiment": pinned.get("experiment", config.experiment_id), "model": pinned.get("model", config.model.model),
            "evolve": pinned.get("evolve", asdict(config.evolve)),
            "events": ledger.verify(rows), "usage": ledger.usage(rows), "baseline": _of(rows, "baseline"),
            "freeze": _of(rows, "freeze")[-1:], "rounds": _of(rows, "round"), "edits": _of(rows, "edit"),
            "evaluations": _of(rows, "eval"), "calibration": _of(rows, "calibrated")}
    frozen = data["freeze"][0] if data["freeze"] else None
    data["same_as_seed"] = bool(frozen and (frozen["harness"] == "seed" or frozen["tree_digest"] == pinned.get("seed_digest")))
    data["paired"] = _paired(rows, frozen) if frozen and not data["same_as_seed"] else {}
    markdown = _render(data, frozen)
    out = Path(root) / "reports"
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "report.md").write_text(markdown, encoding="utf-8")
    return markdown

def _of(rows: list[dict], event: str) -> list[dict]:
    return [row for row in rows if row.get("event") == event]

def _paired(rows, frozen):
    """Give each shared task one vote, regardless of how many repeats were graded."""
    labels = ("seed", frozen["harness"])
    held = rows[frozen["seq"] + 1:]
    results = {}
    for split, tasks in rows[0]["splits"].items():
        done = {r["job"]: r for r in _of(held, "eval") if r["split"] == split}
        if split == "train" or not set(labels) <= done.keys():
            continue
        scores = {}
        for label in labels:
            trials = evaluate.latest(held, label, split)
            ev = evaluate.collect(label, label, done[label]["k"], split, list(trials.values()))
            scores[label] = {task: r.rewards for task, r in ev.per_task.items()}
        common = [t for t in tasks if all(scores[label].get(t) for label in labels)]
        seed, final = [[mean(scores[label][t]) for t in common] for label in labels]
        changes = [round(b - a, 12) for a, b in zip(seed, final)]
        wins, losses = sum(d > 0 for d in changes), sum(d < 0 for d in changes)
        n = wins + losses
        tail = sum(comb(n, i) for i in range(min(wins, losses) + 1))
        results[split] = {"rewards": scores, "excluded": [t for t in tasks if t not in common],
                          "seed": mean(seed) if common else None, "final": mean(final) if common else None,
                          "delta": mean(changes) if common else None, "wins": wins, "losses": losses,
                          "ties": len(common) - n, "sign_p": min(1, 2 * tail / 2**n) if n else None}
    return results

def _cell(text: object, limit: int = 160) -> str:
    return str(text or "").replace("|", "\\|").replace("\n", " ")[:limit]

def _render(data: dict, frozen: dict | None) -> str:
    use, base = data["usage"], (data["baseline"] or [None])[0]
    lines = [f"# nanoRSI report — {data['experiment']}", "",
             (f"Model `{data['model'] or 'not configured'}` · {data['events']} ledger events · {use['rollouts']} "
             f"rollouts, {use['search_calls']} search calls, {use['input_tokens']} input and {use['output_tokens']} output tokens recorded.")]
    if data["model"] == "offline-demo":
        lines += ["", "> Offline tutorial with scripted replies. These scores illustrate the workflow only.",
                  "", ("Compare `verify_before_done` in [the seed](../harness/policy.toml) and "
                  "[the final agent](../harness.final/policy.toml)."), ""]
    if base:
        band = "configured" if data["evolve"]["delta"] is not None else "calibrated"
        cost = f"{base['C']:.0f} tokens per trial" if base["C"] else "unavailable"
        lines.append(f"Baseline (seed harness): S = {base['S']:.4f}, C = {cost}, noise band "
                     f"delta = {base['delta']:.4f} ({band}).")
    if data["same_as_seed"]:
        lines += ["", "The frozen agent is identical to seed. There is no new agent to compare."]
    for split in ("test", "val", "holdout"):
        lines += _results(data, split)
    lines += ["", "## Selected agent", "", "Frozen harness: " + (
        f"`{frozen['harness']}` ({frozen['tree_digest']}), evolve S = {frozen['evolve_S']:.4f}" if frozen
        else "none — the run is open")]
    lines += ["", "## Rounds", "", "S is mean reward. C is tokens per trial when usage is available.", "",
              "| Round | Edit budget | Stalled | Starting S | Candidates | Winner |", "|---|---|---|---|---|---|"]
    for row in data["rounds"]:
        cells = [_candidate(cand) for cand in row.get("candidates", [])]
        lines.append(f"| {row['t'] + 1} | {row.get('budget')} | {row.get('stalled')} | {row.get('incumbent_S'):.4f} | "
                     f"{'<br>'.join(cells)} | {row.get('winner') or 'the incumbent stays'} |")
    lines += ["", "## Edits", "", "| Round | Candidate | Edit | Component | Δ score | Δ cost | Verdict | Hypothesis |",
              "|---|---|---|---|---|---|---|---|"]
    for row in data["edits"]:
        gain = "—" if row.get("delta_S") is None else f"{row['delta_S']:+.4f}"
        cost = "—" if row.get("delta_C") is None else f"{row['delta_C']:+.1%}"
        lines.append(f"| {row['t'] + 1} | {row.get('label')} | {row.get('edit_id') or '—'} | {row.get('component') or '—'} | "
                     f"{gain} | {cost} | {row.get('outcome')} | {_cell(row.get('hypothesis'))} |")
    return "\n".join(lines + _results(data, "train")) + "\n"

def _results(data, split):
    rows = [r for r in data["evaluations"] if r["split"] == split]
    if not rows:
        return []
    lines = ["", f"## {split.title()} results", "", "| Agent | Trial mean | Graded trials | Tasks × k | C | Missing | Job |",
             "|---|---:|---:|---:|---:|---:|---|"]
    for r in rows:
        cost = f"{r['C']:.0f}" if r["C"] else "—"
        lines.append(f"| {r['harness']} | {r['S']:.1%} | {r['expected'] - r['missing']}/{r['expected']} | "
                     f"{r['tasks']} × {r['k']} | {cost} | {r['missing']} | {r['job']} |")
    if pair := data["paired"].get(split):
        count = pair["wins"] + pair["ties"] + pair["losses"]
        lines += ["", f"### Paired {split} · seed → {data['freeze'][0]['harness']} · {count}/{count + len(pair['excluded'])} tasks", ""]
        if count:
            lines.append(f"Task means {pair['seed']:.1%} → {pair['final']:.1%} ({100 * pair['delta']:+.1f} pp). "
                         f"{pair['wins']} wins, {pair['ties']} ties, {pair['losses']} losses.")
        if pair["sign_p"] is not None:
            lines.append(f"Two-sided sign test on non-tied tasks, p = {pair['sign_p']:.4g}.")
        if any(r["missing"] for r in rows if r["job"] in pair["rewards"]):
            lines.append("Incomplete coverage. Task means use graded repeats only.")
        if pair["excluded"]:
            lines.append("Excluded for lack of paired scores — " + ", ".join(map(_cell, pair["excluded"])))
    return lines

def _candidate(cand: dict) -> str:
    decision = cand.get("decision") or {}
    if cand.get("gate_failure"):
        return f"{cand.get('variant')}: {cand['gate_failure']}"
    verdict = "admissible" if decision.get("admissible") else _cell(decision.get("reason"), 80)
    return f"{cand.get('variant')}: S {decision.get('S'):.4f}, {verdict}"
