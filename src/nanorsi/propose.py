"""Draft one candidate in an isolated directory and validate each edit against the diff."""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import harness, history, jsonloop

REQUIRED = ("id", "component", "hypothesis", "targets_mode", "predicted_affected", "retroactive_check")
PROMPT_CAP = 240_000
SYSTEM = """You are the proposer of a self-improvement search. In front of you is a copy of an agent harness — the loop's code (`agent.py`), its prompts, settings and skills — and the evidence from its last evaluation: digests of where the SAME frozen model failed and what the verifier said. You change the harness so that the model solves more of the tasks like the ones it failed. What you save is what runs, unattended, on every task.

You act through one JSON object per turn, and nothing else:
{"action": "list_files"}                                                  the harness directory
{"action": "read_file", "path": "agent.py", "offset": 1, "limit": 300}     numbered lines of a harness file
{"action": "edit_file", "path": "prompts/systemprompt.md", "old": "<exact text>", "new": "<replacement>"}   `old` must occur exactly once
{"action": "write_file", "path": "skills/<new name>/SKILL.md", "content": "<the whole file>"}   new files only
{"action": "list_traces"}                                                 the trajectories behind the digests
{"action": "read_trace", "task_id": "<id>", "offset": 1, "limit": 300}    numbered lines of a rendered trace
{"action": "grep_traces", "pattern": "<text or regex>", "max_hits": 30}
{"action": "done", "edits": [{...}, ...]}                                 end, with every edit tagged

Each edit in `done`:
{"id": "E1",
 "component": one of prompt, control_flow, config, output_plumbing, context_mgmt, client_tool, skill, memory, subagent,
 "hypothesis": "the failure mode it targets, the mechanism, and why that mechanism would flip those tasks",
 "targets_mode": "<name of the failure mode in the report, or a new name>",
 "why_not_lower_lever": "why a cheaper lever — a setting, a line of prompt — does not fix it",
 "predicted_affected": ["<concrete task_id from this round's traces>", ...],
 "retroactive_check": "walk one failing trajectory: the step at which this edit changes what happens next",
 "regression_risk": "what passing behaviour it could disturb, and why it will not",
 "files": ["<the paths it changed>"]}   optional; name them when a candidate bundles edits of different kinds, so that each is judged on its own lines

An edit is one independent change that works on its own; dependent parts are one edit, and independent fixes are separate edits. Stay within the edit budget given in your context. Read `agent.py` and the files the report points at before you change them; a trace that does not look like its digest is the trace to trust.

The loop's contract with the runner stays as it is: `run(ctx)` returns an object with the attributes it returns today, `error` begins "model call failed" only when the endpoint failed, and `agent.py` is the one Python file that is imported — other code is data, or a script the agent runs. Your code must never raise on a task: guard what can fail, degrade, and always return. Nothing in the harness may read a verifier, a reward file or the run's own state, and nothing may carry what one trial saw into the next."""

class Workspace:
    def __init__(self, root: Path, before: dict[str, str], draft: dict[str, str] | None = None):
        self.root = Path(root).resolve()
        self.before, self.draft = before, before if draft is None else draft
        harness.write_tree(self.draft, self.root)

    def _path(self, rel: object) -> Path:
        rel = str(rel or "").strip()
        path = (self.root / rel).resolve()
        if not rel or Path(rel).is_absolute() or not path.is_relative_to(self.root):
            raise ValueError(f"{rel!r} is outside the harness directory")
        return path

    def list_files(self) -> list[str]:
        return sorted(harness.read_tree(self.root))

    def read(self, rel, offset, limit) -> str:
        path = self._path(rel)
        if not path.is_file():
            raise ValueError(f"no such file: {rel}; list_files shows what there is")
        return jsonloop.window(path.read_text(encoding="utf-8"), offset, limit)

    def edit(self, rel, old, new) -> str:
        path = self._path(rel)
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        old = str(old or "")
        if not old.strip() or text.count(old) != 1:
            raise ValueError(f"the text to replace occurs {text.count(old)} times in {rel}; it must occur exactly once")
        path.write_text(text.replace(old, str(new or ""), 1), encoding="utf-8")
        return f"edited {rel}"

    def write(self, rel, content) -> str:
        path = self._path(rel)
        if Path(rel).suffix not in harness.SOURCE:
            raise ValueError(f"{rel}: a harness holds text files of these kinds only: {', '.join(harness.SOURCE)}")
        if path.exists():
            raise ValueError(f"{rel} exists; use edit_file on it")
        content = str(content or "")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content if content.endswith("\n") else content + "\n", encoding="utf-8")
        return f"wrote {rel} ({len(content)} chars)"

    def tree(self) -> dict[str, str]:
        return harness.read_tree(self.root)

def propose(session, root: Path, tree: dict[str, str], traces: list[dict], parts: dict, out: Path, *, budget: int,
            reserved: list[str], draft: dict | None = None, repair: str = "", turns: int = 40) -> dict | None:
    """Start from the last draft, but always compare the full candidate to the incumbent."""
    work, done = Workspace(root, tree, draft), {}
    tools = {
        "list_files": lambda a: "\n".join(work.list_files()) or "(empty)",
        "read_file": lambda a: work.read(a.get("path"), a.get("offset", 1), a.get("limit", 300)),
        "edit_file": lambda a: work.edit(a.get("path"), a.get("old"), a.get("new")),
        "write_file": lambda a: work.write(a.get("path"), a.get("content")),
        "list_traces": lambda a: table(traces),
        "read_trace": lambda a: _read(traces, a),
        "grep_traces": lambda a: _grep(traces, a),
        "done": lambda a: _finish(a, work, done, budget, reserved),
    }
    prompt = _prompt(parts, budget, reserved, repair, work.draft)
    system = SYSTEM + "\n\n" + session.brief.get("proposer", "")
    jsonloop.ask(session, "proposer", system, prompt, tools, turns=turns, keep=out / "proposer.md")
    if done.get("edits") is None:
        return None
    after = work.tree()
    return {"edits": done["edits"], "tree": after, "diff": harness.diff(tree, after), "root": str(root)}

def _finish(action: dict, work: Workspace, done: dict, budget: int, reserved: list[str]):
    edits = action.get("edits")
    if not isinstance(edits, list) or not edits:
        return "ERROR: done takes edits, a non-empty list; change the harness and tag every change"
    tree = work.tree()
    if tree == work.before or tree == work.draft:
        return "ERROR: nothing was changed"
    diff = harness.diff(work.before, tree)
    try:
        harness.validate(tree)
    except harness.HarnessError as error:
        return f"ERROR: {error}"
    if len(edits) > budget:
        return f"ERROR: {len(edits)} edits exceed this round's budget of {budget}; split the candidate or drop edits"
    tagged = []
    for number, edit in enumerate(edits, 1):
        if not isinstance(edit, dict):
            return "ERROR: every edit is an object"
        missing = [key for key in REQUIRED if not edit.get(key) or not str(edit[key]).strip()]
        if missing:
            return f"ERROR: edit {number} is missing {', '.join(missing)}"
        component = str(edit["component"]).lower()
        if component not in history.K:
            return f"ERROR: edit {number} has unknown component, choose from {', '.join(history.K)}"
        files = [name for name in edit.get("files", []) if isinstance(name, str)] if isinstance(edit.get("files"), list) else []
        scope = harness.diff(work.before, tree, files) or diff  # the lines the edit says are its own, else the whole candidate
        tagged.append({**edit, "id": str(edit["id"]), "component": history.normalize(component, scope)})
    if reserved and not any(edit["component"] in reserved for edit in tagged):
        return f"ERROR: this candidate holds a reserved slot: at least one edit must be on {', '.join(reserved)}"
    done["edits"] = tagged
    return jsonloop.STOP

def _prompt(parts: dict, budget: int, reserved: list[str], repair: str, draft: dict) -> str:
    def shown(key: str) -> str:
        return json.dumps(parts.get(key), ensure_ascii=False, indent=1)

    text = (f"{parts.get('variant', '')}\nEdit budget b_t = {budget}: bundle at most {budget} independent edit(s) in this candidate.\n"
            + (f"{len(reserved)} candidate slot(s) this round are reserved: at least one edit must be on "
               f"{', '.join(reserved)}.\n" if reserved else "")
            + ("\n# WHY YOUR LAST PROPOSAL WAS REFUSED\nYour previous changes are already in the working copy. "
               "Fix only the objections, then declare ALL remaining edits against the original parent.\n" + repair if repair else "")
            + f"\n\n{parts.get('constitution', '')}\n\n# CURRENT HARNESS SOURCE\n{jsonloop.cap(harness.dump(draft), 100_000)}"
            + f"\n\n# EDIT HISTORY (rejected and losing edits are negative evidence)\n{shown('history')}\n\n{parts.get('exploration', '')}\n"
            + (f"\n# COMPONENTS TO PRUNE\n{shown('prune')}\n" if parts.get("prune") else "")
            + f"\n# ANALYSIS OF THE INCUMBENT'S LAST EVALUATION\n{shown('report')}\n\n# TRACE DIGESTS\n{shown('digests')}\n\n"
            "The harness directory is yours: list_files, read agent.py and what the report points at, read the trace "
            "behind a mode you doubt, make the edits, then call done with every edit tagged.")
    return text[:PROMPT_CAP]

def table(traces: list[dict]) -> str:
    return "\n".join(f"{t['task_id']} | reward {t['reward']} | {t['lens']} | {len(harness.text(t['path']).splitlines())} lines"
                     for t in traces)

def _trace(traces: list[dict], task_id: object) -> dict:
    for trace in traces:
        if trace["task_id"] == task_id:
            return trace
    raise ValueError(f"no trace named {task_id!r}; list_traces shows what there is")

def _read(traces: list[dict], action: dict) -> str:
    trace = _trace(traces, action.get("task_id"))
    return jsonloop.window(harness.text(trace["path"]), action.get("offset", 1), action.get("limit", 300))

def _grep(traces: list[dict], action: dict) -> str:
    pattern, hits = str(action.get("pattern") or ""), min(200, max(1, int(action.get("max_hits") or 30)))
    try:
        found = re.compile(pattern, re.IGNORECASE)
    except re.error:
        found = re.compile(re.escape(pattern), re.IGNORECASE)
    out = []
    for trace in traces:
        out += [f"{trace['task_id']}:{n}: {line[:300]}" for n, line in enumerate(harness.text(trace["path"]).splitlines(), 1)
                if found.search(line)][:hits]
    return "\n".join(out) or "(no match)"
