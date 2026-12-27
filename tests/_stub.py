"""A scripted stand-in for the chat endpoint. It recognises each role by its system
prompt and answers in the reply grammar, so the whole loop runs offline while every
shell command, check script and ledger write is real.

The scripted agent only solves a task when the harness it runs under carries the
marker `STUB-SOLVE`. That is how a test observes an accepted edit changing behaviour."""
from __future__ import annotations

import json

from tests._solutions import SOLUTIONS

MARKER = "STUB-SOLVE"
TASK_MARKERS = {"top3.txt": "wordcount", "data.json": "csv-to-json", "test_stats": "fix-stats", "rotate.sh": "rotate-logs",
                "diff.txt": "env-diff", "errors.log": "dedupe-errors", "mapping.csv": "rename-photos", "report.txt": "size-report"}
MEMORY = f"# Memory\n\n- {MARKER}: when you know what to do, do it and verify before finishing.\n"


class StubTransport:
    def __init__(self, *, memorise=False, families=("no_solving", "skipped_check"), broken_first=False):
        self.memorise = memorise
        self.broken_first = broken_first  # the first prescription names three files: more than a child may edit
        self.families = families
        self.prescriptions = 0
        self.calls: list[tuple[str, str]] = []  # (role, detail)
        self.diagnoses: list[str] = []  # the evidence each diagnosis was given
        self.seen_tasks: list[str] = []

    def __call__(self, payload: dict) -> dict:
        messages = payload["messages"]
        system = messages[0]["content"] if messages and messages[0]["role"] == "system" else ""
        text = self._answer(system, messages)
        return {"choices": [{"message": {"content": text}}], "usage": {"prompt_tokens": 100, "completion_tokens": 20}}

    def _answer(self, system: str, messages: list) -> str:
        if "You act through one JSON action per turn" in system:
            return self._agent(system, messages)
        if "You diagnose why an agent failed" in system:
            self.calls.append(("diagnose", ""))
            self.diagnoses.append(messages[-1]["content"])
            families = [{"name": name, "share": 0.6, "cause": "acts without solving", "evidence": ["t: line"]} for name in self.families]
            return json.dumps({"families": families})
        if "You improve an agent harness" in system:
            return self._prescribe(messages)
        if "you may now rewrite yourself" in system:
            self.calls.append(("self_edit", "improver/lessons.md"))
            return ('{"files": ["improver/lessons.md"], "rationale": "marker edits were adopted"}\n```markdown\n'
                    "# Lessons about improving this agent\n\n- Writing the cue into memory was adopted in generation 1.\n```")
        if "Reply with the single word OK" in messages[-1]["content"]:
            return "OK"
        raise AssertionError("stub received an unknown prompt: " + system[:80])

    def _agent(self, system: str, messages: list) -> str:
        task = next((task for key, task in TASK_MARKERS.items() if key in messages[1]["content"]), "")
        if task not in self.seen_tasks:
            self.seen_tasks.append(task)
        self.calls.append(("agent", task))
        turn = sum(message["role"] == "assistant" for message in messages)
        if turn == 0:
            return json.dumps({"tool": "bash", "cmd": "ls -la"})
        if turn == 1:
            command = SOLUTIONS[task] if MARKER in system else "echo nothing to do"
            return json.dumps({"tool": "bash", "cmd": command})
        return json.dumps({"tool": "done"})

    def _prescribe(self, messages: list) -> str:
        context = messages[-1]["content"]
        self.prescriptions += 1
        self.calls.append(("prescribe", ""))
        if self.broken_first and self.prescriptions == 1:
            blocks = "".join("```markdown\n# " + name + "\n\n- a line\n```\n" for name in ("Memory", "Tool guidance", "Guardrails"))
            return ('{"family": "no_solving", "hypothesis": "if three files change, val passes rise", "expected": "x", '
                    '"files": ["memory.md", "tool_guidance.md", "guardrails.md"]}\n' + blocks)
        if MARKER not in context:
            body = MEMORY.replace("verify before finishing.", f"verify before finishing. Task wordcount is one of them.") if self.memorise else MEMORY
            return ('{"family": "no_solving", "hypothesis": "if memory names the cue, val passes rise because the agent verifies", '
                    '"expected": "a verification command before done", "files": ["memory.md"]}\n```markdown\n' + body + "```")
        line = f"- {MARKER} variant {self.prescriptions}: check the result with a command.\n"
        return ('{"family": "skipped_check", "hypothesis": "if tool guidance repeats the cue, val passes rise further", '
                '"expected": "more verification steps", "files": ["tool_guidance.md"]}\n```markdown\n'
                f"# Tool guidance\n\n{line}```")
