"""A report derived from the ledger alone: the configuration, what was spent, every round
with its candidates and verdicts, every edit with its measurement, and every evaluation —
including, once a harness is scored on a split that is scored once, that score.
`nanorsi report` rewrites it at any time; it decides nothing."""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from .ledger import Ledger


def write(root: Path, ledger: Ledger, config) -> str:
    """Rebuild reports/report.{md,json} from the ledger; returns the markdown."""
    rows = ledger.events()
    data = {"experiment": config.experiment_id, "model": config.model.model, "evolve": asdict(config.evolve),
            "events": len(rows), "usage": ledger.usage(rows), "baseline": _of(rows, "baseline"),
            "freeze": _of(rows, "freeze")[-1:], "rounds": _of(rows, "round"), "edits": _of(rows, "edit"),
            "evaluations": _of(rows, "eval"), "calibration": _of(rows, "calibrated")}
    markdown = _render(data)
    out = Path(root) / "reports"
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "report.md").write_text(markdown, encoding="utf-8")
    return markdown

def _of(rows: list[dict], event: str) -> list[dict]:
    return [row for row in rows if row.get("event") == event]

def _cell(text: object, limit: int = 160) -> str:
    return str(text or "").replace("|", "\\|").replace("\n", " ")[:limit]

def _render(data: dict) -> str:
    use, base = data["usage"], (data["baseline"] or [None])[0]
    lines = [f"# nanoRSI report — {data['experiment']}", "",
             (f"Model `{data['model'] or 'not configured'}` · {data['events']} ledger events · {use['rollouts']} "
             f"rollouts, {use['search_calls']} search calls, {use['input_tokens']} input and {use['output_tokens']} output tokens.")]
    if data["model"] == "offline-demo":
        lines += ["", "> Offline tutorial with scripted replies. These scores illustrate the workflow only.",
                  "", ("Compare `verify_before_done` in [the seed](../harness/policy.toml) and "
                  "[the final agent](../harness.final/policy.toml)."), ""]
    if base:
        band = "configured" if data["evolve"]["delta"] is not None else "calibrated"
        cost = f"{base['C']:.0f} tokens per trial" if base["C"] else "unavailable"
        lines.append(f"Baseline (seed harness): S = {base['S']:.4f}, C = {cost}, noise band "
                     f"delta = {base['delta']:.4f} ({band}).")
    frozen = data["freeze"][0] if data["freeze"] else None
    tests = [row for row in data["evaluations"] if row["split"] == "test"]
    if tests:
        lines += ["", "## Test results", "", "| Agent | Mean score | Graded trials |", "| --- | ---: | ---: |"]
        for row in tests:
            rated = row["expected"] - row["missing"]
            lines.append(f"| {row['harness']} | {row['S']:.1%} | {rated}/{row['expected']} |")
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
    lines += ["", "## Evaluations", "", "| job | harness | split | tasks x k | S | C | missing |", "|---|---|---|---|---|---|---|"]
    for row in data["evaluations"]:
        cost = f"{row['C']:.0f}" if row["C"] else "—"
        lines.append(f"| {row.get('job')} | {row.get('harness')} | {row.get('split')} | {row.get('tasks')} x {row.get('k')} | "
                     f"{row.get('S'):.4f} | {cost} | {row.get('missing')} |")
    return "\n".join(lines) + "\n"

def _candidate(cand: dict) -> str:
    decision = cand.get("decision") or {}
    if cand.get("gate_failure"):
        return f"{cand.get('variant')}: {cand['gate_failure']}"
    verdict = "admissible" if decision.get("admissible") else _cell(decision.get("reason"), 80)
    return f"{cand.get('variant')}: S {decision.get('S'):.4f}, {verdict}"
