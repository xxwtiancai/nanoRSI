"""Chat-completions client (standard library only). One configured endpoint serves
the frozen policy and every search role; `call(messages)` returns (text, usage)."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from pathlib import Path


class ModelError(RuntimeError):
    pass

class SearchFailed(RuntimeError):
    """A search role (analyst, digester, proposer, critic) could not deliver; the run records it and moves on."""


class BudgetExhausted(RuntimeError):
    """A budget is spent. It ends the run, whatever was in progress; it is never a tool's error to be read."""

def load_api_key(path: str) -> str:
    if not path:
        raise ModelError("model.api_key_file is not configured; run `nanorsi configure`")
    try:
        text = Path(path).expanduser().read_text(encoding="utf-8").strip()
    except OSError as error:
        raise ModelError(f"api key file unreadable: {path}") from error
    if not text or any(c.isspace() for c in text):
        raise ModelError("api key file must contain exactly one key")
    return text

class Model:
    def __init__(self, config, *, api_key: str | None = None, transport=None):
        self.config = config
        self._key = api_key
        self._transport = transport  # test seam: fn(payload) -> response dict

    def key(self) -> str:
        if self._key is None:
            self._key = load_api_key(self.config.api_key_file)
        return self._key

    def preflight(self):
        if self._transport is None:
            if not self.config.base_url.startswith(("http://", "https://")):
                raise ModelError("Use an HTTP(S) endpoint. Offline demos support only the scripted run.")
            self.key()

    def _send(self, payload: dict, timeout: float) -> dict:
        if self._transport is not None:
            return self._transport(payload)
        url = self.config.base_url.rstrip("/") + "/chat/completions"
        request = urllib.request.Request(
            url, data=json.dumps(payload).encode("utf-8"), method="POST",
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + self.key()})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    def call(self, messages: list[dict], *, max_tokens: int | None = None, retries: int = 5,
             deadline: float | None = None, timeout_s: float | None = None) -> tuple[str, dict]:
        """One chat completion. Rate limits and server faults are waited out for up to three minutes
        in total: a rollout that dies at step two of a long task is worth more than a fast failure.
        `timeout_s` caps what one attempt may take and `deadline` (a monotonic time) bounds them all:
        an endpoint that stops answering must not hold the rollout past the time its caller has left."""
        payload = {"model": self.config.model, "messages": messages,
                   "thinking": {"type": self.config.thinking}, "temperature": self.config.temperature,
                   "max_tokens": max_tokens or self.config.max_tokens}
        last = ModelError("no completion attempts")
        for attempt in range(retries + 1):
            left = None if deadline is None else deadline - time.monotonic()
            if left is not None and left <= 0:
                raise ModelError("time budget reached while waiting for the model")
            try:
                data = self._send(payload, min(x for x in (self.config.timeout_s, timeout_s, left) if x is not None))
                content = (data["choices"][0]["message"].get("content") or "").strip()
                if not content:
                    raise ModelError("empty content in model reply")
                usage = data.get("usage") or {}
                return content, {"calls": 1, "input_tokens": usage.get("prompt_tokens") or 0,
                                 "output_tokens": usage.get("completion_tokens") or 0}
            except urllib.error.HTTPError as error:
                last = ModelError(f"HTTP {error.code}")
                if error.code not in (429, 500, 502, 503, 504):
                    raise last from error
            except (urllib.error.URLError, OSError, ValueError, KeyError, IndexError) as error:
                last = ModelError(f"{type(error).__name__}: {error}")
            except ModelError as error:
                last = error
            if attempt < retries:
                pause = min(90, 6 * 2 ** attempt)
                time.sleep(pause if left is None else min(pause, max(0.0, left)))
        raise last
