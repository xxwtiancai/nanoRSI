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

RESULT_CAP = 60_000
STOP = object()  # what a tool returns when it has ended the loop itself

def json_object(text: str) -> dict:
    """Find the first valid object, including inside prose, fences or a broken outer object."""
    decoder = json.JSONDecoder()
    for brace in re.finditer(r"\{", text):
        try:
            value, _ = decoder.raw_decode(text, brace.start())
            return value
        except ValueError:
            continue
        except RecursionError:
            # Skip truncated prefixes, but never dispatch a nested action from a complete, too-deep object.
            if _has_closing_brace(text[brace.start():]):
                raise
    raise ModelError("reply has no JSON object")

def _has_closing_brace(fragment: str) -> bool:
    """Check only brace depth outside quoted strings when the standard decoder hits its depth limit."""
    unquoted = re.sub(r'"(?:\\.|[^"\\])*"?', "", fragment, flags=re.DOTALL)
    depth = 0
    for brace in re.findall(r"[{}]", unquoted):
        depth += 1 if brace == "{" else -1
        if depth == 0:
            return True
    return False

def window(text: str, offset=1, limit=240) -> str:
    """Lines `offset` to `offset + limit - 1` of a text, numbered: the reading tool of every role."""
    start, count = max(1, int(offset or 1)), min(800, max(1, int(limit or 240)))
    lines = text.splitlines()
    shown = lines[start - 1:start - 1 + count]
    if not shown:
        return f"(the text has {len(lines)} lines; nothing at offset {start})"
    return "\n".join(f"{number}: {line[:2000]}" for number, line in enumerate(shown, start))

def grep_pattern(action: dict) -> tuple[re.Pattern, int]:
    """Trace readers treat invalid regular expressions as literal text."""
    pattern = str(action.get("pattern") or "")
    hits = min(200, max(1, int(action.get("max_hits") or 30)))
    try:
        return re.compile(pattern, re.IGNORECASE), hits
    except re.error:
        return re.compile(re.escape(pattern), re.IGNORECASE), hits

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
    try:
        return action, tools[name](action)
    except BudgetExhausted:
        raise  # the budget ends the run, not the role
    except Exception as error:  # noqa: BLE001 - tool errors go back to the proposer for repair
        return action, f"ERROR: {type(error).__name__}: {error}"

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
