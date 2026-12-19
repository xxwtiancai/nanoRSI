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
- generation 2: families non_json_action_replies, step_budget_wasted_on_reference_runs, finish_on_partial_spec, retry_loop_instead_of_alternate_path; child 1 (If the agent is told (in its system prompt, reinforced by a periodic loop reminder) that every reply must be exactly one JSON action line and that any prose, ma) -> rejected [val 2.0/4 vs parent 2.0]; child 2 (If the agent is told to never launch the known-slow original workload as a full run near the end of the budget, but instead budget-check, sample, or estimate it) -> rejected [val 3.0/5 vs parent 3.0]; improver rewrote itself; decision stall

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

# REPLY, INVALID (bad JSON header: Expecting ':' delimiter: line 1 column 73 (char 72))

{"files": ["improver/lessons.md", "improver/improver.md"], "rationale " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " "......": " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " " "......"}

# REPLY

{"files": ["improver/lessons.md", "improver/improver.md"], "rationale": "Evidence: targeted, small, tool-level edits (timeout/backgrounding in tool_guidance) got adopted and raised scores; prompt-reminder and budget-policy edits got rejected or stalled. Record that: keep edits minimal and placed in tool_guidance/memory, avoid multi-surface prompt rewrites, and guard output format (my own gen-1 child failed on invalid edit format), so I add an output contract to my own instructions."}

```markdown
# improver/lessons.md
# Lessons about improving this agent

## What worked
- Small, tool-level edits beat prompt rewrites. The adopted change (wrap long
  commands in `timeout`, background servers/builds with output files) lived in
  tool guidance and doubled validation score (4.0 vs 2.0).
- Prescriptions tied to one concrete mechanism (command blocking ends the run)
  are the kind that validate.

## What did not work
- JSON-action-format instruction via system prompt + periodic reminder:
  rejected (2.0/4 vs parent 2.0). Multi-surface, prompt-first edits that try
  to force reply format at every turn add noise, not accuracy.
- Budget-policy instruction about avoiding slow full runs: no gain (3.0/5 vs
  parent 3.0). Generic budget advice the agent cannot act on locally does not
  change trajectories.
- Generation 1 child was invalid: it did not list 1-2 editable files each with
  full fenced content. Format errors waste a whole generation.

## Implications for prescribing
- Prefer the smallest single-file edit: one instruction in `tool_guidance.md`
  or `memory.md`, or one policy value. Avoid editing `systemprompt.md` unless
  no other surface can express the fix.
- Do not prescribe global vigilance ("always check the budget", "always reply
  exactly JSON"); prescribe a specific behavior at a specific decision point
  (before launching a command, before ending the task).
- If a family already has an adopted fix, do not re-prescribe it; look for the
  next unaddressed mechanism (e.g. checking the deliverable before ending).
- My own output must be exactly: one JSON header line, then 1-2 fenced blocks
  containing complete file contents. No extra prose, no malformed JSON.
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

## Prescribe

- One family per child, and the smallest edit that could change the mechanism: a line of instruction, a skill, a policy value.
- State the hypothesis as a falsifiable if/then and say what should be observable in trajectories if it works.
- Target `tool_guidance.md` or `memory.md` first; `policy.toml` for loop behaviour; `systemprompt.md` only when nothing else can express the fix — evidence shows prompt-first multi-surface edits get rejected.
- Prescribe specific behavior at a specific decision point, not global vigilance or generic budget advice (both tested, both failed).
- Before submitting, check `lessons.md` for already-adopted or already-rejected hypotheses; do not repeat either.

## Output contract (your own reply)

- Exactly one JSON header line: an object with `files` (1-2 editable filenames) and a `rationale` string. It must parse as JSON.
- Then exactly one fenced block per listed file, containing the file's COMPLETE new content, in the order listed.
- No extra prose before, between, or after. A malformed header wastes a generation.
```