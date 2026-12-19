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

# improver/lessons.md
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

# USER

# GOAL
Make the terminal agent pass more Terminal-Bench tasks: finish tasks completely, follow every stated requirement and verify the result before finishing

# FAILURE FAMILY
{"name": "step_budget_wasted_on_reference_runs", "share": 0.2, "cause": "Agent spends its remaining time budget launching or waiting on the known-slow original workload (sleep/poll loops, nohup long timeouts) instead of finishing and verifying its own optimized solution, so the task ends at the time limit with the verifier never completing", "evidence": ["terminal-bench/query-optimize: step 32: 'nohup timeout 1800 sqlite3 oewn.sqlite < my-sql-query.sql > /tmp/orig.txt' while already near budget", "terminal-bench/query-optimize: step 34: 'sleep 60; ps -p ... RUNNING' — final steps are waiting, not delivering"]}

# CURRENT HARNESS (agent side)
=== guardrails.md ===
# Guardrails

- Stay inside the working directory and the task's stated locations; do not touch unrelated system files.
- Never delete or overwrite input data unless the task asks for it.
- Do not claim success for a step whose output you have not seen.
- If a requirement cannot be met, leave a short explanation in `NOTES.md` instead of faking the result.

=== memory.md ===
# Memory

Lessons from earlier generations, written by the improver.

- Tasks have died with zero productive steps because one command blocked in the foreground until the harness's 300-second timeout killed everything. Never let a command run unbounded in the foreground.
  - Wrap anything that could hang or run long in `timeout`: `timeout 60 make`, `timeout 30 curl ...`, `timeout 120 ./run.sh`.
  - Never run a server, watcher, or training job in the foreground. Start it in the background with output to a file and poll: `nohup python srv.py > srv.log 2>&1 & echo $! > srv.pid`, then `sleep 2; tail srv.log` to check it started.
  - When a backgrounded job's log stops growing or it errors, kill it (`kill $(cat srv.pid)`) and diagnose rather than restarting it blindly.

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
- `bash` calls are killed at a hard 300-second timeout, and a blocked command eats the whole wall-clock budget. Assume any command may hang: prefer `timeout 60 <cmd>` (choose the shortest useful bound), and background anything meant to keep running: `nohup <cmd> > run.log 2>&1 & echo $! > run.pid`, then poll with `tail run.log` / `ps -p $(cat run.pid)`.
- `read` a file before you `edit` it; `edit` replaces text that must occur exactly once in the file.
- `write` replaces the whole file; use it for new files.
- Each `bash` call is a separate shell: `cd` and variables do not persist between calls. Use absolute paths or chain with `&&`.
- Make shell scripts executable (`chmod +x`) before you run them.

# EARLIER GENERATIONS
- generation 1: families mixed_prose_json_actions, blocking_long_commands, trusting_unverified_recovery, task_ends_without_checking_deliverable; child 1 -> invalid edit: HarnessError: reply must list 1-2 editable files, each followed by its fenced full content; child 2 (If the agent wraps every potentially long-running command in `timeout` and backgrounds servers/builds with output files, then it will no longer lose the entire ) -> ADOPTED [val 4.0/5 vs parent 2.0]; decision accept

# YOUR JOB
Address this family. Edit as few components as possible; do not touch tasks' answers.

# REPLY

{"family": "step_budget_wasted_on_reference_runs", "hypothesis": "If the agent is told to never launch the known-slow original workload as a full run near the end of the budget, but instead budget-check, sample, or estimate it and spend remaining steps delivering and verifying its own solution, then val passes rise because tasks stop ending at the time limit while the agent sleeps waiting on a baseline run.", "expected": "No late-step 'nohup timeout 1800 ...' of the original workload or long sleep/poll loops; final steps are verification of the deliverable followed by done.", "files": ["memory.md"]}

```markdown
# Memory

Lessons from earlier generations, written by the improver.

- Tasks have died with zero productive steps because one command blocked in the foreground until the harness's 300-second timeout killed everything. Never let a command run unbounded in the foreground.
  - Wrap anything that could hang or run long in `timeout`: `timeout 60 make`, `timeout 30 curl ...`, `timeout 120 ./run.sh`.
  - Never run a server, watcher, or training job in the foreground. Start it in the background with output to a file and poll: `nohup python srv.py > srv.log 2>&1 & echo $! > srv.pid`, then `sleep 2; tail srv.log` to check it started.
  - When a backgrounded job's log stops growing or it errors, kill it (`kill $(cat srv.pid)`) and diagnose rather than restarting it blindly.

- Tasks have also died at the time limit because late steps were spent launching or waiting on the known-slow original/reference workload (a 30-minute baseline run, then sleep/poll loops) instead of finishing the solution. The reference run belongs to the verifier, not to you.
  - Before launching any command, ask how long it can take. If a run is known to take on the order of the whole budget (the original, unoptimized workload), do NOT start it — not even in the background. Full-scale reference timing is not your job.
  - If you must compare against a slow baseline, do it cheaply: run it on a small sample / subset, use `EXPLAIN QUERY PLAN` or equivalent analysis, or estimate — and state the method in `NOTES.md`.
  - Budget your remaining steps: when you are past halfway, stop exploring and spend steps making your own solution's files/outputs exist and be correct, then verify them directly. Never spend the final steps sleeping or polling a long-running process.
```

```toml
# Knobs of the agent loop. Editable by the improver; validated against a fixed schema.
max_steps = 60
command_timeout_s = 300
tool_output_chars = 6000
recent_steps = 16
verify_before_done = false
loop_limit = 3
reminder_every = 0
reminder_text = ""
```