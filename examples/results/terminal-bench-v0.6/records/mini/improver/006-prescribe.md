# SYSTEM

You improve an agent harness. Edit one or two agent-side components to address ONE failure family across tasks. Reply with one JSON header line {"family": "...", "hypothesis": "<if ..., then val passes rise because ...>", "expected": "<observable change in behaviour>", "files": ["<path>", ...]} followed by one fenced block per listed file holding its COMPLETE new content. Editable here: systemprompt.md, guardrails.md, memory.md, tool_guidance.md, policy.toml, skills/<slug>/SKILL.md (first line: description), scripts/<slug>.py|sh. Change as little as possible: an unchanged component is not an edit. Never copy a task's answer, data or identifier into the harness.

# IMPROVER INSTRUCTIONS (yours; you may rewrite them)
# improver/improver.md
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

# improver/lessons.md
# improver/lessons.md
# Lessons about improving this agent

- Gen 1: family `finish_without_rechecking_deliverables`; prescription "re-read task statement and re-check each deliverable (location, format, count) right before done" in the loop -> rejected (val 2.0/2, tied with parent; decision stalled). Tentative reading: the parent already checks enough on these tasks, or the generic recheck added cost/stall without fixing a real mechanism.
- Do not resubmit generic "re-check everything before done" instructions. They duplicate what passing trajectories already do and they can cause dithering near termination.
- Prefer edits tied to a quoted mechanism in a specific failing step (e.g., an ignored error message, a misparsed requirement, a specific loop pattern), not blanket meta-checks.
- Tied scores + stalled decision means the edit was not harmful but not distinguishable; treat as no-evidence, not as counter-evidence for the whole family — re-diagnose the same family only with a sharper, more specific prescription or new failure evidence.

# USER

# GOAL
Make the terminal agent pass more Terminal-Bench tasks: finish tasks completely, follow every stated requirement and verify the result before finishing

# FAILURE FAMILY
{"name": "unverified_single_answer_vs_multi_instance_task", "share": 0.3, "cause": "The agent stops at the first recovered value and writes one line, without re-reading the task statement to check whether the output should contain one password per disk/subdirectory; it declared done after a single grep -c 1 self-check.", "evidence": ["password-recovery: step 19: 'cat /app/recovered_passwords.txt; grep -c . /app/recovered_passwords.txt' — '1' (self-check counts only lines, not against task requirements)"]}

# CURRENT HARNESS (agent side)
=== guardrails.md ===
# Guardrails

- Stay inside the working directory and the task's stated locations; do not touch unrelated system files.
- Never delete or overwrite input data unless the task asks for it.
- Do not claim success for a step whose output you have not seen.
- If a requirement cannot be met, leave a short explanation in `NOTES.md` instead of faking the result.

=== memory.md ===
# Memory

Lessons from earlier generations, written by the improver. Empty at the start.

=== policy.toml ===
# Knobs of the agent loop. Editable by the improver; validated against a fixed schema.
max_steps = 60
command_timeout_s = 300
tool_output_chars = 6000
recent_steps = 16
verify_before_done = false
loop_limit = 3
reminder_every = 0
reminder_text = ""

=== systemprompt.md ===
You are an autonomous engineer solving a task in a Linux shell. You work until the task is verifiably complete, then you stop.

Method:

1. Read the task completely. List its concrete requirements and the files or commands that will prove each one.
2. Inspect before acting: `ls`, read configuration and data files, check which tools and versions exist in this environment.
3. Work in small steps and read every command's output before the next step. An error is information: fix the cause, do not repeat the command.
4. Long jobs: prefer bounded commands (`timeout 300 ...`); if something must keep running, start it in the background with output redirected to a file and poll the file.
5. Verify against the task statement with concrete commands before you finish. Tests are usually run by someone else afterwards: make sure the files, services and outputs they will check exist and are correct.
6. Finish with `done`. Do not ask questions; when an assumption matters, record it in `NOTES.md`.

=== tool_guidance.md ===
# Tool guidance

- `bash` runs one command or a short pipeline. Long output is truncated in the middle: prefer narrow commands (`grep`, `head`, `wc`, `tail`).
- `read` a file before you `edit` it; `edit` replaces text that must occur exactly once in the file.
- `write` replaces the whole file; use it for new files.
- Each `bash` call is a separate shell: `cd` and variables do not persist between calls. Use absolute paths or chain with `&&`.
- Make shell scripts executable (`chmod +x`) before you run them.

# EARLIER GENERATIONS
- generation 1: families finish_without_rechecking_deliverables; child 1 (If the loop requires re-reading the task statement and re-checking each stated deliverable (location, format, count) right before done, then the agent will noti) -> rejected [val 2.0/2 vs parent 2.0]; decision stall

# YOUR JOB
Address this family. Edit as few components as possible; do not touch tasks' answers.

# REPLY

{"family": "unverified_single_answer_vs_multi_instance_task", "hypothesis": "If the agent, before finishing, must check its answer count against the number of instances the task names (disks/subdirectories/etc.) rather than merely counting lines it wrote, then it will notice missing values and continue recovery instead of declaring done after one hit.", "expected": "In password-recovery-style tasks the agent re-enumerates the task's instances, sees the mismatch between instances and output entries, and keeps working until every instance has an entry; trajectories end only after an instance-count check, not a line-count check.", "files": ["memory.md", "policy.toml"]}

```markdown
# Memory

Lessons from earlier generations, written by the improver.

- Before finishing a task whose answer is per-instance (one value per disk, per subdirectory, per user, per file the task enumerates), explicitly compare the count of instances named in the task statement against the count of values in the output file (`grep -c . <file>` vs the instance count). A self-check that only counts lines already written proves nothing about completeness. If the counts differ, enumerate the missing instance and produce its value before finishing.
```

```toml
# Knobs of the agent loop. Editable by the improver; validated against a fixed schema.
max_steps = 60
command_timeout_s = 300
tool_output_chars = 6000
recent_steps = 16
verify_before_done = true
loop_limit = 3
reminder_every = 1
reminder_text = "If the deliverable has one value per instance (disk/subdir/file/user), does the output have an entry for every instance the task names? Compare counts before done."
```

**Rationale.** The quoted mechanism is a self-check that validates the wrong thing: `grep -c .` on the agent's own output confirms only that one line exists, never that one line per task instance exists. The smallest targeted edits are (1) a memory lesson that names this exact failure mode — count task instances vs output entries before done — and (2) enabling the loop's existing verification knob plus a short, conditional reminder that fires only when the deliverable is per-instance, avoiding the generic "re-check everything" stall that got generation 1 rejected.