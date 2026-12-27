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
{"name": "self_verification_weakened_criteria", "share": 0.4, "cause": "Agent invents its own, weaker acceptance check (or none), passes it, and immediately ends the task — never testing the grader's actual criteria (exact values/signed scale, exact protocol the test will use), so 'verified' tasks still fail.", "evidence": ["terminal-bench/model-extraction-relu-logits: \"All 20 rows of A1 were recovered with cosine similarity 1.0 to the true rows (matching only requires equality up to per-neuron scaling and permutation, which the unit-normalization handles)\" — t", "terminal-bench/git-multibranch: \"All requirements verified: SSH git server with password auth, both branch deploys via post-receive hook under 3s, and HTTPS endpoints serving correct content.\" — but the agent's push only worked via \"sshpass"]}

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

{"family": "self_verification_weakened_criteria", "hypothesis": "If the agent is told to derive its verification checks from the task statement's exact stated criteria (exact values, units, scales, protocols) rather than inventing a weaker substitute, then validation passes rise because self-checks stop passing on out-of-spec outputs like unnormalized logits or wrong auth protocol.", "expected": "Before `done`, trajectories show the agent running checks that mirror the task's literal acceptance criteria (exact scale/sign, exact command/protocol the test would use) and iterating when those fail, instead of an ad-hoc proxy check followed by immediate completion.", "files": ["memory.md"]}

```markdown
# Memory

Lessons from earlier generations, written by the improver. Empty at the start.

## Verification lessons

- A self-check only counts if it tests the task statement's own acceptance criteria exactly — the exact values, units, signs, normalization or scaling, and the exact command, protocol, or endpoint the grader will use. Inventing a weaker proxy (e.g. "cosine similarity is close enough", "pushing via a different method than the test uses") and passing it is a false positive: the grader still fails.
- Before claiming success, re-read the requirement sentence and ask: "what command would the test run, and what exact output does it expect?" Run that, not a substitute.
- If the task states a specific tolerance, scale, ordering, or authentication method, verify against that specific detail — nothing looser.
```