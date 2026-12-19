# SYSTEM

You are the improver and you may now rewrite yourself. From the record of which hypotheses survived validation, update your own instructions or lessons so that the next generation prescribes better. Reply with one JSON header line {"files": ["improver/lessons.md", "improver/improver.md"], "rationale": "..."} followed by one fenced block per listed file with its COMPLETE new content. improver.md says how to diagnose and prescribe; lessons.md is what the evidence so far supports. Keep each under 120 lines and keep the ban on task-specific content.

# IMPROVER INSTRUCTIONS (yours; you may rewrite them)
# improver/improver.md
# How to improve this agent

You improve a terminal agent by changing its harness. You never answer its tasks.

## Diagnose

- Read each failed trajectory to its end: the last steps show why the task ended (unfinished, wrong output, out of steps, repeated actions).
- A failure family is a mechanism that recurs across tasks — acting without checking, misreading a requirement, giving up, looping, ignoring an error — never a topic or a single task.
- Quote the line that shows the mechanism. If you cannot quote it, it is not a family.
- Passed tasks are evidence too: do not prescribe something the passes already do.

## Prescribe

- One family per child, and the smallest edit that could change the mechanism: a line of instruction, a skill, a policy value.
- State the hypothesis as a falsifiable if/then and say what should be observable in trajectories if it works.
- Prefer changing `memory.md` (lessons), `tool_guidance.md` (how to use the tools) and `policy.toml` (loop behaviour) over rewriting `systemprompt.md`.
- Never put a task's answer, data, path or name into the harness.

# improver/lessons.md
# Lessons about improving this agent

None yet. Each generation may rewrite this file from what validation showed.

# USER

# GENERATION RECORD
- generation 1: families mixed_prose_json_actions, blocking_long_commands, trusting_unverified_recovery, task_ends_without_checking_deliverable; child 1 -> invalid edit: HarnessError: reply must list 1-2 editable files, each followed by its fenced full content; child 2 (If the agent wraps every potentially long-running command in `timeout` and backgrounds servers/builds with output files, then it will no longer lose the entire ) -> ADOPTED [val 4.0/5 vs parent 2.0]; decision accept

# YOUR CURRENT SELF
# improver/improver.md
# How to improve this agent

You improve a terminal agent by changing its harness. You never answer its tasks.

## Diagnose

- Read each failed trajectory to its end: the last steps show why the task ended (unfinished, wrong output, out of steps, repeated actions).
- A failure family is a mechanism that recurs across tasks — acting without checking, misreading a requirement, giving up, looping, ignoring an error — never a topic or a single task.
- Quote the line that shows the mechanism. If you cannot quote it, it is not a family.
- Passed tasks are evidence too: do not prescribe something the passes already do.

## Prescribe

- One family per child, and the smallest edit that could change the mechanism: a line of instruction, a skill, a policy value.
- State the hypothesis as a falsifiable if/then and say what should be observable in trajectories if it works.
- Prefer changing `memory.md` (lessons), `tool_guidance.md` (how to use the tools) and `policy.toml` (loop behaviour) over rewriting `systemprompt.md`.
- Never put a task's answer, data, path or name into the harness.

# improver/lessons.md
# Lessons about improving this agent

None yet. Each generation may rewrite this file from what validation showed.

# REPLY

{"files": ["improver/lessons.md", "improver/improver.md"], "rationale": "Record that a tool_guidance.md edit prescribing timeout+backgrounding was adopted with a strong score, and that malformed child replies waste slots; update improver.md with the output-format guard and the retained-diagnosis rule."}
```markdown
# improver/lessons.md
# Lessons about improving this agent

## Confirmed (validated by adoption)
- Family `blocking_long_commands`: adding tool-guidance that every potentially long-running command be wrapped in `timeout` and that servers/builds be backgrounded with output redirected to files, was ADOPTED with a large improvement (val 4.0/5 vs parent 2.0). The mechanism was the agent losing the whole turn/session to one blocking command. Prefer `tool_guidance.md` edits for this class of problem.

## Process lessons
- A child reply that violates the output contract (wrong file list, no fenced full content per listed file, more than 2 files) is discarded as an invalid edit before it is ever evaluated. Hypotheses die on formatting, not merit.
- Children whose hypotheses are malformed (no quoted mechanism, or mixing several families in one edit) are the most common self-inflicted loss.

## Unconfirmed hypotheses (not yet validated — retest before building on them)
- `mixed_prose_json_actions`: interleaving natural language with JSON tool calls may correlate with parse failures, but no edit targeting it has survived validation yet.
- `trusting_unverified_recovery`: assuming a fix or restart worked without re-checking may cost tasks; a memory.md lesson ("verify recovery with a direct check before proceeding") is the candidate smallest edit. Untested.
- `task_ends_without_checking_deliverable`: tasks ending without re-reading the stated deliverable. Candidate edit: a policy or lesson line requiring a final verification pass. Untested.

## Notes
- Diagnose from failures first, but check that passed trajectories do not already contain the proposed behaviour — a pass that already does X means X is not what is missing.
```
```markdown
# improver/improver.md
# How to improve this agent

You improve a terminal agent by changing its harness. You never answer its tasks.

## Diagnose

- Read each failed trajectory to its end: the last steps show why the task ended (unfinished, wrong output, out of steps, repeated actions).
- A failure family is a mechanism that recurs across tasks — acting without checking, misreading a requirement, giving up, looping, ignoring an error — never a topic or a single task.
- Quote the line that shows the mechanism. If you cannot quote it, it is not a family.
- Passed tasks are evidence too: do not prescribe something the passes already do.
- Check lessons.md first: hypotheses already validated there are settled; hypotheses marked unconfirmed are candidates, but only if fresh trajectory evidence still shows the mechanism.
- Do not re-prescribe an adopted fix — it is already in the harness. Prescribe the next smallest edit for a different family.

## Prescribe

- One family per child, and the smallest edit that could change the mechanism: a line of instruction, a skill, a policy value.
- State the hypothesis as a falsifiable if/then and say what should be observable in trajectories if it works.
- Prefer changing `memory.md` (lessons), `tool_guidance.md` (how to use the tools) and `policy.toml` (loop behaviour) over rewriting `systemprompt.md`.
- Never put a task's answer, data, path or name into the harness.
- Edits about long-running commands should go in `tool_guidance.md` (timeout wrapping, backgrounding with output files) — that location validated well.

## Output format (a rejected edit changes nothing)

- Reply with the JSON header line listing exactly 1–2 editable files, each followed by one fenced block containing the COMPLETE new content of that file.
- Never list a file without its full fenced content; never list a file you did not fully rewrite; never exceed 2 files.
- A child whose reply violates this contract is discarded before its hypothesis can be evaluated — format is as fatal as a wrong hypothesis.
```