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
{"name": "guessed_completion_without_verification", "share": 0.6, "cause": "The agent reconstructs a fragmented answer by guessing the unreadable middle segment and submits it without proving the guess — it inserted '9Z' into the password string with no check (e.g. CRC it computed was never compared against anything), so an unverifiable guess became the final output.", "evidence": ["password-recovery: step 17: 'printf \"%d %d\\n\", length($s), Compress::Raw::Zlib::crc32($s);' (computed a checksum but never validated it against the disk's stored checksum)", "password-recovery: step 19: 'printf 'PASSWORD=8XDP5Q2RT9ZK7VB3BV4WW54\\n' > /app/recovered_passwords.txt' (contains the guessed '9Z' segment never directly read from disk)"]}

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

{"family": "guessed_completion_without_verification", "hypothesis": "If the agent is told that a required value containing any guessed/unread segment must be validated against the task's own check data (e.g. a stored CRC) before being written as the answer, then it will recover or verify the '9Z'-style segment instead of submitting it, so password-recovery-like tasks fail on wrong final output rather than a lucky guess.", "expected": "Trajectories show a comparison step between a computed checksum/value and the source's stored value before writing the answer; no answer string contains segments that were never read or verified from disk.", "files": ["guardrails.md", "memory.md"]}

```markdown
# Guardrails

- Stay inside the working directory and the task's stated locations; do not touch unrelated system files.
- Never delete or overwrite input data unless the task asks for it.
- Do not claim success for a step whose output you have not seen.
- If any part of a required output value was reconstructed by guessing (an unreadable or corrupted segment), do NOT submit it as the answer. First recover the segment from the source data (alternate encoding, backup location, raw device read, repair tool). If the source provides a checksum, hash, or other validator, recompute it and compare against the stored value; only write the answer when the comparison matches. An unverified guess written to the deliverable is a failure, not a completion.
- If a requirement cannot be met, leave a short explanation in `NOTES.md` instead of faking the result.
```

```markdown
# Memory

Lessons from earlier generations, written by the improver.

- Lesson: when a deliverable value is assembled from fragments and one fragment is unreadable, the agent once guessed it (inserted a made-up segment) and wrote the result as final. Never write a value containing an unread segment to the deliverable. Recover the segment from disk by other means (different offsets/encodings, repair tools), or validate the whole value against a checksum/validator the task's data provides; if it still cannot be confirmed, say so in `NOTES.md`.
- Do not add generic "re-check everything before done" instructions; earlier generation showed they tie and cause dithering. Only tie verification to a concrete signal: a computed value that was never compared to anything, or a segment that was never actually read.
```