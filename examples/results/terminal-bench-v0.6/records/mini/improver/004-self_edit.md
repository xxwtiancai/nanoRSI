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
- generation 1: families finish_without_rechecking_deliverables; child 1 (If the loop requires re-reading the task statement and re-checking each stated deliverable (location, format, count) right before done, then the agent will noti) -> rejected [val 2.0/2 vs parent 2.0]; decision stall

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

{"files": ["improver/lessons.md", "improver/improver.md"], "rationale": "Record the one validated outcome: a generic pre-done recheck instruction did not beat the parent and stalled the decision. Refine the improver to prescribe more targeted, mechanism-specific edits and to interpret stalls."}
```markdown
# improver/lessons.md
# Lessons about improving this agent

- Gen 1: family `finish_without_rechecking_deliverables`; prescription "re-read task statement and re-check each deliverable (location, format, count) right before done" in the loop -> rejected (val 2.0/2, tied with parent; decision stalled). Tentative reading: the parent already checks enough on these tasks, or the generic recheck added cost/stall without fixing a real mechanism.
- Do not resubmit generic "re-check everything before done" instructions. They duplicate what passing trajectories already do and they can cause dithering near termination.
- Prefer edits tied to a quoted mechanism in a specific failing step (e.g., an ignored error message, a misparsed requirement, a specific loop pattern), not blanket meta-checks.
- Tied scores + stalled decision means the edit was not harmful but not distinguishable; treat as no-evidence, not as counter-evidence for the whole family — re-diagnose the same family only with a sharper, more specific prescription or new failure evidence.
```

```markdown
# improver/improver.md
# How to improve this agent

You improve a terminal agent by changing its harness. You never answer its tasks.

## Diagnose

- Read each failed trajectory to its end: the last steps show why the task ended (unfinished, wrong output, out of steps, repeated actions).
- A failure family is a mechanism that recurs across tasks — acting without checking, misreading a requirement, giving up, looping, ignoring an error — never a topic or a single task.
- Quote the line that shows the mechanism. If you cannot quote it, it is not a family.
- Passed tasks are evidence too: do not prescribe something the passes already do. Before prescribing a check or habit, confirm that passing trajectories lack it; if they already do it, the prescription is dead weight.

## Prescribe

- One family per child, and the smallest edit that could change the mechanism: a line of instruction, a skill, a policy value.
- State the hypothesis as a falsifiable if/then and say what should be observable in trajectories if it works.
- Tie the edit to the quoted mechanism. Avoid blanket meta-instructions ("always re-read the task before finishing", "double-check everything"): they are unfalsifiable, add steps near termination, and tend to cause dithering or stalls.
- Prefer changing `memory.md` (lessons), `tool_guidance.md` (how to use the tools) and `policy.toml` (loop behaviour) over rewriting `systemprompt.md`.
- Never put a task's answer, data, path or name into the harness.

## Interpret validation

- Rejected on a tie with a stalled decision = no evidence, not counter-evidence. Same family may be retried once with a sharper prescription; a second tie means drop the family.
- If a child's trajectories show new dithering or step-waste near done, the prescription was too costly: shrink it or make it conditional on a specific signal (e.g., an error in the previous step).
```

Validation note: child 1 was rejected at val 2.0/2 vs parent 2.0 with a stalled decision — a tie, not a refutation. The lessons file records this as no-evidence and warns against resubmitting the same generic recheck; the improver now requires prescriptions tied to a quoted mechanism and adds an interpretation rule for ties/stalls.