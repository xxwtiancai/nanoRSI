"""One JSON action per turn: the loop every search role runs on (analyst, digester,
proposer, critic). The role's system prompt names its actions; `tools` maps an action to a
function returning what the model sees next. The loop ends when the model sends one of the
`stop` actions, or when a tool returns STOP — how a final action is validated before it
counts — and files the whole exchange where `keep` says."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .model import BudgetExhausted, ModelError

_FENCE = re.compile(r"```[a-zA-Z0-9_.-]*\n(.*?)```", re.DOTALL)
RESULT_CAP = 60_000
STOP = object()  # what a tool returns when it has ended the loop itself

def json_object(text: str) -> dict:
    """The first balanced JSON object in a reply, wherever the model put it. The bare reply is
    searched before any fenced block, so an example quoted in prose is not taken for the call."""
    for body in [text, *_FENCE.findall(text)]:
        start = body.find("{")
        while start != -1:
            found = _balanced(body, start)
            if found is not None:
                try:
                    value = json.loads(found)
                except ValueError:
                    value = None
                if isinstance(value, dict):
                    return value
            start = body.find("{", start + 1)
    raise ModelError("reply has no JSON object")

def _balanced(body: str, start: int) -> str | None:
    """The text from `start` to the brace that closes the object it opens; strings are skipped."""
    depth, inside, escaped = 0, False, False
    for index in range(start, len(body)):
        char = body[index]
        if inside:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                inside = False
        elif char == '"':
            inside = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return body[start:index + 1]
    return None

def window(text: str, offset=1, limit=240) -> str:
    """Lines `offset` to `offset + limit - 1` of a text, numbered: the reading tool of every role."""
    start, count = max(1, int(offset or 1)), min(800, max(1, int(limit or 240)))
    lines = text.splitlines()
    shown = lines[start - 1:start - 1 + count]
    if not shown:
        return f"(the text has {len(lines)} lines; nothing at offset {start})"
    return "\n".join(f"{number}: {line[:2000]}" for number, line in enumerate(shown, start))

def cap(text: str, limit: int = RESULT_CAP) -> str:
    """A text too long to show whole: its head and its tail."""
    if len(text) <= limit:
        return text
    half = limit // 2
    return f"{text[:half]}\n…(omitted {len(text) - limit} chars)…\n{text[-half:]}"

def run(model, system: str, prompt: str, tools: dict, *, stop: tuple[str, ...] = (), max_turns: int = 30,
        keep: Path | None = None) -> tuple[dict | None, dict, str]:
    """(last action, usage, transcript). The action is None when the last reply had no JSON object."""
    messages = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
    usage, exchange, action = {"calls": 0, "input_tokens": 0, "output_tokens": 0}, [], None
    try:
        for _turn in range(max_turns):
            text, spent = model.call(messages)
            for key in usage:
                usage[key] += spent.get(key, 0)
            exchange.append(f"# MODEL\n\n{text}")
            action, outcome = _act(text, tools, stop)
            if outcome is None or outcome is STOP:
                break
            exchange.append(f"# RESULT\n\n{cap(str(outcome))}")
            messages += [{"role": "assistant", "content": text}, {"role": "user", "content": cap(str(outcome))}]
    except ModelError:  # the exchange is evidence even when the endpoint cut it short
        _file(keep, system, prompt, exchange)
        raise
    _file(keep, system, prompt, exchange)
    return action, usage, "\n\n".join(exchange)

def _act(text: str, tools: dict, stop: tuple[str, ...]) -> tuple[dict | None, object]:
    """(the reply's action, what the model sees next). None ends the loop; STOP means a tool did."""
    try:
        action = json_object(text)
    except ModelError as error:
        return None, f"ERROR: {error}; reply with exactly one JSON object"
    name = action.get("action")
    if not isinstance(name, str):
        return action, "ERROR: the action has no name"
    if name in stop:
        return action, None
    if name not in tools:
        return action, f"ERROR: unknown action {name!r}"
    return action, _apply(tools[name], action)

def _apply(tool, action: dict):
    try:
        return tool(action)
    except BudgetExhausted:
        raise  # the budget ends the run, not the role
    except Exception as error:  # noqa: BLE001 - tool errors go back to the proposer for repair
        return f"ERROR: {type(error).__name__}: {error}"

def _file(keep: Path | None, system: str, prompt: str, exchange: list[str]) -> None:
    if keep is not None:
        keep.parent.mkdir(parents=True, exist_ok=True)
        keep.write_text(f"# SYSTEM\n\n{system}\n\n# PROMPT\n\n{prompt}\n\n" + "\n\n".join(exchange), encoding="utf-8")

def ask(session, role: str, system: str, prompt: str, tools: dict, *, stop: tuple[str, ...] = (), turns: int = 30,
        keep: Path | None = None):
    """One search-role invocation under the workspace's call budget: the role's last action, or None."""
    action, _usage, _transcript = session.search(
        role, lambda: run(session.model, system, prompt, tools, stop=stop, max_turns=turns, keep=keep))
    return action
