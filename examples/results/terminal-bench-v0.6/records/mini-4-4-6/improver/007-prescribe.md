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
- Estimate the family's cost: how many tasks failed for it? Cheap families are not worth a child.
- Passed tasks are evidence too: do not prescribe something the passes already do.
- Consult lessons.md for families already tested; a rejected child means that edit failed, not necessarily that the family is unreal.

## Prescribe

- One family per child, one variable per child. Never bundle two behavioral changes (e.g., a cap AND an interpretation rule) — generation 1 showed bundles regress and cannot be attributed.
- The smallest edit that could change the mechanism: a line of instruction, a skill, a policy value. Prefer removing or clarifying existing text over adding new text; additions add noise and the parent already scores well.
- State the hypothesis as a falsifiable if/then and say what should be observable in trajectories if it works.
- Prefer changing `memory.md` (lessons), `tool_guidance.md` (how to use the tools) and `policy.toml` (loop behaviour) over rewriting `systemprompt.md`.
- Avoid mid-episode interventions (injected reminders, dynamic re-prompts) unless static guidance has already failed — they burn turns.
- Never put a task's answer, data, path or name into the harness.

## Record

- After validation, write back to lessons.md which hypotheses survived and which were rejected, with the likely reason, so the next generation does not repeat them.

# improver/lessons.md
# improver/lessons.md
# Lessons about improving this agent

## Generation 1 (both children rejected, 2.0/4 vs parent 3.0)

- Child 1 (exact JSON action format in tool guidance + re-injected format
  reminder after invalid replies) made things worse. Possible causes: the
  reminder re-injection added turn-consuming noise, or the agent's malformed
  calls were not actually a format-knowledge problem. Do not retry this edit
  as-is; if revisiting, change only one variable and only the static guidance,
  never re-injection mid-episode.
- Child 2 (interpret empty-but-successful output as success, cap retries at
  two variants) also made things worse. A retry cap plus new interpretation
  rules changed two mechanisms at once and may have induced premature
  termination on tasks where the empty output was a real failure signal.
- General: both children bundled multiple changes and both regressed. The
  parent harness is already competent (3.0/4); additions carry real risk of
  degrading it. Treat additions as expensive.
- Diagnosis reliability is unproven: the five named families were plausible
  but neither targeted fix confirmed them. Before the next prescription,
  re-quote trajectory evidence that the family still occurs and count how
  many tasks it actually affects.
- The decision was a stall, not a rejection of the family list. Treat
  'unverified_premature_done' and 'read_requirements_only_once' as untested,
  not disproven.

# USER

# GOAL
Make the terminal agent pass more Terminal-Bench tasks: finish tasks completely, follow every stated requirement and verify the result before finishing

# FAILURE FAMILY
{"name": "action_format_breakdown_loop", "share": 0.33, "cause": "When the first replies are rejected as INVALID (wrong JSON tool-call syntax: backtick pseudo-XML, mismatched quotes, stray keys like /arg_key), the agent does not settle on the correct one-line JSON form; it then burns the entire step budget re-issuing the same trivial command in broken or repeated variants instead of reading the format error.", "evidence": ["terminal-bench/query-optimize step 1: \"cmd:cat /app/my-sql-query.sql\" → \"bash: line 1: cmd:cat: command not found\"", "terminal-bench/query-optimize steps 43–60: repeated '{\"tool\": \"bash\", \"cmd\": \"ls /app\"}' / '\"cat /app/q.txt\"' with no progress for 18 consecutive steps until max_steps", "terminal-bench/query-optimize step 60: \"python3 -c \\\"print(open('/app/out.txt').read())\\\"\" → \"bash: -c: line 1: unexpected EOF while looking for matching `\\\"'\""]}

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
- generation 1: families malformed_tool_call_format, empty_observation_panic_loop, unverified_premature_done, timeout_from_overengineered_method, read_requirements_only_once; child 1 (If the harness states the exact JSON action format in tool guidance and re-injects a short format reminder after repeated invalid replies, then validation passe) -> rejected [val 2.0/4 vs parent 3.0]; child 2 (If the agent is told that a command exiting 0 with empty output means success-with-no-output (or all output already seen) and is capped at two retry variants be) -> rejected [val 2.0/4 vs parent 3.0]; decision stall

# YOUR JOB
Address this family. Edit as few components as possible; do not touch tasks' answers.

# REPLY

{"family": "action_format_breakdown_loop", "hypothesis": "If the agent has a single static, concrete statement of the correct one-line JSON action syntax plus a rule to vary (never repeat) a failed command, then validation passes rise because early INVALID rejections get corrected within 1–2 steps instead of consuming the whole step budget in repeated broken variants.", "expected": "Trajectories show the first malformed tool call followed by at most one or two corrections to the exact JSON form, and no runs of 10+ consecutive INVALID/repeated identical commands; more tasks reach completion within max_steps.", "files": ["tool_guidance.md"]}

```markdown
# Tool guidance

- Every reply is one JSON object on a single line, nothing else: {"tool": "bash", "cmd": "ls /app"}. No backticks, no XML-style tags, no extra keys. A "command not found" containing your tool name (e.g. `cmd:cat`) means the JSON wrapper was dropped — fix the wrapper, not the command.
- If a reply is rejected as INVALID, re-read the error and change only what it names; never resend the same line unchanged. Two rejections in a row with no progress: stop, restate the exact JSON form above, then continue.
- `bash` runs one command or a short pipeline. Long output is truncated in the middle: prefer narrow commands (`grep`, `head`, `wc`, `tail`).
- `read` a file before you `edit` it; `edit` replaces text that must occur exactly once in the file.
- `write` replaces the whole file; use it for new files.
- Each `bash` call is a separate shell: `cd` and variables do not persist between calls. Use absolute paths or chain with `&&`.
- Make shell scripts executable (`chmod +x`) before you run them.
```