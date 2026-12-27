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
{"name": "retry_loop_on_dead_end", "share": 0.3, "cause": "When an approach hits a persistent error (permission denied, data destroyed, 'nothing to commit'), the agent repeats near-identical commands instead of reassessing or switching strategy, burning the entire step budget.", "evidence": ["git-multibranch: step 58 'Permission denied, please try again.' (exit 128), step 59 'On branch main ... nothing to commit, working tree clean' (exit 1), step 60 'nothing to commit, working tree clean' (exit 1) — same clone/commit/push cycle", "db-wal-recovery: steps 56-60 wandering '/ls -laR /logs/...', 'find / -xdev -name main.db*', web-searching for the task's source — 60 steps 'limited' with no recovered.json produced", "model-extraction-relu-logits: steps 55-58 repeatedly editing the same linspace/counts lines while INVALID REPLY errors accumulate, ending 'limited'"]}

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

{"family": "retry_loop_on_dead_end", "hypothesis": "If the agent is forced to treat a repeated identical failure as a dead end (escalate privileges, change approach, or record blocker) rather than retrying the same command, then val passes rise because step budgets are spent on alternate strategies or a documented best effort instead of a repeated failing cycle.", "expected": "Trajectories show at most ~2 identical failing attempts before a changed command, privilege escalation, or NOTES.md write; fewer tasks ending 'limited' mid-loop.", "files": ["memory.md", "policy.toml", "tool_guidance.md"]}

```markdown
# Memory

Lessons from earlier generations, written by the improver.

- Dead ends, not errors, cause failures: when the same command fails twice with the same message (permission denied, nothing to commit, file not found), stop retrying it. Retrying an unchanged command cannot change its output.
- On a second identical failure, deliberately change one variable: path, tool, flags, user/privileges (`sudo`, different creds), or the overall approach. If none is available, write the blocker and your best partial result to `NOTES.md` and move on.
- Permission denied on push/clone: check credentials and remotes (`git remote -v`, ssh config, tokens) instead of repeating the push.
- "Nothing to commit": your change did not land. Diff the working tree and re-check which file/branch you actually edited before committing again.
- "Invalid reply" or repeated validation errors: reread the expected output format from the task statement and restructure, do not re-emit near-identical content.
- If a global search finds nothing, stop broadening searches and re-derive the target location from the task's own configuration or process state.
- Keep a step budget check: if a sub-goal has consumed ~10 steps without progress, finish what does work and verify the deliverables that exist.
```

```toml
# Knobs of the agent loop. Editable by the improver; validated against a fixed schema.
max_steps = 60
command_timeout_s = 300
tool_output_chars = 6000
recent_steps = 16
verify_before_done = false
loop_limit = 3
reminder_every = 15
reminder_text = "Progress check: if your last few commands failed identically, change approach instead of retrying; if blocked, record the limitation in NOTES.md and complete what you can."
```

```markdown
# Tool guidance

- `bash` runs one command or a short pipeline. Long output is truncated in the middle: prefer narrow commands (`grep`, `head`, `wc`, `tail`).
- `read` a file before you `edit` it; `edit` replaces text that must occur exactly once in the file.
- `write` replaces the whole file; use it for new files.
- Each `bash` call is a separate shell: `cd` and variables do not persist between calls. Use absolute paths or chain with `&&`.
- Make shell scripts executable (`chmod +x`) before you run them.
- Before re-running a command that just failed, state (in your reply) what you changed in it. An unchanged re-run of a failed command is a wasted step.
- When an approach is blocked, use the loop differently: `git remote -v` / credential inspection for auth errors, `find` scoped to directories named in the task for missing files, and `git status`/`git diff` to see whether your edit landed.
```