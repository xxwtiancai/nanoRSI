"""The editable harness: everything about the system that is not the frozen model.

The agent side is what the agent reads at run time — the four always-on files,
on-demand skills, helper scripts — plus `policy.toml`, the knobs of the agent loop.
`improver/improver.md` and `improver/lessons.md` are the improver's own instructions
and what it has learned about improving; they sit in the same tree and pass the same
gate, which is what makes the loop recursive rather than iterative. A harness is a
plain dict {relative path: text}."""
from __future__ import annotations

import re
import tomllib
from pathlib import Path

ALWAYS_ON = ("systemprompt.md", "guardrails.md", "memory.md", "tool_guidance.md")
POLICY = "policy.toml"
IMPROVER_PROMPT = "improver/improver.md"
IMPROVER_LESSONS = "improver/lessons.md"
IMPROVER = (IMPROVER_PROMPT, IMPROVER_LESSONS)
SKILL_DIR = "skills"
SCRIPT_DIR = "scripts"
ALWAYS_ON_MAX_CHARS = 24_000
POLICY_DEFAULTS = {"max_steps": 40, "command_timeout_s": 120, "tool_output_chars": 4000, "recent_steps": 12,
                   "verify_before_done": False, "loop_limit": 3, "reminder_every": 0, "reminder_text": ""}
POLICY_RANGES = {"max_steps": (1, 200), "command_timeout_s": (5, 3600), "tool_output_chars": (200, 40_000),
                 "recent_steps": (2, 100), "loop_limit": (0, 20), "reminder_every": (0, 100)}
_COMPONENT = re.compile(r"^(systemprompt|guardrails|memory|tool_guidance)\.md$|^policy\.toml$"
                        r"|^improver/(improver|lessons)\.md$|^skills/[a-z0-9][a-z0-9_-]*/SKILL\.md$"
                        r"|^scripts/[a-z0-9][a-z0-9_-]*\.(py|sh)$")


class HarnessError(ValueError):
    pass


def read_tree(root: Path) -> dict[str, str]:
    root = Path(root)
    tree = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            tree[path.relative_to(root).as_posix()] = path.read_text(encoding="utf-8", errors="replace")
    return tree


def write_tree(tree: dict[str, str], root: Path) -> Path:
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    for stale in sorted((p for p in root.rglob("*") if p.is_file()), reverse=True):
        stale.unlink()
    for rel, body in tree.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
    return root


def validate_policy(data: object) -> dict:
    """Return the policy with defaults filled in, or raise. Unknown keys and out-of-range values are rejected."""
    if not isinstance(data, dict):
        raise HarnessError("policy.toml must be a table of settings")
    if set(data) - set(POLICY_DEFAULTS):
        raise HarnessError(f"unknown policy keys: {sorted(set(data) - set(POLICY_DEFAULTS))}")
    merged = dict(POLICY_DEFAULTS)
    for key, value in data.items():
        default = POLICY_DEFAULTS[key]
        if isinstance(default, bool):
            if not isinstance(value, bool):
                raise HarnessError(f"policy {key} must be true or false")
        elif key == "reminder_text":
            if not isinstance(value, str) or len(value) > 2000:
                raise HarnessError("policy reminder_text must be text of at most 2000 chars")
        else:
            low, high = POLICY_RANGES[key]
            if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
                raise HarnessError(f"policy {key} must be an integer between {low} and {high}")
        merged[key] = value
    return merged


def policy(tree: dict[str, str]) -> dict:
    """The agent loop settings of a validated harness tree."""
    return validate_policy(tomllib.loads(tree.get(POLICY, "")))


def validate(tree: dict[str, str]) -> None:
    """Reject paths off the surface, empty always-on sets, over-long context and bad policy or improver text."""
    if not any(name in tree and tree[name].strip() for name in ALWAYS_ON):
        raise HarnessError("harness needs at least one non-empty always-on component")
    for rel in tree:
        if not _COMPONENT.match(rel):
            raise HarnessError(f"not an editable component: {rel}")
    total = sum(len(tree.get(name, "")) for name in ALWAYS_ON)
    if total > ALWAYS_ON_MAX_CHARS:
        raise HarnessError(f"always-on text {total} chars exceeds {ALWAYS_ON_MAX_CHARS}")
    for rel, body in tree.items():
        if rel.startswith(SKILL_DIR + "/") and not body.strip().startswith("---") and "\n" not in body.strip():
            raise HarnessError(f"skill {rel} needs a description line")
        if rel in IMPROVER and not body.strip():
            raise HarnessError(f"{rel} may be absent but not empty")
    if POLICY in tree:
        policy(tree)


def diff_summary(before: dict[str, str], after: dict[str, str]) -> dict[str, list[str]]:
    return {
        "added": sorted(set(after) - set(before)),
        "removed": sorted(set(before) - set(after)),
        "modified": sorted(k for k in set(before) & set(after) if before[k] != after[k]),
    }


def changed(before: dict[str, str], after: dict[str, str]) -> bool:
    summary = diff_summary(before, after)
    return any(summary.values())


def skill_index(tree: dict[str, str]) -> list[tuple[str, str]]:
    """(name, first non-empty description line) for every skill."""
    index = []
    for rel, body in sorted(tree.items()):
        if rel.startswith(SKILL_DIR + "/") and rel.endswith("/SKILL.md"):
            name = rel.split("/")[1]
            lines = [line.strip().lstrip("#-* ") for line in body.splitlines() if line.strip() and not line.strip().startswith("---")]
            desc = next((line.split(":", 1)[1].strip() for line in lines if line.lower().startswith("description:")), lines[0] if lines else "")
            index.append((name, desc[:160]))
    return index


def render_always_on(tree: dict[str, str]) -> str:
    """The text the agent sees before the task: always-on files plus a skill index and
    the helper-script roster. Skills themselves load on demand."""
    parts = [tree[name].strip() for name in ALWAYS_ON if tree.get(name, "").strip()]
    skills = skill_index(tree)
    if skills:
        parts.append("# AVAILABLE SKILLS\nLoad one with the `load_skill` action when the situation matches:\n"
                     + "\n".join(f"- `{name}`: {desc}" for name, desc in skills))
    scripts = sorted(rel.split("/")[-1] for rel in tree if rel.startswith(SCRIPT_DIR + "/"))
    if scripts:
        parts.append("# HELPER SCRIPTS\nUnder the harness directory, run with `python3 <harness>/scripts/<name>`: "
                     + ", ".join(scripts))
    return "\n\n---\n\n".join(parts)


def render_improver(tree: dict[str, str]) -> str:
    """The improver's own editable instructions and lessons, as it reads them."""
    parts = [f"# {rel}\n{tree[rel].strip()}" for rel in IMPROVER if tree.get(rel, "").strip()]
    return "\n\n".join(parts)


def apply_edit(tree: dict[str, str], component: str, body: str | None) -> dict[str, str]:
    """Return a new tree with one component written (body None removes it)."""
    if not _COMPONENT.match(component):
        raise HarnessError(f"not an editable component: {component}")
    updated = dict(tree)
    if body is None:
        updated.pop(component, None)
    else:
        updated[component] = body if body.endswith("\n") else body + "\n"
    validate(updated)
    return updated


def describe(tree: dict[str, str], side: str = "all") -> str:
    """Harness listing for the improver's context window: the whole tree or only the agent side."""
    return "\n\n".join(f"=== {rel} ===\n{body.rstrip()}" for rel, body in sorted(tree.items())
                       if side == "all" or not rel.startswith("improver/"))
