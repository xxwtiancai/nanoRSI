# nanoRSI Kernel Specification (v0.6)

nanoRSI v0.6 is a minimal recursive self-improvement loop with the model frozen: an
agent acts through a harness, an improver edits the harness from execution evidence,
and the improver's own instructions sit in the same harness and pass the same gate. One
harness per generation serves a whole benchmark; a child is adopted only when it
passes strictly more validation tasks than its parent, measured in the same session.
Python 3.11+ and the standard library are the whole runtime. Local execution is
trusted; this is not a sandbox.

## Reading order

Fourteen files, about 1,750 lines. Each answers one question:

1. `ledger.py` — what is true: an append-only, hash-chained event log.
2. `harness.py` — what may be edited: the components, their validation, the policy schema.
3. `agent.py` — who acts: the built-in terminal agent and its fixed loop.
4. `tasks.py`, `scoring.py` — how a rollout becomes a score, and which split may be read when.
5. `improve.py` — who improves: diagnose, prescribe, self-edit.
6. `evolve.py` — how generations connect: evidence, children, same-session validation, archive, resume.
7. `model.py`, `runner.py`, `config.py` — the seams: any chat endpoint, any shell, one validated TOML.
8. `report.py`, `cli.py`, `templates.py` — how a run is read and started.

## Module map

| Module | Responsibility |
| --- | --- |
| `src/nanorsi/__init__.py` | Version |
| `src/nanorsi/cli.py` | `new`, `configure`, `evolve`, `freeze`, `eval`, `report`, `verify`, `doctor` |
| `src/nanorsi/config.py` | One validated TOML: experiment (mode recursive/iterative, generations, children, seed), model, runner, harness root, task manifest, evaluator, budget |
| `src/nanorsi/ledger.py` | Append-only hash-chained event ledger; `verify`; usage totals; freeze state; chain field names are reserved |
| `src/nanorsi/model.py` | Standard-library chat-completions client; the one reply grammar (JSON header line + fenced bodies); bounded retries |
| `src/nanorsi/harness.py` | The editable surface: agent side (`systemprompt.md`, `guardrails.md`, `memory.md`, `tool_guidance.md`, `skills/<slug>/SKILL.md`, `scripts/<slug>.*`, `policy.toml`) and improver side (`improver/improver.md`, `improver/lessons.md`); validation, policy schema, rendering |
| `src/nanorsi/tasks.py` | Task manifest with the fixed train / val / test split |
| `src/nanorsi/agent.py` | The built-in terminal agent: one JSON action per turn, context condensation, policy nudges; runs on any object with `exec(command, timeout_s)` |
| `src/nanorsi/runner.py` | Rollout protocol: built-in agent in a local directory, or external `command` runner (request.json → result.json) |
| `src/nanorsi/improve.py` | The improver: diagnose failure families, prescribe a child per family, rewrite its own instructions |
| `src/nanorsi/evolve.py` | The generation loop with budgets, same-session validation, archive and resume |
| `src/nanorsi/scoring.py` | Objective scores through the workspace evaluator; the test split is scored once after freeze; ungraded is never zero |
| `src/nanorsi/report.py` | Derived views over the ledger (generations, accepted edits, test result with noise band, budget) |
| `src/nanorsi/templates.py` | The starter: seed harness, improver instructions, an eight-task smoke benchmark with fixed splits and programmatic checks |

Budgets enforced by tests: core ≤ 2,500 lines, module ≤ 300 lines, function ≤ 50 lines,
no runtime third-party imports.

## Lifecycle

```text
new → configure → evolve (per generation: evidence on train → diagnosis → children
                          → parent and children scored on val in the same session
                          → adopt a strictly better child, else stall)
    → freeze (the standing harness is pinned as `final`)
    → eval (seed and final scored on the test split, once)
    → report / verify / doctor
```

`evolve` resumes: a generation with a `generation` event is never redone, scored rows
under a label are reused, and an interrupted generation restarts under a new attempt
prefix so a re-prescribed child never inherits scored rows. `configure` is refused
once the ledger has started. `eval --split test` is refused before `freeze` and refused
a second time for the same label.

## Harness surface

A harness is a dict `{relative path: text}`. Agent side: the four always-on files (at
least one non-empty, 24,000 characters in total), `skills/<slug>/SKILL.md` (first line a
description, loaded on demand), `scripts/<slug>.py|sh`, and `policy.toml` — the agent
loop's knobs `max_steps`, `command_timeout_s`, `tool_output_chars`, `recent_steps`,
`verify_before_done`, `loop_limit`, `reminder_every`, `reminder_text`, each validated
against a fixed range. Improver side: `improver/improver.md` (how to diagnose and
prescribe) and `improver/lessons.md` (what validation has shown); they may be absent but
not empty, and in `recursive` mode the seed must carry `improver/improver.md`.

The agent loop is fixed code. Every change the improver makes to the agent is a
readable diff of text or policy; nothing the model writes is executed by the loop
itself.

## Agent

Each turn the model answers with one JSON action line — `bash`, `read`, `write`, `edit`,
`load_skill`, `done` — and fenced bodies for file content. Observations are truncated
in the middle to `tool_output_chars`. When more than `2 × recent_steps` turns exist,
older turns collapse to one line each so the prefix stays stable between
condensations. `verify_before_done` injects one verification reminder before the first
`done` is accepted; `loop_limit` flags repeated identical actions; `reminder_every`
re-injects `reminder_text`. The rollout ends on `done`, `max_steps`, the time budget or
a model failure, and each ending is recorded as such.

What a model does when it slips is read rather than wasted (`parse_action`): the JSON
object is taken from wherever the reply put it, real newlines inside a string are kept,
a shell command whose inner quotes were not escaped is read as typed, `write` may carry
its content in a `content` field, and the tool-call syntax some models fall back on
(`<tool_call>bash(bash): …</arg_value>`) is understood. A reply that still cannot be
read is recorded in the trajectory but never shown to the model again — it sees only
what was wrong — so one lapse does not teach the next. In the first Terminal-Bench
study, with a strict parser, a third of all replies were rejected.

## Rollout and evaluator protocols

`runner.kind = "agent"` runs the built-in agent in `<run_dir>/sandbox` after the task's
`setup` command (run in the workspace with `NANORSI_SANDBOX` set). `runner.kind =
"command"` runs a workspace command with `NANORSI_REQUEST` (json: task, harness_dir,
output_dir, label) and reads `NANORSI_RESULT` (`ok`, `finished`, `trajectory`, `usage`,
`error`, `steps`, `seconds`); this is how a benchmark sandbox such as Terminal-Bench is
attached without the core knowing it. The evaluator is `NANORSI_EVAL_REQUEST` (json:
task, label, split, run_dir, sandbox_dir, harness_dir) → `NANORSI_EVAL_RESULT
{n_passed, n_criteria, all_pass}`, or a `score.json` the runner left behind. A missing
or malformed result is ungraded, never zero — and so is a rollout the model endpoint failed to
complete: an outage of the endpoint is not a score for the harness that was running.

## The loop

`evolve` evaluates the standing harness on `val` once as the baseline, then for each
generation: run the parent on `train` (evidence, together with the parent's own earlier
`val` rollouts, already in the ledger); one improver call groups the failures into
families (an empty list is accepted only when nothing failed); in `recursive` mode, once a generation has finished, one call rewrites
`improver/*` from the generation record; one prescription per family (at most
`children`), each editing one or two agent-side files and stating a falsifiable
hypothesis; every valid child and the parent are then scored on `val` in the same
session (the parent only if some child is valid). Each improver call is filed as a
transcript under `.nanorsi/improver/` and the ledger event names it. A child is adopted when its passed reward exceeds the parent's over the tasks
graded for both. Ties and losses stall; the parent stands. A prescription is checked in
full before it counts — the files it may edit, the edit itself, that it changes
something and names no task identifier — and one that fails is sent back to the model
once with what was wrong; if it fails again it is recorded as invalid and never
evaluated. A generation's self-edit survives only inside an adopted child.

## Scores and honesty

Scores come from the benchmark's own checks, never from a model's opinion. Train and
val may be scored freely; validation scores drive selection and are the only scores the
improver ever sees. The test split is scored once per label after `freeze` and is
never read by the loop. The seed harness and the split membership are pinned in the
ledger's first event and may not change afterwards. Every rollout, score, improver
call, generation and freeze is a hash-chained event; reports are derived views.
