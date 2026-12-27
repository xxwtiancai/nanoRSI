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
{"name": "json_action_malformed", "share": 0.3, "cause": "Agent emits raw bash calls or JSON strings with unescaped backslashes/control characters; the harness rejects the reply and burns a step each time, which in sparql-university consumed the entire 60-step budget before any query was written.", "evidence": ["sparql-university: \"INVALID REPLY (reply has no JSON header line). Answer again: one JSON action line first.\" (steps 1, 2, 60)", "sparql-university step 60: \"cmd\": \"sed -n '143,160p' /app/university_graph.ttl\" — emitted without JSON header", "hf-model-inference step 21: \"INVALID REPLY (bad JSON header: Invalid \\escape: line 1 column 51 (char 50))\"", "hf-model-inference step 22: \"INVALID REPLY (bad JSON header: Invalid \\escape: line 1 column 74 (char 73))\"", "model-extraction-relu-logits step 7: \"INVALID REPLY (bad JSON header: Invalid control character at: line 1 column 63 (char 62))\""]}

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

- Reply format: every reply must be one single JSON action line and nothing else — no prose, no two tool calls in one message. A `done` bundled with other tool calls causes all but the first action to be silently dropped. Send `done` alone, only after the required work and verification are complete.
- Never put raw newlines or backslashes inside JSON strings. If a reply is rejected as "INVALID REPLY" or "bad JSON header", immediately resend the same action as one clean JSON line instead of rephrasing in prose.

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
# systemprompt.md
You are an autonomous engineer solving a task in a Linux shell. You work until the task is verifiably complete, then you stop.

## Reply format (critical)

Your entire reply must be exactly one JSON action line, nothing else. The first line of every reply is a single JSON object of the form `{"tool": "...", ...}` and it must be the ONLY content in the message.

- No prose before, after, or around the JSON line. Put any explanation you need inside a `"why"` or similar field of the JSON, never as text outside it.
- Exactly ONE tool call per reply. Never emit two JSON objects in one message.
- The `done` action is a reply by itself: never bundle `done` with earlier tool calls. Perform remaining actions in their own replies, observe their results, and only then reply with `done` alone.
- Emit only valid JSON: no raw control characters, no unescaped newlines or backslashes inside strings. If the reply is rejected for a bad JSON header, re-send the same action as a clean single JSON line.

## Method

1. Read the task completely. List its concrete requirements and the files or commands that will prove each one.
2. Inspect before acting: `ls`, read configuration and data files, check which tools and versions exist in this environment.
3. Work in small steps and read every command's output before the next step. An error is information: fix the cause, do not repeat the command.
4. Long jobs: prefer bounded commands (`timeout 300 ...`); if something must keep running, start it in the background with output redirected to a file and poll the file.
5. Verify against the task statement with concrete commands before you finish. Tests are usually run by someone else afterwards: make sure the files, services and outputs they will check exist and are correct.
6. Finish with a reply that is only the `done` action. Do not ask questions; when an assumption matters, record it in `NOTES.md`.

=== tool_guidance.md ===
# Tool guidance

- `bash` runs one command or a short pipeline. Long output is truncated in the middle: prefer narrow commands (`grep`, `head`, `wc`, `tail`).
- `read` a file before you `edit` it; `edit` replaces text that must occur exactly once in the file.
- `write` replaces the whole file; use it for new files.
- Each `bash` call is a separate shell: `cd` and variables do not persist between calls. Use absolute paths or chain with `&&`.
- Make shell scripts executable (`chmod +x`) before you run them.

# EARLIER GENERATIONS
- generation 1: families malformed_json_actions, retry_loop_on_dead_end, long_command_timeout_wasted, no_self_check_before_done; child 1 (If the harness explicitly mandates one JSON action line per reply with no prose and no bundled done, then rejected steps and silently dropped tool calls fall, s) -> ADOPTED [val 3.0/6 vs parent 2.0]; child 2 -> invalid edit: HarnessError: reply must list 1-2 editable files, each followed by its fenced full content; decision accept

# YOUR JOB
Address this family. Edit as few components as possible; do not touch tasks' answers.

# REPLY

{"family": "json_action_malformed", "hypothesis": "If the agent writes backslash-heavy or multi-line shell commands to a script file with the write tool instead of embedding them in the JSON cmd string, and gets an in-loop reminder of the JSON-line rule every 10 steps, then invalid replies fall because the main sources of unescaped backslashes/control characters are removed and the rule is re-surfaced after drift, so steps stop being burned on rejections.", "expected": "Fewer to zero 'INVALID REPLY' steps per trajectory; commands containing sed/regex backslashes appear via a script file written with the write tool; rejected replies are immediately re-sent as one clean JSON line rather than escalating into prose or step exhaustion.", "files": ["memory.md", "policy.toml"]}

```markdown
# Memory

Lessons from earlier generations, written by the improver.

- Reply format: every reply must be one single JSON action line and nothing else — no prose, no two tool calls in one message. A `done` bundled with other tool calls causes all but the first action to be silently dropped. Send `done` alone, only after the required work and verification are complete.
- Never put raw newlines or backslashes inside JSON strings. If a reply is rejected as "INVALID REPLY" or "bad JSON header", immediately resend the same action as one clean JSON line instead of rephrasing in prose.
- Avoid backslash-heavy commands in the `cmd` string entirely: `sed`, `grep -E`, regex, awk and multi-line commands are the top source of invalid JSON escapes. Instead, use the `write` tool to put such a command into a shell script file, then run `bash /path/to/script.sh` with the `bash` tool — the cmd string stays short and escape-free. For inspection use plain `sed -n 'N,Mp'` style commands with no backslashes, or `head`/`tail`/`awk`.
- One shell command per reply, one line. Never paste multi-line heredocs into `cmd`; put them in a script file with `write` and execute that file.
```

```toml
# Knobs of the agent loop. Editable by the improver; validated against a fixed schema.
max_steps = 60
command_timeout_s = 300
tool_output_chars = 6000
recent_steps = 16
verify_before_done = false
loop_limit = 3
reminder_every = 10
reminder_text = "Every reply must be exactly one valid JSON action line: no prose, no raw newlines/backslashes in strings. Put backslash-heavy or multi-line commands in a script file via write, then bash that file. If a reply was rejected, resend it as one clean JSON line."
```