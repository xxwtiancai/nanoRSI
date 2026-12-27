"""Summarize selected failures and successes from the current agent’s evaluation."""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import harness, jsonloop
from .model import SearchFailed

LENSES = ("failure", "capability_gap", "success")
REPORT = ("failure_modes", "capability_gaps", "success_habits")
DIGEST_TURNS = 16

DIGESTER = """You are the trace digester of a self-improvement search. You read ONE trajectory of a terminal agent on one task and return a factual digest of it: what happened, where it went wrong or what made it work, in terms the harness can act on. You change nothing; your tools only read the trace file.

You act through one JSON object per turn, and nothing else:
{"action": "read_file", "offset": 1, "limit": 240}     lines of the trace, 1-based, inclusive
{"action": "grep", "pattern": "<text or regex>", "max_hits": 30}     the lines that match
{"action": "return", "digest": {...}}                   end with the digest

Start with the RUN header and with the VERIFIER section at the end of the file (what actually decided the outcome), then read the steps around the blocking point.

The digest:
{"task_id": "<as given>",
 "outcome": "pass" | "fail",
 "summary": "two to four sentences: what the agent did and how the run ended",
 "blocking_point": "for a failure, the step at which the run was effectively lost and what was decided or seen there; empty for a pass",
 "root_cause": "for a failure, the earliest flaw that made the rest follow; empty for a pass",
 "cause_seat": "model" or "harness" — "harness" when the loop itself lost the run: output truncated, context condensed away, a reply misparsed, a command cut off, time or steps exhausted, completion taken before the work was checked,
 "quotes": [{"step": <step number, or 0>, "quote": "<a line copied verbatim from the trace>"}]   up to six,
 "harness_lever": "what the harness — its loop, prompts, settings, tools, context handling — could have done differently to change the outcome; empty when nothing in its power would have",
 "transfer": "one sentence: whether other tasks of this kind would hit the same thing"}

Quote, do not paraphrase, when you cite the trace. If the verifier says the task passed, it passed, whatever the trajectory looks like."""

ANALYST = """You are the analyst of a self-improvement search. An agent built from a frozen model and a small harness — the loop's code, its prompts, settings and skills — was evaluated on a set of tasks; the harness is what the search may change, never the model. You read digests of the trajectories and report what the harness should do about them.

You act through one JSON object per turn, and nothing else:
{"action": "digest_many", "traces": [{"task_id": "...", "lens": "failure" | "capability_gap" | "success"}]}   dispatch one read-only digester per named trace; their digests come back to you, at most eight per call
{"action": "report", "failure_modes": [...], "capability_gaps": [...], "success_habits": [...]}   end with the report

Have every failed trace digested under the "failure" lens and every passing one under "success". Ask for a second digest under "capability_gap" of a failure whose seat is the harness: the model was trying and the loop's mechanics got in the way.

The report, each item an object:
failure_modes: {"name": "<short, stable name>", "description": "<the pattern, as mechanism and not as task>", "tasks": ["<task_id>", ...], "evidence": ["<quote>", ...], "cause_seat": "model" | "harness", "harness_lever": "<the kind of change that would address it>", "component": one of prompt, control_flow, config, output_plumbing, context_mgmt, client_tool, skill, memory, subagent}
capability_gaps: {"name": ..., "description": ..., "tasks": [...], "evidence": [...], "harness_lever": ...}   the agent had the right goal and the harness blocked it
success_habits: {"name": ..., "description": "<what passing runs did that must keep working>", "tasks": [...], "evidence": [...]}

Rank failure modes by how many tasks they touch and how plausibly the harness could flip them: a mode that spans several tasks is worth more than a task's private quirk. Describe causes and procedures, never a task's answer: the harness will be used on tasks it has never seen."""

def _safe(task_id: str) -> str:
    return re.sub(r"[^\w.-]+", "__", task_id)

def render(row: dict, task: dict, limit: int = 300_000) -> str:
    """One trial as a reader sees it: the task, the run, the trajectory and what the verifier said."""
    record = row.get("rollout") or {}
    run_dir = Path(record.get("run_dir") or ".")
    head = (f"# TASK {row['task']}\nreward {row.get('reward')} | trial {row.get('trial')} | finished {record.get('finished')}"
            f" | {record.get('steps', 0)} steps | {record.get('seconds', 0)} s | error: {record.get('error') or 'none'}\n\n"
            f"{task.get('instruction', '').strip()}\n\n# RUN\n")
    body = harness.text(run_dir / "trajectory.md") or "(no trajectory was written)\n"
    verdict = (harness.text(run_dir / "verifier.txt") or harness.text(run_dir / "score.json")
               or "(the verifier left no output)\n")
    return jsonloop.cap(head + body, limit) + "\n\n# VERIFIER\n" + jsonloop.cap(verdict, 12_000)

def select(rows: list[dict], n_fail: int, n_success: int) -> list[dict]:
    """The trials worth reading: the worst trial of each lowest-scoring task, then the best trial of
    the highest-scoring ones that are not among them."""
    by_task: dict[str, list[dict]] = {}
    for row in rows:
        if row.get("graded"):
            by_task.setdefault(row["task"], []).append(row)

    def mean(task: str) -> float:
        return sum(r["reward"] for r in by_task[task]) / len(by_task[task])

    ranked = sorted(by_task, key=mean)
    failing = [task for task in ranked if mean(task) < 1][:n_fail]
    passing = [task for task in ranked if task not in failing and mean(task) == 1][-n_success:]
    return ([min(by_task[t], key=lambda r: r["reward"]) for t in failing]
            + [max(by_task[t], key=lambda r: r["reward"]) for t in passing])

def build(session, rows: list[dict], index: dict, directory: Path, n_fail: int, n_success: int) -> list[dict]:
    """Render the selected trials into `directory`; the result is the trace table every role reads."""
    directory.mkdir(parents=True, exist_ok=True)
    traces = []
    for row in select(rows, n_fail, n_success):
        path = directory / f"{_safe(row['task'])}.txt"
        path.write_text(render(row, index.get(row["task"], {})), encoding="utf-8")
        traces.append({"task_id": row["task"], "path": str(path), "reward": row["reward"],
                       "lens": "success" if row["reward"] >= 1 else "failure"})
    return traces

def digest(session, trace: dict, brief: str, directory: Path) -> dict:
    """One digester over one trace, filed beside the traces so that a resumed run reads it back."""
    path = directory / "digests" / f"{_safe(trace['task_id'])}.{trace['lens']}.json"
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    body = harness.text(trace["path"])
    tools = {"read_file": lambda a: jsonloop.window(body, a.get("offset", 1), a.get("limit", 240)),
             "grep": lambda a: _grep(body, a)}
    prompt = f"{brief}\n\n# THE TRACE\n{json.dumps(trace, ensure_ascii=False)}\n\nDigest it."
    action = jsonloop.ask(session, "digester", DIGESTER, prompt, tools, stop=("return",), turns=DIGEST_TURNS,
                          keep=directory / "digesters" / f"{_safe(trace['task_id'])}.{trace['lens']}.md")
    if not isinstance((action or {}).get("digest"), dict):
        raise SearchFailed(f"the digester never returned a digest of {trace['task_id']}")
    result = {"task_id": trace["task_id"], "lens": trace["lens"], "reward": trace["reward"], "digest": action["digest"]}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    return result

def _grep(body: str, action: dict) -> str:
    pattern, hits = str(action.get("pattern") or ""), min(200, max(1, int(action.get("max_hits") or 30)))
    try:
        found = re.compile(pattern, re.IGNORECASE)
    except re.error:
        found = re.compile(re.escape(pattern), re.IGNORECASE)
    lines = [f"{n}: {line[:400]}" for n, line in enumerate(body.splitlines(), 1) if found.search(line)]
    return "\n".join(lines[:hits]) + (f"\n…({len(lines) - hits} more)" if len(lines) > hits else "") or "(no match)"

def _many(session, action: dict, traces: list[dict], brief: str, directory: Path) -> str:
    """The analyst's one tool: a digester per named trace."""
    known = {trace["task_id"]: trace for trace in traces}
    out = []
    for item in (action.get("traces") or [])[:8]:
        if isinstance(item, dict) and item.get("task_id") in known:
            trace = dict(known[item["task_id"]])
            if item.get("lens") in LENSES:
                trace["lens"] = item["lens"]
            out.append(digest(session, trace, brief, directory))
    return json.dumps(out, ensure_ascii=False) if out else "ERROR: traces must name task_ids from the table"

def analyze(session, traces: list[dict], brief: str, prior: dict, directory: Path, turns: int) -> dict:
    """The analyst's report over the trace table. `prior` is the previous round's report, for stable names."""
    table = "\n".join(f"{t['task_id']} | reward {t['reward']} | {t['lens']} | {t['path']}" for t in traces)
    names = [mode.get("name") for mode in prior.get("failure_modes", []) if isinstance(mode, dict) and mode.get("name")]
    prompt = (f"{brief}\n\n# TRACES (task_id | reward | lens | file)\n{table}\n\n"
              + (f"Failure-mode names of the previous report: {names}. Keep a name when the mode is the same.\n\n"
                 if names else "")
              + "Have every trace digested, then report.")
    tools = {"digest_many": lambda a: _many(session, a, traces, brief, directory)}
    action = jsonloop.ask(session, "analyst", ANALYST, prompt, tools, stop=("report",), turns=turns,
                          keep=directory / "analyst.md")
    if not isinstance(action, dict) or not all(isinstance(action.get(key), list) for key in REPORT):
        raise SearchFailed("the analyst never delivered a report")
    report = {key: action[key] for key in REPORT}
    (directory / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    return report

def briefs(path: Path) -> dict[str, str]:
    """The domain paragraph of each role, from a file with an `## analyst` section and its likes."""
    out, role = {}, None
    for line in harness.text(path).splitlines():
        found = re.match(r"^##\s+(\w+)\s*$", line)
        if found:
            role = found.group(1)
        elif role:
            out[role] = (out.get(role, "") + line + "\n").strip()
    return out
