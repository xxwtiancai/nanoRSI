"""The edit history L_t and the summaries the search computes from it (RRSI, Eqs. history,
tried, yield, explore and prune), plus the annealed edit budget.

One ledger event per EDIT: a candidate that bundles n edits gets one measurement (Delta S,
Delta C, accepted) and every edit in the bundle carries it; as the edit budget anneals to one,
a record becomes evidence about a single component. A candidate dropped before it was
measured — critic reject, smoke fail, invalid evaluation — is recorded with delta_S = None
and enters neither the tried set nor the yield.

A proposer declares the component of each edit; the declaration is kept only when the diff
carries evidence of it, so a relabelled prompt tweak cannot pass as a skill, and an edit
cannot take an untried component's name to win a reserved exploration slot."""
from __future__ import annotations

import math
import re

K = ("prompt", "control_flow", "config", "output_plumbing", "context_mgmt", "client_tool", "skill", "memory", "subagent")
K_STR = ("client_tool", "skill", "memory", "subagent")  # the components that add machinery rather than change text

SIGNALS = (
    ("skill", [r"skills/"]),
    ("memory", [r"\bMemory\(", r"\.remember\(", r"\.recall\(", r"^memory\.py$", r"^memories?/"]),
    ("client_tool", [r"^tools?/", r"^scripts/", r"\bdef tool_", r"\bTOOLSETS\b"]),
    ("subagent", [r"\bsubcall\(", r"subagent", r"sub_agent"]),
    ("context_mgmt", [r"recent_steps", r"condens", r"summar", r"truncat", r"MAX_CONTEXT"]),
    ("output_plumbing", [r"tool_output", r"_clip", r"OUTPUT_LIMIT", r"observation"]),
    ("control_flow", [r"verify", r"nudge", r"loop_limit", r"reminder", r"max_steps"]),
)
CODE = (".py", ".sh")
_HEADER = re.compile(r"^\+\+\+ b/(.+)$", re.MULTILINE)

def budget(t: int, T: int, b_min: int, b_max: int) -> int:
    """b_t = ceil(b_min + (b_max - b_min) * (1 + cos(pi t / T)) / 2): several edits early, one late."""
    if T <= 0:
        return int(b_max)
    t = max(0, min(int(t), int(T)))
    return math.ceil(round(b_min + (b_max - b_min) * 0.5 * (1.0 + math.cos(math.pi * t / T)), 9))

def sections(diff: str) -> dict[str, list[str]]:
    """{file: its changed lines} of a unified diff between two harness trees."""
    out, name = {}, None
    for line in diff.splitlines():
        found = _HEADER.match(line)
        if found:
            name, out[found.group(1)] = found.group(1), []
        elif name and line[:1] in "+-" and not line.startswith(("+++", "---")) and line[1:].strip():
            out[name].append(line)
    return out

PLACES = ((r"^skills?/", "skill"), (r"^memor(y\.py|ies/)", "memory"), (r"^(tools?|scripts)/", "client_tool"))


def _changed_code(changes: dict[str, list[str]]) -> str:
    """Context lines and prose mentions of a tool cannot earn a structural novelty bonus."""
    return "\n".join(line[1:] for name, lines in changes.items() if name.endswith(CODE) for line in lines)


def classify(diff: str) -> str:
    """The component the diff itself says it changes: where a changed file lives first, then what the
    code mentions, then text; a code change that names nothing recognisable is control flow."""
    changes = sections(diff)
    changed = [name for name, lines in changes.items() if lines]
    if not changed:
        return "prompt"
    if all(name.endswith("policy.toml") for name in changed):
        return "config"
    placed = [component for name in changed for component in [_place(name)] if component]
    if placed:
        return placed[0]
    code = _changed_code(changes)
    if not code:
        return "prompt"
    for component, patterns in SIGNALS:
        if any(re.search(pattern, code) for pattern in patterns):
            return component
    return "control_flow"


def has_evidence(component: str, diff: str) -> bool:
    """Does the diff carry a sign of `component`? A declared tag is kept only when it does: a proposer
    can name a skill without shipping one, or relabel a control-flow change as an untried component
    to win a reserved exploration slot, and an unverified tag corrupts the tried set and the novelty term."""
    changes = sections(diff)
    changed = [name for name, lines in changes.items() if lines]
    code = _changed_code(changes)
    if component == "config":
        return any(name.endswith("policy.toml") for name in changed)
    if component == "prompt":
        return bool(changed) and not code and not any(_place(name) for name in changed)
    patterns = dict(SIGNALS).get(component, ())
    return any(_place(name) == component for name in changed) or any(re.search(p, code) for p in patterns)


def normalize(declared: object, diff: str) -> str:
    """The proposer's tag when the diff backs it; otherwise what the diff says."""
    return declared if isinstance(declared, str) and declared in K and has_evidence(declared, diff) else classify(diff)


def _place(name: str) -> str | None:
    return next((component for pattern, component in PLACES if re.match(pattern, name)), None)


def novelty(components: list[str], incumbent_counts: dict) -> int:
    """Structural components the candidate touches that the incumbent has never had an accepted edit on."""
    return sum(1 for c in set(components) if c in K_STR and incumbent_counts.get(c, 0) == 0)

def measured(rows: list[dict]) -> list[dict]:
    return [row for row in rows if row.get("delta_S") is not None and row.get("component") in K]

def tried(rows: list[dict]) -> set[str]:
    """T_t: components with at least one measured edit."""
    return {row["component"] for row in measured(rows)}

def accepted_counts(rows: list[dict]) -> dict[str, int]:
    return {c: sum(1 for row in rows if row.get("accepted") and row.get("component") == c) for c in K}

def yield_g(rows: list[dict], t: int, window: int) -> dict[str, float]:
    """g_t(l): the best measured gain of an edit on component l within the prune window; -inf when none."""
    gains = {c: -math.inf for c in tried(rows)}
    for row in measured(rows):
        if t - int(row["t"]) <= window:
            gains[row["component"]] = max(gains[row["component"]], float(row["delta_S"]))
    return gains

def prune_set(rows: list[dict], t: int, window: int) -> list[dict]:
    """B_t: components with nothing to show in the window, each with the machinery the incumbent
    still carries from them — removing it is itself a legitimate edit."""
    gains = yield_g(rows, t, window)
    out = []
    for component in sorted(gains):
        if gains[component] <= 0:
            kept = [{"t": row["t"], "edit_id": row.get("edit_id"), "hypothesis": row.get("hypothesis")}
                    for row in rows if row.get("accepted") and row.get("component") == component]
            out.append({"component": component, "recent_best_gain": None if gains[component] == -math.inf
                        else round(gains[component], 5), "accepted_edits_in_incumbent": kept})
    return out

def stall_flag(trajectory: list[float], t: int, w: int, delta: float) -> int:
    """sigma_t = 1[S_t - S_{t-w} <= delta]; 0 while fewer than w rounds exist."""
    return int(trajectory[t] - trajectory[t - w] <= delta) if w and t >= w and t < len(trajectory) else 0

def exploration(t: int, stall: int, untried: list[str], m_draft: int) -> str:
    """E_t, as the text handed to the proposer."""
    if stall and untried and m_draft:
        return (f"The run is STALLED: the incumbent has not moved by more than the noise band over the last "
                f"rounds. {m_draft} candidate slot(s) this round are RESERVED for an exploratory edit to a "
                f"component the run has never exercised: {', '.join(untried)}. A candidate holding a reserved "
                f"slot must put at least one of its edits on one of those components.")
    if untried:
        return f"Components not yet exercised in this run: {', '.join(untried)}. Not mandatory this round, " \
               "but evidence about them is missing."
    return "Every component has been exercised at least once in this run."

def render(rows: list[dict], n: int = 40) -> list[dict]:
    """Compact view of the most recent records for the proposer: measured outcomes dominate, and
    unmeasured ones are kept only for the last few, because a wall of aborts is not evidence."""
    kept, unmeasured = [], 0
    for row in reversed(rows):
        if row.get("delta_S") is None:
            unmeasured += 1
            if unmeasured > 4:
                continue
        kept.append(row)
        if len(kept) >= n:
            break
    keys = ("t", "variant", "edit_id", "component", "hypothesis", "targets_mode", "delta_S", "delta_C",
            "accepted", "outcome", "bundle", "detail")
    return [{key: row[key] for key in keys if row.get(key) is not None} for row in reversed(kept)]
