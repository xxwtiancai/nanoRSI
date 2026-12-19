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
{"name": "malformed_tool_call_format", "share": 0.4, "cause": "The agent drifts out of the required JSON action format (raw fences, `cmd:cat`, mixed `write`/`bash` keys, bare prose), gets INVALID REPLY or empty observations, then flails in a loop retrying trivially different syntax until steps or time run out.", "evidence": ["query-optimize: \"bash: line 1: cmd:cat: command not found\"", "query-optimize: \"bash: line 1: /arg_key: No such file or directory\"", "query-optimize: step 51–58 repeated `ls /app > /app/out.txt` variants with exit 0 but no visible output until `limited`", "git-multibranch: \"{\"tool\": \"bash\", \"write\", \"path\": \"/etc/ssh/sshd_config.d/00-fix.conf\"}\" -> INVALID REPLY", "db-wal-recovery: \"INVALID REPLY (reply has no JSON action). Answer again: one JSON action line first.\"", "model-extraction-relu-logits: \"ERROR: write takes exactly one fenced block with the complete content\""]}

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

{"family": "malformed_tool_call_format", "hypothesis": "If the harness states the exact JSON action format in tool guidance and re-injects a short format reminder after repeated invalid replies, then validation passes rise because the agent never drifts into raw fences or mixed keys and stops wasting steps flailing on syntax.", "expected": "Fewer/no INVALID REPLY and empty observations; no repeated near-identical retry sequences; steps spent on task work instead of syntax loops.", "files": ["tool_guidance.md", "policy.toml"]}

```markdown
# Tool guidance

- Every reply must be exactly ONE JSON action line (plus, for `write`, a fenced code block). No markdown fences around the JSON, no prose before it, no extra keys.
- Valid keys per tool: `{"tool": "bash", "cmd": "<one command>"}`, `{"tool": "read", "path": "<file>"}`, `{"tool": "edit", "path": "<file>", "old": "<text>", "new": "<text>"}`, `{"tool": "write", "path": "<file>"}` followed by one fenced block with the complete file content, `{"tool": "done"}`.
- Do not mix keys (e.g. `write` inside a bash call, or `cmd` inside a write call) and do not use shorthand forms like `cmd:cat` — the value of `cmd` is the shell command string itself.
- If you get INVALID REPLY or an empty observation, your JSON was malformed: re-read the format above and resend the SAME action as one clean JSON line. Change nothing else about the action.
- `bash` runs one command or a short pipeline. Long output is truncated in the middle: prefer narrow commands (`grep`, `head`, `wc`, `tail`).
- `read` a file before you `edit` it; `edit` replaces text that must occur exactly once in the file.
- `write` replaces the whole file; use it for new files.
- Each `bash` call is a separate shell: `cd` and variables do not persist between calls. Use absolute paths or chain with `&&`.
- Make shell scripts executable (`chmod +x`) before you run them.
```

```toml
# Knobs of the agent loop. Editable by the improver; validated against a fixed schema.
max_steps = 60
command_timeout_s = 300
tool_output_chars = 6000
recent_steps = 16
verify_before_done = false
loop_limit = 3
reminder_every = 2
reminder_text = "Format: reply with exactly one JSON action line, e.g. {\"tool\": \"bash\", \"cmd\": \"...\"}; for write: {\"tool\": \"write\", \"path\": \"...\"} then one fenced block. No fences or prose around the JSON."
```