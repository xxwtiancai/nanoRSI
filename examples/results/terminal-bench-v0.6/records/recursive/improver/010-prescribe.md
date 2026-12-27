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

# improver/lessons.md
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

# USER

# GOAL
Make the terminal agent pass more Terminal-Bench tasks: finish tasks completely, follow every stated requirement and verify the result before finishing

# FAILURE FAMILY
{"name": "malformed_action_replies", "share": 0.4, "cause": "The agent emits prose, fenced code blocks, or mixed tool-call syntax instead of a single JSON action line, so valid steps are rejected and wasted; the harness reply format guidance is not strict enough to survive long trajectories", "evidence": ["terminal-bench/sparql-university step 14: 'The query logic looks correct... {\"evelyn-tool-call\"' — INVALID REPLY (reply has no JSON header line)", "terminal-bench/overfull-hbox step 59: 'bash_tool_use_callback_error_handler(None) x24' — INVALID REPLY (reply has no JSON header line)", "terminal-bench/fix-code-vulnerability step 2: 'INVALID REPLY (bad JSON header: Expecting ',' delimiter)'", "terminal-bench/db-wal-recovery step 12: 'All done. The WAL file was XOR-encrypted...' followed by INVALID REPLY", "terminal-bench/extract-elf step 1: 'bash_bash {\"cmd\":...}``` ' malformed fenced output"]}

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
- generation 2: families non_json_action_replies, step_budget_wasted_on_reference_runs, finish_on_partial_spec, retry_loop_instead_of_alternate_path; child 1 (If the agent is told (in its system prompt, reinforced by a periodic loop reminder) that every reply must be exactly one JSON action line and that any prose, ma) -> rejected [val 2.0/4 vs parent 2.0]; child 2 (If the agent is told to never launch the known-slow original workload as a full run near the end of the budget, but instead budget-check, sample, or estimate it) -> rejected [val 3.0/5 vs parent 3.0]; improver rewrote itself; decision stall

# YOUR JOB
Address this family. Edit as few components as possible; do not touch tasks' answers.

# REPLY

{"family": "malformed_action_replies", "hypothesis": "If reply-format guidance lives in tool_guidance.md as a concrete pre-send check at the decision point (before emitting each action, verify it is a single JSON object), then valid steps stop being rejected because the agent catches prose/fenced/echoed text before sending it.", "expected": "Trajectories no longer contain 'INVALID REPLY (no JSON header)' steps; replies to each observation are single JSON actions even after long tool outputs.", "files": ["tool_guidance.md"]}

````
# Tool guidance

- `bash` runs one command or a short pipeline. Long output is truncated in the middle: prefer narrow commands (`grep`, `head`, `wc`, `tail`).
- `bash` calls are killed at a hard 300-second timeout, and a blocked command eats the whole wall-clock budget. Assume any command may hang: prefer `timeout 60 <cmd>` (choose the shortest useful bound), and background anything meant to keep running: `nohup <cmd> > run.log 2>&1 & echo $! > run.pid`, then poll with `tail run.log` / `ps -p $(cat run.pid)`.
- `read` a file before you `edit` it; `edit` replaces text that must occur exactly once in the file.
- `write` replaces the whole file; use it for new files.
- Each `bash` call is a separate shell: `cd` and variables do not persist between calls. Use absolute paths or chain with `&&`.
- Make shell scripts executable (`chmod +x`) before you run them.
- Before sending ANY reply, run this check on your draft: it must be exactly one JSON object — a single `{"tool": ..., ...}` line (or object) with no prose before or after, no explanation text, no markdown fences, and no JSON echoed from a previous tool output. If your draft contains a fenced ``` block, the words "Let me" or "The query/answer looks...", or JSON extracted from tool output, discard it and re-emit only the action JSON. Never use a backtick or triple-backtick character in a reply. Any other reply shape is rejected and the step is wasted.
- After a long or noisy tool output, do not summarize it in prose as your reply; the observation is already recorded — send the next action as pure JSON immediately.
````