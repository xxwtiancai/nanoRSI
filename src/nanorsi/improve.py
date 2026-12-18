"""The improver: the same model, reading execution evidence, editing the harness.

Three structured calls, each in the package's reply grammar. Diagnose groups the
failures of a generation into families with quoted evidence. Prescribe turns one family
into a small edit of the agent side of the harness under a falsifiable hypothesis.
Self-edit is what makes the loop recursive: the improver rewrites its own instructions
and lessons from the record of which hypotheses survived validation. The role text and
the reply grammar are fixed code; everything under `improver/` is the improver's to
change, and no edit may copy a task's answer or identifier into the harness."""
from __future__ import annotations

import json
from pathlib import Path

from . import harness
from .model import ModelError, ask

MAX_FILES = 2
DIAGNOSE = (
    "You diagnose why an agent failed its tasks. Reply with one JSON header line "
    '{"families": [{"name": "<short snake_case name>", "share": <fraction of failures this explains>, '
    '"cause": "<the mechanism, not a restatement>", "evidence": ["<task_id: quoted line>", ...]}]} '
    "listing at most 5 families, most important first. A family must appear in more than one task or explain a "
    "total failure. Name mechanisms the harness can change (instructions, policy, skills), never task answers."
)
PRESCRIBE = (
    "You improve an agent harness. Edit one or two agent-side components to address ONE failure family across "
    'tasks. Reply with one JSON header line {"family": "...", "hypothesis": "<if ..., then val passes rise '
 'because ...>", "expected": "<observable change in behaviour>", "files": ["<path>", ...]} followed by one '
    "fenced block per listed file holding its COMPLETE new content. Editable here: systemprompt.md, guardrails.md, "
    "memory.md, tool_guidance.md, policy.toml, skills/<slug>/SKILL.md (first line: description), "
    "scripts/<slug>.py|sh. Change as little as possible: an unchanged component is not an edit. Never copy a "
    "task's answer, data or identifier into the harness."
)
SELF_EDIT = (
    "You are the improver and you may now rewrite yourself. From the record of which hypotheses survived "
    "validation, update your own instructions or lessons so that the next generation prescribes better. Reply "
    'with one JSON header line {"files": ["improver/lessons.md", "improver/improver.md"], "rationale": "..."} '
    "followed by one fenced block per listed file with its COMPLETE new content. improver.md says how to diagnose "
    "and prescribe; lessons.md is what the evidence so far supports. Keep each under 120 lines and keep the ban "
    "on task-specific content."
)


def clip(text: str, limit: int, head: int = 600) -> str:
    """Tail-biased excerpt: how a trajectory ended matters more than how it began."""
    text = text or ""
    if len(text) <= limit:
        return text
    return text[:head] + f"\n…(omitted {len(text) - limit} chars)…\n" + text[-(limit - head):]


def _system(fixed: str, tree: dict) -> str:
    own = harness.render_improver(tree)
    return fixed + (f"\n\n# IMPROVER INSTRUCTIONS (yours; you may rewrite them)\n{own}" if own else "")


def _files(header: dict, bodies: list[str], allowed) -> list[str]:
    """The files a reply edits. A ModelError here is sent back to the model once before it is recorded."""
    files = header.get("files")
    if (not isinstance(files, list) or not files or len(files) > MAX_FILES
            or any(not isinstance(f, str) or not allowed(f) for f in files) or len(bodies) < len(files)):
        raise ModelError(f"reply must list 1-{MAX_FILES} editable files, each followed by its fenced full content")
    return files


def _edited(tree: dict, files: list[str], bodies: list[str]) -> dict:
    """The tree with each listed file replaced by its body, or a ModelError saying what is wrong with the edit."""
    child = tree
    try:
        for rel, body in zip(files, bodies):
            child = harness.apply_edit(child, rel, body)
    except harness.HarnessError as error:  # a policy value out of range, text that is not TOML, a path that is not a component
        raise ModelError(str(error)) from error
    if not harness.changed(tree, child):
        raise ModelError("edit left the harness unchanged")
    return child


def evidence_view(rows: list[dict], *, brief: int = 1500, full: int = 3500, detailed: int = 4) -> str:
    """What the improver sees of a generation's rollouts: every task in brief, failures first and in full."""
    order = {"FAIL": 0, "UNGRADED": 1, "PASS": 2}
    parts = []
    for row in sorted(rows, key=lambda r: order.get(_verdict(r), 3)):
        rollout = row["rollout"]
        text = Path(rollout["run_dir"], "trajectory.md")
        body = text.read_text(encoding="utf-8", errors="replace") if text.is_file() else "(no trajectory)"
        limit = full if _verdict(row) == "FAIL" and sum(p.startswith("## ") and "— FAIL" in p for p in parts) < detailed else brief
        note = f" — {rollout['error']}" if rollout.get("error") else ""
        parts.append(f"## {row['task']} — {row['split']} — {_verdict(row)} — {rollout['steps']} steps, "
                     f"{rollout['seconds']}s{note}\n{clip(body, limit)}")
    return "\n\n".join(parts)


def _verdict(row: dict) -> str:
    return "UNGRADED" if not row["graded"] else "PASS" if row["reward"] else "FAIL"


def history_view(history: list[dict]) -> str:
    """One line per finished generation: what was tried and what validation said."""
    lines = []
    for record in history:
        outcomes = "; ".join(
            f"child {c['index']} ({c['hypothesis'][:160]}) -> {'ADOPTED' if c.get('adopted') else 'rejected'}"
            f" [val {c.get('val_passed')}/{c.get('graded_n')} vs parent {c.get('parent_passed')}]"
            if not c.get("error") else f"child {c['index']} -> invalid edit: {c['error'][:120]}"
            for c in record["children"])
        edit = "; improver rewrote itself" if record.get("self_edit") else ""
        lines.append(f"- generation {record['generation']}: families {', '.join(record['families']) or '(none)'}; "
                     f"{outcomes or 'no child was proposed'}{edit}; decision {record['decision']}")
    return "\n".join(lines) or "(no generation has finished yet)"


def diagnose(session, tree: dict, evidence: list[dict]) -> tuple[list[dict], str]:
    """Group the current harness's failures into families. Returns (families, error): none only if nothing failed."""
    user = (f"# GOAL\n{session.config.goal}\n\n# EVIDENCE (rollouts of the current harness on train and validation; "
            "validation decides adoption, the test split is never shown)\n" + evidence_view(evidence))

    def call(transcript):
        header, _bodies, usage = ask(session.model, _system(DIAGNOSE, tree), user, keep=transcript)
        items = header.get("families") if isinstance(header.get("families"), list) else []
        families = [{"name": str(item["name"])[:60], "share": _number(item.get("share")), "cause": str(item.get("cause", ""))[:400],
                     "evidence": [str(e)[:240] for e in (item.get("evidence") or [])][:6]}
                    for item in items if isinstance(item, dict) and item.get("name")]
        if not families and any(_verdict(row) != "PASS" for row in evidence):
            raise ModelError("reply names no failure family")
        return families[:5], usage
    return session.improver("diagnose", call)


def prescribe(session, tree: dict, family: dict, history: list[dict]) -> tuple[dict | None, str]:
    """One child per failure family: a small agent-side edit under a hypothesis."""
    user = "\n\n".join([
        f"# GOAL\n{session.config.goal}", "# FAILURE FAMILY\n" + json.dumps(family, ensure_ascii=False),
        "# CURRENT HARNESS (agent side)\n" + harness.describe(tree, "agent"),
        "# EARLIER GENERATIONS\n" + history_view(history),
        "# YOUR JOB\nAddress this family. Edit as few components as possible; do not touch tasks' answers."])

    def accept(header: dict, bodies: list[str]) -> tuple[list[str], dict]:
        """A prescription checked in full before it counts: the files it may edit, the edit itself, and
        that it changes something without copying a task's identifier."""
        files = _files(header, bodies, lambda f: not f.startswith("improver/"))
        child = _edited(tree, files, bodies)
        copied = [rel for rel in files if _names(child.get(rel, ""), session.task_ids)]
        if copied:
            raise ModelError(f"harness text names a task identifier ({', '.join(copied)}): memorisation is not improvement")
        return files, child

    def call(transcript):
        header, bodies, usage = ask(session.model, _system(PRESCRIBE, tree), user, keep=transcript, check=accept)
        files, child = accept(header, bodies)
        return {"family": family.get("name", ""), "hypothesis": str(header.get("hypothesis", ""))[:500],
                "expected": str(header.get("expected", ""))[:300], "files": files, "tree": child, "usage": usage}, usage
    return session.improver("prescribe", call, family=family.get("name", ""))


def self_edit(session, tree: dict, history: list[dict]) -> tuple[dict | None, str]:
    """The recursive step: the improver rewrites its own instructions or lessons."""
    user = ("# GENERATION RECORD\n" + history_view(history) + "\n\n# YOUR CURRENT SELF\n"
            + (harness.render_improver(tree) or "(no instructions yet)"))

    def accept(header: dict, bodies: list[str]) -> tuple[list[str], dict]:
        files = _files(header, bodies, lambda f: f in harness.IMPROVER)
        return files, _edited(tree, files, bodies)

    def call(transcript):
        header, bodies, usage = ask(session.model, _system(SELF_EDIT, tree), user, keep=transcript, check=accept)
        files, child = accept(header, bodies)
        return {"files": files, "rationale": str(header.get("rationale", ""))[:400], "tree": child, "usage": usage}, usage
    return session.improver("self_edit", call)


def _names(text: str, task_ids: list[str]) -> bool:
    return any(task_id in text for task_id in task_ids)


def _number(value) -> float:
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return 0.0
