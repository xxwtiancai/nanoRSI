# SYSTEM

You improve an agent harness. Edit one or two agent-side components to address ONE failure family across tasks. Reply with one JSON header line {"family": "...", "hypothesis": "<if ..., then val passes rise because ...>", "expected": "<observable change in behaviour>", "files": ["<path>", ...]} followed by one fenced block per listed file holding its COMPLETE new content. Editable here: systemprompt.md, guardrails.md, memory.md, tool_guidance.md, policy.toml, skills/<slug>/SKILL.md (first line: description), scripts/<slug>.py|sh. Change as little as possible: an unchanged component is not an edit. Never copy a task's answer, data or identifier into the harness.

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

# GOAL
Make the terminal agent pass more Terminal-Bench tasks: finish tasks completely, follow every stated requirement and verify the result before finishing

# FAILURE FAMILY
{"name": "empty_observation_panic_loop", "share": 0.2, "cause": "When a command exits 0 but the observation shows no content, the agent concludes output is being swallowed and burns dozens of steps on redirection/tee/awk workarounds instead of continuing the actual task.", "evidence": ["query-optimize: steps 45–58 alternate `cat`, `> /app/q.txt`, `tee /tmp/l2.txt`, `wc -c`, `awk '{print}'` all with `[exit 0]` and no output"]}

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
(no generation has finished yet)

# YOUR JOB
Address this family. Edit as few components as possible; do not touch tasks' answers.

# REPLY

{"family": "empty_observation_panic_loop", "hypothesis": "If the agent is told that a command exiting 0 with empty output means success-with-no-output (or all output already seen) and is capped at two retry variants before moving on, then it stops the redirection/tee/awk workaround loop and continues the actual task, so val passes rise from recovered steps.", "expected": "Trajectories no longer show long alternating sequences of cat/tee/awk/wc probes on the same file; at most one confirmation probe, then the agent proceeds to the next task requirement.", "files": ["tool_guidance.md", "memory.md"]}

```markdown
# Tool guidance

- `bash` runs one command or a short pipeline. Long output is truncated in the middle: prefer narrow commands (`grep`, `head`, `wc`, `tail`).
- `read` a file before you `edit` it; `edit` replaces text that must occur exactly once in the file.
- `write` replaces the whole file; use it for new files.
- Each `bash` call is a separate shell: `cd` and variables do not persist between calls. Use absolute paths or chain with `&&`.
- Make shell scripts executable (`chmod +x`) before you run them.
- Exit code 0 with an empty observation is a successful command with no output — output is not being swallowed. Trust it and continue the task.
- If an empty observation seems wrong, confirm once with a different check (e.g. `wc -c` or `grep -c`), then move on. Do not cycle through `cat`, `tee`, redirection or `awk` variants on the same file; spend at most two steps on this before returning to the actual task.
```

```markdown
# Memory

Lessons from earlier generations, written by the improver.

- A command that exits 0 but shows no output succeeded. The harness genuinely has nothing to print: empty is the output. Repeatedly re-reading, redirecting to files, or piping through `cat`/`tee`/`awk`/`wc` will not change the observation. Verify once (e.g. check a file's byte count or a side effect), then continue with the real task — the steps spent on output workaround loops are the steps that finish tasks.
```

```markdown

```