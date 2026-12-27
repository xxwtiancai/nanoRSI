"""The agent loop of the seed harness. One JSON action per turn, fenced bodies for file content.

What models do when they slip is tolerated rather than wasted (see `parse_action`): a rejected
reply is never echoed back, so one lapse does not teach the next. Everything the loop reads —
the prompt files beside it, `policy.toml`, the skills — is part of the harness, and so is this
file: the search may rewrite all of it.

Contract with the runner, `ctx`: `instruction`, `harness_dir`, `time_budget_s`,
`model.call(messages) -> (text, usage)`, `shell.exec(command, timeout_s) -> (returncode,
output)` and `note(text)`. `run(ctx)` returns a Result whose `error` begins with
"model call failed" only when the endpoint failed, and is empty when the agent said done."""
from __future__ import annotations

import json
import re
import secrets
import shlex
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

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
MODEL_FAILED = "model call failed"  # what the scorer reads as "the endpoint failed this rollout"
DEFAULTS = {"max_steps": 40, "command_timeout_s": 120, "tool_output_chars": 4000, "recent_steps": 12,
            "verify_before_done": False, "loop_limit": 3, "reminder_every": 0, "reminder_text": ""}
_DONE = object()
_DISCARDED = "[invalid reply discarded]"
_SKILL_NAME = re.compile(r"^[A-Za-z0-9_-]+$")
_NATIVE = re.compile(r"<tool_call>\s*bash\b[^:\n>]*[:>]\s*(.*?)</arg_value>", re.DOTALL)  # a model's own tool-call syntax
_NATIVE_PATH = re.compile(r"<tool_call>\s*(read|write|edit)\b[^:\n>]*[:>][ \t]*([^\s{}\x22\x27]*)")
_LOOSE = re.compile(r'^\s*\{\s*"tool"\s*:\s*"(\w+)"\s*,\s*"cmd"\s*:\s*"(.*?)"\s*\}\s*$', re.DOTALL)  # quotes left unescaped
_UNESCAPE = re.compile(r'\\(["\\])')  # of the JSON escapes, honour only \" and \\ ; the shell reads the rest as typed
_FENCED = re.compile(r"```[a-zA-Z0-9_.-]*\n(.*?)```", re.DOTALL)
_OPENS = re.compile(r'\{\s*"')
_CLOSE = re.compile(r"\}[ \t]*(?=$|</arg_value>)", re.MULTILINE)
_STAMP = re.compile(r"^\[exit \d+\]$")


class BadReply(ValueError):
    """A reply with no action in it."""


class EndpointFailed(RuntimeError):
    """The model call raised. What it raised came from the runner: the endpoint, or the clock."""


@dataclass
class Result:
    steps: int
    finished: bool
    trajectory: str
    usage: dict
    error: str
    seconds: float


class _Loop:
    def __init__(self, ctx, system: str, policy: dict):
        self.ctx, self.shell, self.policy = ctx, ctx.shell, policy
        self.task = f"# TASK\n{ctx.instruction}"
        self.messages = [{"role": "system", "content": system}, {"role": "user", "content": self.task}]
        self.steps: list[tuple[str, str, float]] = []  # (model reply, observation, seconds)
        self.usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0}
        self.verified, self.repeat, self.last = False, 0, ""

    def call(self) -> tuple[str, dict]:
        try:
            return self.ctx.model.call(self.messages)
        except Exception as failure:  # the runner raises for the endpoint and for the clock, and for nothing else
            raise EndpointFailed(f"{type(failure).__name__}: {failure}"[:300]) from failure

    def turn(self) -> str:
        text, spent = self.call()
        for key in self.usage:
            self.usage[key] += spent.get(key, 0)
        try:
            head, bodies = parse_action(text)
        except BadReply as failure:
            _append(self, text, f"INVALID REPLY ({failure}). Answer again: one JSON action line first.", 0.0)
            return "running"
        tick = time.monotonic()
        observation, stop = _nudge(head, _act(head, bodies, self), self)
        _append(self, text, "" if observation is _DONE else observation, time.monotonic() - tick)
        return "done" if stop else "running"


def run(ctx) -> Result:
    """Run the loop until the agent says done, hits a policy limit or runs out of time."""
    root = Path(ctx.harness_dir)
    if not root.is_dir():  # read where this loop runs; a directory that is not there is a wiring fault, not a harness
        raise FileNotFoundError(f"the harness directory {ctx.harness_dir} is not where this loop runs")
    policy = _policy(root)
    prompt = _system(root)
    scripts = getattr(ctx, "script_dir", "") or ctx.harness_dir
    system = prompt + f"\n\n---\n\n{TOOLS}\n\n# HARNESS DIRECTORY\nSkills and helper scripts live under {scripts}."
    loop = _Loop(ctx, system, policy)
    loaded = (f"{len(list(root.glob('*.md')))} prompt files, {len(prompt)} chars; "
              f"policy max_steps {policy['max_steps']}, command_timeout_s {policy['command_timeout_s']}")
    started = time.monotonic()
    deadline = started + ctx.time_budget_s
    state = "running"
    try:
        while len(loop.steps) < policy["max_steps"]:
            if time.monotonic() >= deadline:
                state = "timeout"
                break
            state = loop.turn()
            if state != "running":
                break
    except EndpointFailed as failure:
        # a call cut by the time the caller had left ends the rollout as the budget, not as a fault of the endpoint
        state = "timeout" if time.monotonic() >= deadline - 1 else "model_error"
        if state == "model_error":
            loop.steps.append(("[MODEL ERROR]", str(failure), 0.0))
    state = "limited" if state == "running" else state
    error = {"timeout": "time budget reached", "limited": f"max_steps {policy['max_steps']} reached",
             "model_error": MODEL_FAILED}.get(state, "")
    return Result(len(loop.steps), state == "done", _render(loop, state, loaded), loop.usage, error, time.monotonic() - started)


def _policy(root: Path) -> dict:
    """`policy.toml` over the defaults; a file that cannot be read leaves the defaults in place."""
    try:
        data = tomllib.loads((root / "policy.toml").read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        data = {}
    return {**DEFAULTS, **{key: data[key] for key in DEFAULTS if key in data}}


def _system(root: Path) -> str:
    """The always-on prompt: every markdown file beside the loop, the system prompt first."""
    files = sorted(root.glob("*.md"), key=lambda path: (path.name != "systemprompt.md", path.name))
    parts = [f"# {path.stem.upper()}\n{path.read_text(encoding='utf-8').strip()}" for path in files]
    return "\n\n".join(parts)


def parse_action(text: str) -> tuple[dict, list[str]]:
    """(action, fenced bodies). The JSON object is taken from wherever the model put it, real newlines
    inside strings are kept, a shell command whose quotes the model did not escape is read as typed,
    `write` may carry its content in a `content` field, and `<tool_call>bash(bash): …</arg_value>` is
    understood too. In the first Terminal-Bench study a third of all replies failed the strict grammar."""
    text = text.replace("<|assistant|>", "\n")
    try:
        head = _object(text)
    except BadReply:
        head = _native(text)
    bodies = _FENCED.findall(text)
    if head.get("tool") == "write" and not bodies and isinstance(head.get("content"), str):
        bodies = [head["content"]]
    return head, bodies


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
    loose = [(start, found.start()) for start in opens for found in _CLOSE.finditer(text, start)]
    for start, end in reversed(loose):
        found = _LOOSE.match(text[start:end + 1])
        if found:
            return {"tool": found.group(1), "cmd": _UNESCAPE.sub(r"\1", found.group(2))}
    raise BadReply("reply has no JSON action")


def _native(text: str) -> dict:
    """`<tool_call>bash(bash): ls -la</arg_value>`; a file tool names its path the same way."""
    call, line = _NATIVE.search(text), _NATIVE_PATH.search(text)
    if call:
        return {"tool": "bash", "cmd": call.group(1).strip()}
    if line and (path := line.group(2).strip()):
        return {"tool": line.group(1), "path": path}
    raise BadReply("reply has no JSON action")


def _shown(action: str, observation: str) -> str:
    """What the model sees again of a turn: a rejected reply is kept for the record, not for the model."""
    return _DISCARDED if observation.startswith("INVALID REPLY") else action


def _append(loop: _Loop, action: str, observation: str, seconds: float) -> None:
    loop.steps.append((action, observation, seconds))
    loop.messages += [{"role": "assistant", "content": _shown(action, observation)},
                      {"role": "user", "content": observation}]
    _condense(loop)


def _condense(loop: _Loop) -> None:
    """Keep the last `recent_steps` turns verbatim; older turns collapse to one line each."""
    keep = loop.policy["recent_steps"]
    if len(loop.steps) <= 2 * keep:
        return
    older = loop.steps[:-keep]
    digest = "# EARLIER STEPS (condensed; inspect the workspace if you need details)\n" + "\n".join(
        f"{n}. {_first(_shown(action, observation), 160)} -> {_first(observation, 120)}"
        for n, (action, observation, _s) in enumerate(older, 1))
    loop.messages = [loop.messages[0], {"role": "user", "content": loop.task + "\n\n" + digest}]
    for action, observation, _s in loop.steps[-keep:]:
        loop.messages += [{"role": "assistant", "content": action}, {"role": "user", "content": observation}]


def _first(text: str, limit: int) -> str:
    """The first line that says something. The `[exit N]` stamp in front of an observation is not it:
    the first Terminal-Bench study condensed every older step to that stamp alone."""
    lines = [part.strip() for part in text.splitlines() if part.strip()]
    if len(lines) > 1 and _STAMP.match(lines[0]):
        lines = lines[1:]
    line = lines[0] if lines else ""
    return line if len(line) <= limit else line[:limit] + "…"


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


def _act(head: dict, bodies: list[str], loop: _Loop):
    tool = head.get("tool")
    if tool == "bash":
        cmd = str(head.get("cmd", ""))
        return _exec(cmd, loop) if cmd.strip() else "ERROR: bash needs a cmd"
    if tool == "read":
        return _exec(f"cat -- {shlex.quote(str(head.get('path', '')))}", loop)
    if tool == "write":
        return _write(head.get("path"), bodies, loop)
    if tool == "edit":
        return _edit(head.get("path"), bodies, loop)
    if tool == "load_skill":
        return _skill(head.get("name"), Path(loop.ctx.harness_dir))
    if tool == "done":
        return _DONE
    return f"ERROR: unknown tool {tool!r}"


def _exec(cmd: str, loop: _Loop, timeout_s: int | None = None) -> str:
    try:
        code, output = loop.shell.exec(cmd, timeout_s or loop.policy["command_timeout_s"])
    except Exception as error:  # the runner refuses a command once the time is spent; report it and let the loop end
        raise EndpointFailed(f"{type(error).__name__}: {error}"[:300]) from error
    return f"[exit {code}]\n" + _clip(str(output), loop.policy["tool_output_chars"])


def _write(path, bodies: list[str], loop: _Loop) -> str:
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
    return _exec(f"mkdir -p -- {parent} && cat > {shlex.quote(path)} <<'{mark}'\n{content}{mark}", loop)


def _edit(path, bodies: list[str], loop: _Loop) -> str:
    path = str(path or "")
    if not path:
        return "ERROR: edit needs a path"
    if len(bodies) < 2:
        return "ERROR: edit takes two fenced blocks: the text to replace, then its replacement"
    code, current = loop.shell.exec(f"cat -- {shlex.quote(path)}", loop.policy["command_timeout_s"])
    if code != 0:
        return f"ERROR: cannot read {path}: {_clip(str(current), 400)}"
    hits = str(current).count(bodies[0])
    if hits != 1:
        return f"ERROR: the text to replace matches {hits} times in {path}; it must match exactly once"
    return _write(path, [str(current).replace(bodies[0], bodies[1], 1)], loop)


def _skill(name, root: Path) -> str:
    name = str(name or "")
    path = root / "skills" / name / "SKILL.md"
    if not _SKILL_NAME.match(name) or not path.is_file():
        names = ", ".join(sorted(p.parent.name for p in (root / "skills").glob("*/SKILL.md"))) or "(none)"
        return f"ERROR: no skill {name!r}. Available: {names}"
    return f"# SKILL {name}\n{path.read_text(encoding='utf-8')}"


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    half = limit // 2
    return text[:half] + f"\n…(truncated {len(text) - limit} chars)…\n" + text[-half:]


def _render(loop: _Loop, state: str, loaded: str) -> str:
    lines = [f"# Trajectory — {len(loop.steps)} steps, ended `{state}`", f"Harness as run: {loaded}."]
    for n, (action, observation, seconds) in enumerate(loop.steps, 1):
        lines += [f"\n## step {n} ({seconds:.1f}s)", "### action", _clip(action.strip(), 2000),
                  "### observation", _clip(observation.strip(), 2000) or "(agent finished)"]
    return "\n".join(lines) + "\n"
