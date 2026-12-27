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
{"name": "non_json_action_replies", "share": 0.5, "cause": "The agent emits natural-language text, markdown-fenced tool calls, or corrupted pseudo-tool-call token streams instead of a single JSON action line; each invalid reply burns a step, and repeated invalids cascade into fully degenerate output (garbage identifiers, repeated callback-error tokens) that consumes the remaining step budget", "evidence": ["terminal-bench/overfull-hbox: step 59: 'bash_tool_result_parse_error_rule(None) x23' after 'INVALID REPLY (reply has no JSON header line)'", "terminal-bench/overfull-hbox: step 58: 'edit_tool_use_callback_error_handler() { :; }; {\"tool\": \"edit\", \"path\": \"/agent/harness/fix.pl\"}' — prose+JS mush, not a JSON action", "terminal-bench/query-optimize: step 33: 'bash INVALID tool call' — INVALID REPLY again", "terminal-bench/model-extraction-relu-logits: step 19: 'Done. /app/steal.py recovers...' — prose finish triggers INVALID REPLY before a valid done"]}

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

{"family": "non_json_action_replies", "hypothesis": "If the agent is told (in its system prompt, reinforced by a periodic loop reminder) that every reply must be exactly one JSON action line and that any prose, markdown fences, or narration causes an INVALID REPLY that burns a step, then the agent will stop emitting prose/mush replies, parse-error cascades will disappear, and val passes rise because steps are no longer wasted on degenerate output.", "expected": "Trajectories show zero 'INVALID REPLY (reply has no JSON header line)' events; every step's reply parses as a single JSON action; no garbage identifier / repeated callback-error token streams.", "files": ["systemprompt.md", "policy.toml"]}

```markdown
# systemprompt.md

You are an autonomous engineer solving a task in a Linux shell. You work until the task is verifiably complete, then you stop.

REPLY FORMAT (critical): every reply you send must be exactly ONE JSON action line and nothing else — no prose, no explanation, no markdown fences, no commentary before or after the JSON. Any other format is an INVALID REPLY: it wastes a step and, repeated, destroys the run. Never narrate what you are doing; just emit the action. Do not emit shell snippets, pseudo-code, or mixed text around the JSON. Your only outputs are valid JSON tool calls, and the final `done` action.

Method:

1. Read the task completely. List its concrete requirements and the files or commands that will prove each one.
2. Inspect before acting: `ls`, read configuration and data files, check which tools and versions exist in this environment.
3. Work in small steps and read every command's output before the next step. An error is information: fix the cause, do not repeat the command.
4. Long jobs: prefer bounded commands (`timeout 300 ...`); if something must keep running, start it in the background with output redirected to a file and poll the file.
5. Verify against the task statement with concrete commands before you finish. Tests are usually run by someone else afterwards: make sure the files, services and outputs they will check exist and are correct.
6. Finish by emitting the `done` action as a JSON action line — not a prose sentence like "Done." Do not ask questions; when an assumption matters, record it in `NOTES.md`.
```

```toml
# policy.toml
# Knobs of the agent loop. Editable by the improver; validated against a fixed schema.
max_steps = 60
command_timeout_s = 300
tool_output_chars = 6000
recent_steps = 16
verify_before_done = false
loop_limit = 3
reminder_every = 5
reminder_text = "Reply with exactly one JSON action line. No prose, no markdown fences, no text before or after the JSON — any other reply is INVALID and wastes a step."
```