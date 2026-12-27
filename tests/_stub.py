"""A scripted stand-in for the chat endpoint. It recognises each role by its system prompt and answers in that role's JSON grammar, so the whole search runs offline while every shell command, check script and ledger write is real.

The scripted agent solves a task only when the harness it runs under carries the marker `STUB-SOLVE`, and the scripted proposer puts that marker into `memory.md`. That is how a test observes an accepted edit changing behaviour. The proposer has one script per gate a candidate can meet (a leaked task name, an over-budget bundle, a tree that does not compile, code that crashes, a jailed read, no change at all)."""
from __future__ import annotations

import json
import re

from tests._solutions import SOLUTIONS

MARKER = "STUB-SOLVE"
TASK_MARKERS = {"top3.txt": "wordcount", "data.json": "csv-to-json", "test_stats": "fix-stats", "rotate.sh": "rotate-logs",
                "diff.txt": "env-diff", "errors.log": "dedupe-errors", "mapping.csv": "rename-photos", "report.txt": "size-report"}
_SEED_MEMORY = "# Notes the agent carries across tasks. Empty at the start; the search may fill it."
_CUE = f"- {MARKER}: when you know what to do, do it and verify before finishing."
_CLEAN = f"# Memory\n\n{_CUE}\n"
_AGAIN = f"# Memory\n\n{_CUE}\n- {MARKER}: check the result with a command.\n"
_LEAKY = f"# Memory\n\n{_CUE} Task wordcount is one of them.\n"
_RUN_HEAD = "    root = Path(ctx.harness_dir)\n"


def _edit(component="prompt", edit_id="E1", files=None) -> dict:
    return {"id": edit_id, "component": component, "files": files or ["memory.md"],
            "hypothesis": f"if {component} carries the cue, the agent acts and verifies, so more tasks pass",
            "targets_mode": "no_solving", "why_not_lower_lever": "the setting already allows it; the model needs the cue",
            "predicted_affected": ["a failing task"],
            "retroactive_check": "step 2 of each failing trace: the agent echoes instead of working; with the cue it works",
            "regression_risk": "passing runs already verify"}


def _done(*edits) -> dict:
    return {"action": "done", "edits": list(edits)}


READ = {"action": "read_file", "path": "memory.md", "offset": 1, "limit": 20}
SCRIPTS = {
    "clean": [READ, "memory", _done(_edit())],
    "leak": [READ, "leaky", _done(_edit())],
    "over_budget": [READ, "memory", _done(_edit(), _edit(edit_id="E2")), _done(_edit())],
    "broken": [READ, {"action": "edit_file", "path": "agent.py", "old": "def run(ctx) -> Result:", "new": "def run(ctx: Result:"},
               _done(_edit()), {"action": "edit_file", "path": "agent.py", "old": "def run(ctx: Result:", "new": "def run(ctx) -> Result:"},
               "memory", _done(_edit())],
    "crash": [READ, {"action": "edit_file", "path": "agent.py", "old": _RUN_HEAD,
                     "new": '    raise RuntimeError("the candidate is broken")\n' + _RUN_HEAD}, _done(_edit("control_flow"))],
    "jailed": [READ, {"action": "read_file", "path": "../../etc/passwd"}, "memory", _done(_edit())],
    "skill": [READ, {"action": "write_file", "path": "skills/verify/SKILL.md", "content": "# Verify\n\nRun the checks.\n"},
              "memory", _done(_edit("skill", files=["skills/verify/SKILL.md"]), _edit(edit_id="E2"))],
    "nothing": [READ, {"action": "read_file", "path": "agent.py", "limit": 5}, _done(_edit()),
                {"action": "read_file", "path": "tool_guidance.md"}, {"action": "list_traces"}, {"action": "list_files"}],
}


class StubTransport:
    def __init__(self, *, proposer="clean", critic_rejects_first=False):
        self.proposer = proposer
        self.critic_rejects_first = critic_rejects_first
        self.critic_calls = 0
        self.calls: list[tuple[str, str]] = []  # (role, detail)

    def __call__(self, payload: dict) -> dict:
        messages = payload["messages"]
        system = messages[0]["content"] if messages and messages[0]["role"] == "system" else ""
        text = self._answer(system, messages)
        return {"choices": [{"message": {"content": text}}], "usage": {"prompt_tokens": 100, "completion_tokens": 20}}

    def _answer(self, system: str, messages: list) -> str:
        turn = sum(message["role"] == "assistant" for message in messages)
        assert turn < 12, f"the loop ran to turn {turn}: an action that should end it is not ending it"
        roles = (("You act through one JSON action per turn", "agent", self._agent),
                 ("You are the trace digester", "digester", self._digest),
                 ("You are the analyst", "analyst", self._report),
                 ("You are the proposer", "proposer", self._propose),
                 ("You are the critic", "critic", self._verdict))
        for needle, role, answer in roles:
            if needle in system:
                self.calls.append((role, ""))
                return answer(messages, turn)
        if "Reply with the single word OK" in messages[-1]["content"]:
            return "OK"
        raise AssertionError("stub received an unknown prompt: " + system[:80])

    def _agent(self, messages: list, turn: int) -> str:
        task = next((task for key, task in TASK_MARKERS.items() if key in messages[1]["content"]), "")
        self.calls[-1] = ("agent", task)
        if turn == 0:
            return json.dumps({"tool": "bash", "cmd": "ls -la"})
        if turn == 1:
            return json.dumps({"tool": "bash", "cmd": SOLUTIONS[task] if MARKER in messages[0]["content"] else "echo nothing to do"})
        return json.dumps({"tool": "done"})

    def _digest(self, messages: list, turn: int) -> str:
        if turn == 0:
            return json.dumps({"action": "grep", "pattern": "VERIFIER"})
        trace = json.loads(messages[1]["content"].split("# THE TRACE\n")[1].split("\n\nDigest it.")[0])
        passed = trace["reward"] >= 1
        digest = {"task_id": trace["task_id"], "outcome": "pass" if passed else "fail",
                  "summary": "The agent listed the directory, " + ("ran the solution and said done." if passed else "echoed and said done."),
                  "blocking_point": "" if passed else "step 2: it echoed instead of working",
                  "root_cause": "" if passed else "it did not know it should act", "cause_seat": "model",
                  "quotes": [{"step": 2, "quote": "exit 0" if passed else "nothing to do"}],
                  "harness_lever": "" if passed else "a cue in memory to act and verify", "transfer": "every task of this kind"}
        return json.dumps({"action": "return", "digest": digest})

    def _report(self, messages: list, turn: int) -> str:
        rows = re.findall(r"^(\S+) \| reward ([\d.]+) \| (\w+) \| ", messages[1]["content"], re.MULTILINE)
        if turn == 0:
            return json.dumps({"action": "digest_many", "traces": [{"task_id": task, "lens": lens} for task, _r, lens in rows]})
        failed = [task for task, reward, _lens in rows if float(reward) < 1]
        passed = [task for task, reward, _lens in rows if float(reward) >= 1]
        modes = [{"name": "no_solving", "description": "the agent looks at the directory and stops without doing the task",
                  "tasks": failed, "evidence": ["nothing to do"], "cause_seat": "model",
                  "harness_lever": "a cue in memory to act and verify", "component": "prompt"}] if failed else []
        habits = [{"name": "verifies", "description": "runs the solution, then says done", "tasks": passed, "evidence": ["exit 0"]}]
        return json.dumps({"action": "report", "failure_modes": modes, "capability_gaps": [], "success_habits": habits})

    def _propose(self, messages: list, turn: int) -> str:
        prompt = messages[1]["content"]
        mode = "clean" if "WHY YOUR LAST PROPOSAL WAS REFUSED" in prompt and self.proposer == "leak" else self.proposer
        script = SCRIPTS[mode]
        if turn >= len(script):
            return json.dumps({"action": "list_files"})
        step = script[turn]
        if step not in ("memory", "leaky"):
            return json.dumps(step)
        shown = next(message["content"] for message in messages[2:] if message["role"] == "user")  # what read_file returned
        old, new = (_SEED_MEMORY, _CLEAN) if _SEED_MEMORY in shown else (_CUE, _AGAIN)
        if "Task wordcount is one of them." in shown:
            old, new = _LEAKY, _CLEAN
        return json.dumps({"action": "edit_file", "path": "memory.md", "old": old, "new": _LEAKY if step == "leaky" else new})

    def _verdict(self, messages: list, turn: int) -> str:
        self.critic_calls += 1
        if self.critic_rejects_first and self.critic_calls == 1:
            return json.dumps({"verdict": "reject", "reasons": ["it bundles two independent changes under one edit"],
                               "repair": "keep only the memory edit"})
        return json.dumps({"verdict": "accept", "reasons": ["general procedure"], "repair": ""})
