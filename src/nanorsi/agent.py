"""The built-in terminal agent: the "self" the loop improves.

One JSON action line per turn, fenced bodies for file content — the reply grammar the
whole package uses. What models do when they slip is tolerated rather than wasted (see
`parse_action`); a rejected reply is never echoed back, so one lapse does not teach the
next. The loop itself is fixed code; its knobs are `policy.toml` and its knowledge is
the harness text, so every improvement is a readable diff. A shell is any object with
`exec(command, timeout_s) -> (returncode, output)`, which lets the same loop run on a
local directory or inside a benchmark sandbox."""
from __future__ import annotations

import json
import re
import secrets
import shlex
import time
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from . import harness
from .model import ModelError

TOOLS = (
    "You act through one JSON action per turn. The first line of every reply MUST be exactly one JSON object:\n"
    '{"tool": "bash", "cmd": "<shell command>"} | {"tool": "read", "path": "<file>"} | '
    '{"tool": "write", "path": "<file>"} | {"tool": "edit", "path": "<file>"} | '
    '{"tool": "load_skill", "name": "<skill>"} | {"tool": "done"}\n'
    "`write` takes ONE fenced block after the JSON line holding the COMPLETE file content; `edit` takes TWO "
    "fenced blocks, the exact text to replace and its replacement (it must match exactly once). Never put file "
    "content inside the JSON. Prefer small, checkable steps and read command output before moving on."
)
VERIFY_NUDGE = ("Before you finish: re-read the task statement, check the workspace against every requirement "
                "with a concrete command, fix anything missing, then say done again.")
LOOP_NUDGE = "You repeated the same action with the same result. Change approach."
_DONE = object()
MODEL_FAILED = "model call failed"  # the endpoint failed the rollout; scoring leaves it ungraded
_DISCARDED = "[invalid reply discarded]"
_NATIVE = re.compile(r"<tool_call>\s*bash\b[^:\n>]*[:>]\s*(.*?)</arg_value>", re.S)  # a model's own tool-call syntax
_NATIVE_PATH = re.compile(r"<tool_call>\s*(read|write|edit)\b[^:\n>]*[:>][ \t]*([^\s{}\x22\x27]*)")
_LOOSE = re.compile(r'^\s*\{\s*"tool"\s*:\s*"(\w+)"\s*,\s*"cmd"\s*:\s*"(.*?)"\s*\}\s*$', re.S)  # a command typed with unescaped quotes
_UNESCAPE = re.compile(r'\\(["\\])')  # of the JSON escapes, honour only \" and \\ ; the shell reads the rest as typed
_FENCED = re.compile(r"```[a-zA-Z0-9_.-]*\n(.*?)```", re.S)


@dataclass
class AgentResult:
    steps: int
    finished: bool
    trajectory: str
    usage: dict = field(default_factory=dict)
    error: str = ""
    seconds: float = 0.0


class _Loop:
    def __init__(self, model, system, instruction, tree, shell, policy):
        self.model, self.tree, self.shell, self.policy = model, tree, shell, policy
        self.task = f"# TASK\n{instruction}"
        self.messages = [{"role": "system", "content": system}, {"role": "user", "content": self.task}]
        self.steps: list[tuple[str, str, float]] = []  # (model reply, observation, seconds)
        self.usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0}
        self.verified, self.repeat, self.last = False, 0, ""

    def turn(self) -> str:
        text, spent = self.model.call(self.messages)
        for key in self.usage:
            self.usage[key] += spent.get(key, 0)
        try:
            head, bodies = parse_action(text)
        except ModelError as failure:
            _append(self, text, f"INVALID REPLY ({failure}). Answer again: one JSON action line first.", 0.0)
            return "running"
        tick = time.monotonic()
        observation, stop = _nudge(head, _act(head, bodies, self.tree, self.shell, self.policy), self)
        _append(self, text, "" if observation is _DONE else observation, time.monotonic() - tick)
        return "done" if stop else "running"


def run_agent(model, instruction: str, tree: dict, shell, *, harness_dir: str, policy: dict | None = None,
              time_budget_s: float = 0) -> AgentResult:
    """Run the loop until the agent says done, hits a policy limit or runs out of time."""
    policy = policy or harness.POLICY_DEFAULTS
    system = (harness.render_always_on(tree) + f"\n\n---\n\n{TOOLS}"
              + f"\n\n# HARNESS DIRECTORY\nHelper scripts live under {harness_dir}.")
    loop = _Loop(model, system, instruction, tree, shell, policy)
    started, state = time.monotonic(), "running"
    try:
        while len(loop.steps) < policy["max_steps"]:
            if time_budget_s and time.monotonic() - started > time_budget_s:
                state = "timeout"
                break
            state = loop.turn()
            if state != "running":
                break
    except ModelError as failure:
        # a call cut by the time the caller had left ends the rollout as the budget, not as a fault of the endpoint
        state = "timeout" if time_budget_s and time.monotonic() - started > time_budget_s else "model_error"
        if state == "model_error":
            loop.steps.append(("[MODEL ERROR]", str(failure), 0.0))
    state = "limited" if state == "running" else state
    error = {"timeout": "time budget reached", "limited": f"max_steps {policy['max_steps']} reached",
             "model_error": MODEL_FAILED}.get(state, "")
    return AgentResult(len(loop.steps), state == "done", _render(loop, state), loop.usage, error,
                       time.monotonic() - started)


def parse_action(text: str) -> tuple[dict, list[str]]:
    """(action, fenced bodies). The JSON object is taken from wherever the model put it, real newlines
    inside strings are kept, a shell command whose quotes the model did not escape is read as typed,
    `write` may carry its content in a `content` field, and `<tool_call>bash(bash): …</arg_value>` is
    understood too. In the first Terminal-Bench study a third of all replies failed the strict grammar."""
    text = text.replace("<|assistant|>", "\n")
    try:
        head = _object(text)
    except ModelError:
        head = _native(text)
    bodies = _FENCED.findall(text)
    if head.get("tool") == "write" and not bodies and isinstance(head.get("content"), str):
        bodies = [head["content"]]
    return head, bodies


_OPENS = re.compile(r'\{\s*"')
_CLOSE = re.compile(r"\}[ \t]*(?=$|</arg_value>)", re.M)


def _object(text: str) -> dict:
    """The first object with a tool, wherever the model put it and across the real newlines it left
    inside a string. Strict JSON is tried over every extent first; only then is a command repaired
    whose inner quotes or backslashes the model did not escape — longest extent first, and only to a
    brace that closes a line, so a brace inside the command never truncates or extends it."""
    opens = [found.start() for found in _OPENS.finditer(text)]
    strict = [(start, end) for start in opens for end in (index for index, char in enumerate(text) if char == "}" and index > start)]
    for start, end in strict:
        try:
            head = json.loads(text[start:end + 1], strict=False)
        except ValueError:
            continue
        if isinstance(head, dict) and "tool" in head:
            return head
    for start, end in reversed([(start, found.start()) for start in opens for found in _CLOSE.finditer(text, start)]):
        found = _LOOSE.match(text[start:end + 1])
        if found:
            return {"tool": found.group(1), "cmd": _UNESCAPE.sub(r"\1", found.group(2))}
    raise ModelError("reply has no JSON action")


def _native(text: str) -> dict:
    """`<tool_call>bash(bash): ls -la</arg_value>`; a file tool names its path the same way."""
    call, line = _NATIVE.search(text), _NATIVE_PATH.search(text)
    if call:
        return {"tool": "bash", "cmd": call.group(1).strip()}
    path = line.group(2).strip() if line else ""
    if path:
        return {"tool": line.group(1), "path": path}
    raise ModelError("reply has no JSON action")


def _shown(action: str, observation: str) -> str:
    """What the model sees again of a turn: a rejected reply is kept for the record, not for the model."""
    return _DISCARDED if observation.startswith("INVALID REPLY") else action


def _append(loop: _Loop, action: str, observation: str, seconds: float) -> None:
    loop.steps.append((action, observation, seconds))
    loop.messages += [{"role": "assistant", "content": _shown(action, observation)}, {"role": "user", "content": observation}]
    _condense(loop)


def _condense(loop: _Loop) -> None:
    """Keep the last `recent_steps` turns verbatim; older turns collapse to one line each."""
    keep = loop.policy["recent_steps"]
    if len(loop.steps) <= 2 * keep:
        return
    older = loop.steps[:-keep]
    digest = "# EARLIER STEPS (condensed; inspect the workspace if you need details)\n" + "\n".join(
        f"{n}. {_one(_shown(action, observation), 160)} -> {_one(observation, 120)}"
        for n, (action, observation, _s) in enumerate(older, 1))
    loop.messages = loop.messages[:1] + [{"role": "user", "content": loop.task + "\n\n" + digest}]
    for action, observation, _s in loop.steps[-keep:]:
        loop.messages += [{"role": "assistant", "content": action}, {"role": "user", "content": observation}]


def _nudge(head: dict, observation, loop: _Loop):
    """Policy reminders ride on the observation. Returns (observation, stop)."""
    policy = loop.policy
    if observation is _DONE:
        if policy["verify_before_done"] and not loop.verified:
            loop.verified = True
            return VERIFY_NUDGE, False
        return "", True
    action = " ".join(str(head.get(key, "")) for key in ("tool", "cmd", "path", "name"))
    loop.repeat = loop.repeat + 1 if policy["loop_limit"] and action == loop.last else 0
    loop.last = action
    notes = []
    if policy["loop_limit"] and loop.repeat >= policy["loop_limit"]:
        notes.append(LOOP_NUDGE)
    if policy["reminder_every"] and policy["reminder_text"] and (len(loop.steps) + 1) % policy["reminder_every"] == 0:
        notes.append(policy["reminder_text"])
    return observation + "".join(f"\n\n[REMINDER] {note}" for note in notes), False


def _act(head: dict, bodies: list[str], tree: dict, shell, policy: dict):
    tool = head.get("tool")
    if tool == "bash":
        cmd = str(head.get("cmd", ""))
        return _exec(cmd, shell, policy) if cmd.strip() else "ERROR: bash needs a cmd"
    if tool == "read":
        return _exec(f"cat -- {shlex.quote(str(head.get('path', '')))}", shell, policy)
    if tool == "write":
        return _write(head.get("path"), bodies, shell, policy)
    if tool == "edit":
        return _edit(head.get("path"), bodies, shell, policy)
    if tool == "load_skill":
        return _skill(head.get("name"), tree)
    if tool == "done":
        return _DONE
    return f"ERROR: unknown tool {tool!r}"


def _exec(cmd: str, shell, policy: dict, timeout_s: int | None = None) -> str:
    try:
        code, output = shell.exec(cmd, timeout_s or policy["command_timeout_s"])
    except (OSError, ValueError) as error:
        return f"ERROR: {type(error).__name__}: {error}"
    return f"[exit {code}]\n" + _clip(str(output), policy["tool_output_chars"])


def _write(path, bodies: list[str], shell, policy: dict) -> str:
    path = str(path or "")
    if not path:
        return "ERROR: write needs a path"
    if len(bodies) != 1 or not bodies[0].strip():
        return "ERROR: write takes exactly one fenced block with the complete content"
    content = bodies[0] if bodies[0].endswith("\n") else bodies[0] + "\n"
    mark = "NANORSI_" + secrets.token_hex(8)
    while mark in content:
        mark += "_"
    parent = shlex.quote(str(PurePosixPath(path).parent))
    return _exec(f"mkdir -p -- {parent} && cat > {shlex.quote(path)} <<'{mark}'\n{content}{mark}", shell, policy)


def _edit(path, bodies: list[str], shell, policy: dict) -> str:
    path = str(path or "")
    if not path:
        return "ERROR: edit needs a path"
    if len(bodies) < 2:
        return "ERROR: edit takes two fenced blocks: the text to replace, then its replacement"
    code, current = shell.exec(f"cat -- {shlex.quote(path)}", policy["command_timeout_s"])
    if code != 0:
        return f"ERROR: cannot read {path}: {_clip(str(current), 400)}"
    hits = str(current).count(bodies[0])
    if hits != 1:
        return f"ERROR: the text to replace matches {hits} times in {path}; it must match exactly once"
    return _write(path, [str(current).replace(bodies[0], bodies[1], 1)], shell, policy)


def _skill(name, tree: dict) -> str:
    name, rel = str(name or ""), f"{harness.SKILL_DIR}/{name}/SKILL.md"
    if rel not in tree:
        names = ", ".join(skill for skill, _ in harness.skill_index(tree)) or "(none)"
        return f"ERROR: no skill {name!r}. Available: {names}"
    return f"# SKILL {name}\n{tree[rel]}"


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    half = limit // 2
    return text[:half] + f"\n…(truncated {len(text) - limit} chars)…\n" + text[-half:]


def _one(text: str, limit: int) -> str:
    line = next((part.strip() for part in text.splitlines() if part.strip()), "")
    return line if len(line) <= limit else line[:limit] + "…"


def _render(loop: _Loop, state: str) -> str:
    lines = [f"# Trajectory — {len(loop.steps)} steps, ended `{state}`"]
    for n, (action, observation, seconds) in enumerate(loop.steps, 1):
        lines += [f"\n## step {n} ({seconds:.1f}s)", "### action", _clip(action.strip(), 2000),
                  "### observation", _clip(observation.strip(), 2000) or "(agent finished)"]
    return "\n".join(lines) + "\n"
