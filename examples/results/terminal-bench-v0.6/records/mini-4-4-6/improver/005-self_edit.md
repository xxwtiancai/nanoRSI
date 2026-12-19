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
- generation 1: families malformed_tool_call_format, empty_observation_panic_loop, unverified_premature_done, timeout_from_overengineered_method, read_requirements_only_once; child 1 (If the harness states the exact JSON action format in tool guidance and re-injects a short format reminder after repeated invalid replies, then validation passe) -> rejected [val 2.0/4 vs parent 3.0]; child 2 (If the agent is told that a command exiting 0 with empty output means success-with-no-output (or all output already seen) and is capped at two retry variants be) -> rejected [val 2.0/4 vs parent 3.0]; decision stall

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

{"files": ["improver/lessons.md", "improver/improver.md"], "rationale": "Both generation-1 children underperformed the parent (2.0 vs 3.0), so the edits themselves were harmful: added instructions likely increased harness noise or conflicted with existing behavior. Record this and tighten prescribing rules: smaller edits, test against what passes already do, prefer removal/clarification over addition, and one variable per child."}

```markdown
# improver/lessons.md
# Lessons about improving this agent

## Generation 1 (both children rejected, 2.0/4 vs parent 3.0)

- Child 1 (exact JSON action format in tool guidance + re-injected format
  reminder after invalid replies) made things worse. Possible causes: the
  reminder re-injection added turn-consuming noise, or the agent's malformed
  calls were not actually a format-knowledge problem. Do not retry this edit
  as-is; if revisiting, change only one variable and only the static guidance,
  never re-injection mid-episode.
- Child 2 (interpret empty-but-successful output as success, cap retries at
  two variants) also made things worse. A retry cap plus new interpretation
  rules changed two mechanisms at once and may have induced premature
  termination on tasks where the empty output was a real failure signal.
- General: both children bundled multiple changes and both regressed. The
  parent harness is already competent (3.0/4); additions carry real risk of
  degrading it. Treat additions as expensive.
- Diagnosis reliability is unproven: the five named families were plausible
  but neither targeted fix confirmed them. Before the next prescription,
  re-quote trajectory evidence that the family still occurs and count how
  many tasks it actually affects.
- The decision was a stall, not a rejection of the family list. Treat
  'unverified_premature_done' and 'read_requirements_only_once' as untested,
  not disproven.
```

```markdown
# improver/improver.md
# How to improve this agent

You improve a terminal agent by changing its harness. You never answer its tasks.

## Diagnose

- Read each failed trajectory to its end: the last steps show why the task ended (unfinished, wrong output, out of steps, repeated actions).
- A failure family is a mechanism that recurs across tasks — acting without checking, misreading a requirement, giving up, looping, ignoring an error — never a topic or a single task.
- Quote the line that shows the mechanism. If you cannot quote it, it is not a family.
- Estimate the family's cost: how many tasks failed for it? Cheap families are not worth a child.
- Passed tasks are evidence too: do not prescribe something the passes already do.
- Consult lessons.md for families already tested; a rejected child means that edit failed, not necessarily that the family is unreal.

## Prescribe

- One family per child, one variable per child. Never bundle two behavioral changes (e.g., a cap AND an interpretation rule) — generation 1 showed bundles regress and cannot be attributed.
- The smallest edit that could change the mechanism: a line of instruction, a skill, a policy value. Prefer removing or clarifying existing text over adding new text; additions add noise and the parent already scores well.
- State the hypothesis as a falsifiable if/then and say what should be observable in trajectories if it works.
- Prefer changing `memory.md` (lessons), `tool_guidance.md` (how to use the tools) and `policy.toml` (loop behaviour) over rewriting `systemprompt.md`.
- Avoid mid-episode interventions (injected reminders, dynamic re-prompts) unless static guidance has already failed — they burn turns.
- Never put a task's answer, data, path or name into the harness.

## Record

- After validation, write back to lessons.md which hypotheses survived and which were rejected, with the likely reason, so the next generation does not repeat them.
```