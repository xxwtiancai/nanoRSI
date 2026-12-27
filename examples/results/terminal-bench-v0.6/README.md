# nanoRSI v0.6 on Terminal-Bench 2.0 — the loop against its own frozen-improver control

The question this study exists to answer: run on a benchmark the field recognises, with
every score produced by the task's own tests, does the v0.6 loop improve a harness — and
is a recursive improver worth more than the same loop with the improver frozen?

**Verdict, in one paragraph.** The loop ran end to end on Terminal-Bench 2.0: two arms
of three generations, 196 rollouts, every ledger verified. Each arm adopted exactly one
edit, in its first generation, and then stalled twice. On the twenty tasks the loop never
touched, the two evolved harnesses passed 4 and 2 more than their seed; on the ten test
tasks, 2 more and the same count — each final four tasks ahead over about thirty, in one
draw each, against a seed whose own two draws disagree on two tasks. That is a positive
sign, not an established gain. The recursive and iterative arms cannot be told apart by
this study, and the recursion itself was barely exercised. The two adopted edits were
repairs of the scaffold around the model — a reply grammar it kept breaking, commands
that hung — which the study then repaired in the loop itself. Every number below is
regenerated from the published ledgers by `collect.py`. The default profile, timed after
all of this, completed in 86 minutes and improved nothing.

## What was held equal

| | `recursive` | `iterative` |
| --- | --- | --- |
| Model, agent and improver | GLM-5.3, temperature 0, thinking disabled | **same** |
| Seed harness | `examples/benchmarks/terminal_bench/harness/` | **same** |
| Split | committed `splits/nano.json`: 8 train / 6 val / 10 test | **same** |
| Budget | 3 generations, 2 children each, 3 workers | **same** |
| Code | commit `dea1cca` | **same** |
| Run | side by side, 2026-12-17 18:52–23:19 UTC | **same** |
| Improver's own instructions | editable by the improver (`self_edit` before each prescription from generation 2 on) | frozen at the seed |

One machine for everything: a MacBook Pro (Apple M1 Pro, 10 cores, 32 GB), Docker
Desktop with the benchmark's amd64 images under Rosetta, Harbor 0.28.0. It was shared
with other work (load average 20–60 at times), so wall-clock figures are upper bounds.

Terminal-Bench scores are binary, one criterion per task, produced by each task's own
test script inside the container the agent just used. A rollout the endpoint failed, or
whose verifier could not run, is **ungraded, never zero**: it counts against the budget
and is compared for nobody. A trial that passed is graded whatever else its logs say.

## The split

Of the 89 tasks, 50 have an agent timeout of at most 900 s and an image this laptop
can hold (`pytorch-model-recovery`, 6.1 GB, was set aside). Each of the 50 had its own
reference solution run once (`health.py`, [`health.json`](health.json)). 44 graded
their own solution; 6 did not and are never scored ([`split.json`](split.json),
`rejected_by_health`):
`build-cython-ext`, `build-pmars`, `crack-7z-hash`, `make-doom-for-mips`,
`qemu-alpine-ssh`, `qemu-startup`. The 44 were dealt by a seeded, category-stratified
order into train / val / test; the 20 left over are the holdout.

| Split | Tasks | Read by the loop? | Scored |
| --- | ---: | --- | --- |
| train | 8 | yes — evidence | every generation |
| val | 6 | yes — the only scores that select | parent and children, same session |
| test | 10 | never | once per harness, after `freeze` |
| holdout | 20 | never | once per frozen harness |

## The two arms, generation by generation

<!-- ARMS -->
### Arm `recursive` — 324 ledger events, hash chain OK
- generation 1: families mixed_prose_json_actions, blocking_long_commands, trusting_unverified_recovery, task_ends_without_checking_deliverable; c1 invalid: HarnessError: reply must list 1-2 editable files, each fol…; c2 (memory.md, tool_guidance.md) val 4.0/5 vs parent 2.0 → ADOPTED; **accept** → `g1/c2`
- generation 2: families non_json_action_replies, step_budget_wasted_on_reference_runs, finish_on_partial_spec, retry_loop_instead_of_alternate_path; c1 (systemprompt.md, policy.toml) val 2.0/4 vs parent 2.0 → rejected; c2 (memory.md) val 3.0/5 vs parent 3.0 → rejected; improver rewrote improver/lessons.md, improver/improver.md; **stall**
- generation 3: families malformed_action_replies, degenerate_output_loop_under_long_context, accepting_unverified_or_approximate_results, wasted_time_on_slow_reference_run, narrative_prepended_to_done; c1 (tool_guidance.md) val 4.0/6 vs parent 4.0 → rejected; c2 (tool_guidance.md, policy.toml) val 2.0/6 vs parent 4.0 → rejected; improver rewrote improver/lessons.md, improver/improver.md; **stall**
- budget: 98 rollouts (29 unfinished, 5 ungraded); 11 improver calls, 1 failed; 12.93 M input / 536 k output tokens, of which the improver 41 k / 9.8 k; 267 minutes
- per rollout: mean 23.6 steps (median 20, max 60), mean 385 s


### Arm `iterative` — 320 ledger events, hash chain OK
- generation 1: families malformed_json_actions, retry_loop_on_dead_end, long_command_timeout_wasted, no_self_check_before_done; c1 (systemprompt.md, memory.md) val 3.0/6 vs parent 2.0 → ADOPTED; c2 invalid: HarnessError: reply must list 1-2 editable files, each fol…; **accept** → `g1/c1`
- generation 2: families json_action_malformed, blocking_command_no_timeout, step_waste_manual_paging, finish_without_full_verification; c1 (memory.md, policy.toml) val 4.0/5 vs parent 4.0 → rejected; c2 (memory.md, tool_guidance.md) val 3.0/5 vs parent 4.0 → rejected; **stall**
- generation 3: families malformed_action_json, hung_long_running_commands, give_up_write_notes_instead_of_solution, unverified_guessed_answer; c1 (systemprompt.md, policy.toml) val 3.0/4 vs parent 3.0 → rejected; c2 (tool_guidance.md, memory.md) val 2.0/4 vs parent 2.0 → rejected; **stall**
- budget: 98 rollouts (26 unfinished, 8 ungraded); 9 improver calls, 1 failed; 11.44 M input / 484 k output tokens, of which the improver 37 k / 7.5 k; 256 minutes
- per rollout: mean 20.8 steps (median 16, max 60), mean 348 s
<!-- /ARMS -->

## The test split

<!-- TEST -->
### Test split — 10 tasks, scored once per harness after the freeze
| task | recursive seed | recursive final | iterative seed | iterative final | Terminus-2 |
| --- | ---: | ---: | ---: | ---: | ---: |
| merge-diff-arc-agi-task | 1 | 1 | 1 | 1 | 1 |
| log-summary-date-ranges | 1 | 1 | 1 | 1 | 1 |
| gcode-to-text | 0 | 0 | 0 | 0 | 0 |
| sqlite-with-gcov | 1 | 1 | 1 | 1 | 1 |
| sanitize-git-repo | 1 | 0 | 0 | 1 | 1 |
| prove-plus-comm | — | 1 | 1 | 1 | 1 |
| adaptive-rejection-sampler | 0 | 0 | 1 | 0 | — |
| kv-store-grpc | 0 | 0 | 0 | 1 | 1 |
| cancel-async-tasks | 0 | 0 | 0 | 1 | 1 |
| polyglot-c-py | 0 | 0 | 0 | 0 | 0 |
| **passed** | 4/9 | 4/10 | 5/10 | 7/10 | 7/9 |
- recursive seed: 4/9 graded = 44 % (95 % band [+11, +78]); ungraded 1
- recursive final: 4/10 graded = 40 % (95 % band [+10, +70]); ungraded 0
- iterative seed: 5/10 graded = 50 % (95 % band [+20, +80]); ungraded 0
- iterative final: 7/10 graded = 70 % (95 % band [+40, +100]); ungraded 0
- recursive final − recursive seed: -11.1 pp [-33, +0] over 9 paired tasks; W/T/L 0/8/1
- iterative final − iterative seed: +20.0 pp [-20, +60] over 10 paired tasks; W/T/L 3/6/1
- recursive final − iterative final: -30.0 pp [-60, +0] over 10 paired tasks; W/T/L 0/7/3
- recursive seed − Terminus-2: -25.0 pp [-62, +0] over 8 paired tasks; W/T/L 0/6/2
- recursive final − Terminus-2: -33.3 pp [-67, +0] over 9 paired tasks; W/T/L 0/6/3
- iterative seed − Terminus-2: -33.3 pp [-67, +0] over 9 paired tasks; W/T/L 0/6/3
- iterative final − Terminus-2: +0.0 pp [+0, +0] over 9 paired tasks; W/T/L 0/9/0
- the two arms each drew the seed harness once on test: 2 of 9 tasks disagree (adaptive-rejection-sampler, sanitize-git-repo)

1 = passed, 0 = failed, — = ungraded (never counted as zero). The bands are percentile bootstraps over tasks.

### One harness, drawn twice

- recursive: 2 draws of the same harness on validation (seed/val → g1/parent; the first adoption is in generation 1); 2/6 tasks flipped: git-multibranch 10, overfull-hbox 10
- iterative: 2 draws of the same harness on validation (seed/val → g1/parent; the first adoption is in generation 1); 2/6 tasks flipped: overfull-hbox 10, password-recovery 10

### Replies the loop could not read

- recursive seed: 146 rejected of 407 turns = 36 %
- recursive final: 80 rejected of 216 turns = 37 %
- iterative seed: 124 rejected of 390 turns = 32 %
- iterative final: 42 rejected of 191 turns = 22 %
<!-- /TEST -->

## The holdout: twenty tasks the loop never touched

Each frozen harness was scored once on the 20 healthy tasks outside every split
(commit `363616f`: the same agent loop, a more patient model client).

<!-- HOLDOUT -->
### Holdout — 20 healthy tasks the loop never touched, each harness scored once
| task | seed | recursive | iterative | Terminus-2 |
| --- | ---: | ---: | ---: | ---: |
| chess-best-move | 0 | 0 | 1 | 0 |
| cobol-modernization | 1 | 1 | 1 | 0 |
| configure-git-webserver | 0 | 1 | 0 | 0 |
| count-dataset-tokens | 1 | 1 | 1 | 1 |
| fix-git | 1 | 1 | 1 | 1 |
| git-leak-recovery | 1 | 1 | 1 | 1 |
| gpt2-codegolf | 0 | 0 | 0 | 0 |
| headless-terminal | 1 | 1 | 0 | 0 |
| largest-eigenval | 0 | 1 | 0 | 0 |
| modernize-scientific-stack | 1 | 1 | 1 | 1 |
| openssl-selfsigned-cert | 1 | 1 | 1 | 1 |
| polyglot-rust-c | 0 | 0 | 0 | 0 |
| pypi-server | 1 | 1 | 1 | 1 |
| pytorch-model-cli | 0 | 1 | 1 | 0 |
| raman-fitting | 0 | 0 | 0 | 0 |
| torch-pipeline-parallelism | 0 | — | 0 | — |
| torch-tensor-parallelism | 0 | 1 | 0 | 0 |
| tune-mjcf | 0 | 0 | 1 | 0 |
| vulnerable-secret | 1 | 1 | 1 | 1 |
| write-compressor | 0 | 0 | 0 | 0 |
| **passed** | 9/20 | 13/19 | 11/20 | 7/19 |
- seed: 9/20 graded = 45 % (95 % band [+25, +65]); ungraded 0
- recursive: 13/19 graded = 68 % (95 % band [+47, +89]); ungraded 1
- iterative: 11/20 graded = 55 % (95 % band [+35, +75]); ungraded 0
- recursive − seed: +21.1 pp [+5, +42] over 19 paired tasks; W/T/L 4/15/0
- iterative − seed: +10.0 pp [-10, +30] over 20 paired tasks; W/T/L 3/16/1
- recursive − iterative: +10.5 pp [-11, +37] over 19 paired tasks; W/T/L 4/13/2
- seed − Terminus-2: +10.5 pp [+0, +26] over 19 paired tasks; W/T/L 2/17/0
- recursive − Terminus-2: +31.6 pp [+11, +53] over 19 paired tasks; W/T/L 6/13/0
- iterative − Terminus-2: +21.1 pp [+5, +42] over 19 paired tasks; W/T/L 4/15/0
- 22 of 60 holdout rollouts did not reach `done`: Agent execution timed out after 900.0 seconds ×2, max_steps 60 reached ×16, model call failed ×2, time budget reached Agent execution timed out after 900.0 seconds ×2
<!-- /HOLDOUT -->

## The reference line: Harbor's own Terminus-2, same model

Harbor ships Terminus-2, a mature harness used for the benchmark's published baseline.
It was run unchanged with the same model on the same tasks (`PreparedTerminus2`), alone,
and graded by the same rule as nanoRSI's own trials
([`terminus2_grade.py`](terminus2_grade.py)).

| | Passed | Graded | Ungraded, and why |
| --- | ---: | ---: | --- |
| Test split | 7 | 9 | 1 — `adaptive-rejection-sampler`: three of its five attempts ended in the model endpoint's rate limit, the other two in setup failures that were fixed later |
| Holdout | 7 | 19 | 1 — `torch-pipeline-parallelism`: in each of the three jobs that ran it, it ended in the model endpoint's rate limit |

It took five jobs to get the reference this far. Early jobs lost trials to failures of
its own setup on this machine — tmux installed inside Harbor's two-minute budget, a `uv`
its verifiers could not download — which were fixed in the adapter (`d5a2d37`, `dcb44fa`)
and the tasks run again. Grading the fourth job exposed two more defects — a trial that
passed all of its tests was voided by a lock warning beside them, and an agent cut off by
the time limit left its verifier without a `uv` — fixed in `8187a1c`, after which the four
tasks that job had left ungraded were run once more. In every job some trials ended in the
endpoint's rate limit; those are ungraded, not zeros, and the two tasks above are the
ones no attempt got through. A task graded in an earlier job was never run again.

Read it twice, because the two splits disagree. On the nine test tasks it was graded on,
Terminus-2 passed seven: ahead of both draws of nanoRSI's seed (25 and 33 pp, no win for
either) and tied by the iterative final on every one of the nine (0 / 9 / 0). On the
nineteen holdout tasks it was graded on, it passed seven: behind the seed by 10.5 pp and
behind the two evolved harnesses by 21 and 32 pp, with no loss for any of the three. One
harness and one model, two samples of tasks, opposite orders against the same seed —
point 5 below, read on tasks instead of draws. The reference calibrates where the seed
started; it cannot rank.

## What the study shows, and what it does not

**1. It runs, and every number is the benchmark's.** 196 rollouts, 644 ledger events,
three ledgers verified (arms and holdout). 13 arm rollouts were ungraded — 9 verifier
bootstrap flakes and 4 on `query-optimize` (three ended by the harness's 300 s command
limit before a step was recorded, one whose verifier itself timed out) — and are
excluded from every comparison rather than counted as zeros.

**2. The improver read the failures correctly — and the failures were the scaffold's.**
Both arms' first diagnosis named the same two families at the top: replies that did not
obey the one-JSON-line grammar, and commands that blocked until the harness killed the
rollout. Each arm adopted one repair of one of them:

- `iterative`, generation 1, `systemprompt.md` + `memory.md` — *"If the harness
  explicitly mandates one JSON action line per reply with no prose … then rejected
  steps and silently dropped tool calls fall."* Validation 3 passed against the
  parent's 2, on six tasks graded for both.
- `recursive`, generation 1, `memory.md` + `tool_guidance.md` — *"If the agent wraps
  every potentially long-running command in `timeout` and backgrounds servers/builds
  … then it will no longer lose the entire step budget to one hung foreground
  command."* Validation 4 against the parent's 2, on five tasks graded for both.

Both edits are instructions telling the model to work around the fixed loop. Under the
strict parser of `dea1cca`, 32–36 % of all replies were rejected in the seed draws;
26 of 196 rollouts ended when one command hit the harness's 300 s limit.

**3. The gains are there, twice, and small against the noise.** Pooled over test and
holdout, each evolved harness passed 4 more tasks than its seed out of 29–30, in one
draw each: `iterative` 6 wins / 2 losses, `recursive` 4 wins / 1 loss (sign test
p = 0.29 and 0.38). Only the recursive harness's holdout gain clears its own bootstrap
band (+21.1 pp, 95 % band +5 to +42), and it does not clear it on the test split
(−11.1 pp). The honest summary is *consistent with a real, modest transfer; not
established*.

**4. Recursive versus iterative: not separable here.** The iterative final is 30 pp
ahead on the test split (0 wins / 7 ties / 3 losses for the recursive final) and 10.5 pp
behind on the holdout (4 / 13 / 2). Two comparisons, opposite signs, each inside its
band. And the recursion was barely exercised: both adoptions happened in generation 1,
before any self-edit existed; the recursive improver rewrote its own instructions in
generations 2 and 3 (both transcripts are published), and both generations stalled, so
no rewrite survived into a next generation. Those two generations' children were
prescribed under the rewritten instructions — that is the whole of the recursive
treatment in this study. Three generations under a strict gate do not price the
recursion; a study that means to needs more generations and a validation split that can
resolve one task.

**5. One draw of a harness is not its score.** At temperature 0 the same seed harness
scored 4/6 and then 2/6 on validation in both arms, and its two test draws disagree on
2 of 9 tasks. Both adoptions above were decided against the low draw (2/6) of a harness
that had scored 4/6 two hours earlier; against the earlier draw they would have tied
and been rejected. The children did transfer — but this is what a six-task validation
split with single draws measures: harness quality plus a throw of the dice.

**6. The reference harness is a calibration, and the two splits disagree about it.**
Terminus-2 with the same model passed 7 of the 9 test tasks and 7 of the 19 holdout tasks
it was graded on. On the test tasks it is ahead of nanoRSI's seed (25–33 pp, no win for
the seed) and the iterative final ties it on all nine; on the holdout the seed is ahead of
it (10.5 pp) and both evolved harnesses further (21 and 32 pp), with no loss for any
nanoRSI harness. One harness, one model, two samples of tasks, opposite orders against
the same seed. Pooling its 28 graded tasks it passed 14, against 18 of 30 for the
iterative final: a gap the size of every other gap in this study, and no better
established.

## The seed harness under the repaired loop

The same seed harness, with the six validation and ten test tasks of the committed
split scored once, on the code the study's findings produced (`8c2099d`; the later
commits in the table below came after). Three workers, a weekday afternoon with
other work on the machine — a step took 2.4 times its night-time latency
([`seed-tolerant.json`](seed-tolerant.json)).

| | Repaired loop, one draw | Strict loop, the study's two draws |
| --- | ---: | --- |
| Validation tasks passed | 3 / 4 graded (2 ungraded) | 4 / 6 and 4 / 5 graded |
| Test tasks passed | 4 / 8 graded (2 ungraded) | 5 / 10 and 4 / 9 graded |
| Replies rejected | 27 of 283 turns = 10 % | 32–36 % |

The repair did what it was built to do — two thirds fewer wasted turns — and in one
draw of sixteen tasks that is all it did. The pass count did not move, and four
rollouts were ungraded: two verifier bootstraps the network refused, one verifier that
ran out of its own time, one trial Harbor's limit ended before its verifier ran. The
task-level flips are the ones point 5 predicts (`kv-store-grpc` passed here and failed
in both study draws; `sanitize-git-repo` the reverse of one of them).

Four of the sixteen trials were ended by Harbor's time limit while the agent was
mid-turn, with no result file written. I first read them as hangs, then wrote a rule
that a trial with no recorded step is not a score — and withdrew it on checking the
published ledgers, where 27 scored rows carry no step count and four of those are
passes: a trial ended at the limit never writes its count, and those are rollouts that
used their whole budget, scored on the container, which is what a time-out is. The
right fix was to keep every turn inside the budget, so the loop ends the rollout on
its own record (`e3a7d49`), and to bound and trace every wait (`f5a7735`), so that
"slow" and "hung" can be told apart next time. The re-measurement above is published
as it ran, those four trials included.

## The default profile, timed

A first `mini` profile — four train, four validation and six test tasks, two generations,
48 rollouts — was run end to end on the released code (`d5a2d37`), alone, from 22:01 to
02:46. **It took 4 h 44 min**, not the two hours the README had promised
([`records/mini-4-4-6`](records/mini-4-4-6/)). The run itself is sound — every rollout
left its record, the ledger verifies, and the fourteen rollouts that ran out of steps or
time all ended on their own record, which is what the budget-bounded turns were for — and
both of its generations stalled, so its `final` *is* the seed harness: the two test draws
agree on all four tasks graded for both.

Three things made it slow, all visible in the run:

- **Its tasks are slow in the loop.** Chosen for headroom, they take more steps: 29.7 per
  rollout against the study's 21–24, a median of 415 s inside the agent loop per trial
  (7.5 worker-hours over 65 trials). 14 of the 48 rollouts ran out of steps or time.
- **17 of the 48 trials needed a second attempt** because the task's verifier could not
  download its uv, and the failed downloads were slow to fail: 3.1 worker-hours went to
  everything around the loop (container start, upload, verifier, bootstrap waits). 10
  rollouts stayed ungraded after the retry.
- **The machine was not idle**: one-minute load average median 13, peak 125, the run's own
  containers included.

Both were then fixed. The verifiers' uv is cached on the host once and copied into the
container before a verifier runs (`dcb44fa`; validated in real trials of both agents, in one
of which the task's own install line failed exactly as before and the verifier was graded
anyway). And the default profile now takes, among the committed train and validation tasks
that the loop's harnesses failed in at least a third of their study draws, the two fastest
of each, plus the first four test tasks (`48a78f5`).

<!-- MINI-TIMED -->
The profile as it ships was then timed once, alone, on an otherwise idle machine
([`records/mini`](records/mini/)):

| | |
| --- | --- |
| Tasks | 2 train / 2 val / 4 test, two generations |
| Wall-clock, evolve + freeze + eval | **86 minutes** (05:47–07:13; one-minute load average median 6.7, peak 10.8) |
| Rollouts | 24, mean 358 s; 5 ran out of steps or time; 0 ungraded, 0 retried |
| Tokens | 3.89 M input / 149 k output, of which the improver 13 k / 3.6 k |
| The loop | one failure family in generation 1, its child tied the parent; the improver rewrote itself before generation 2, whose two children tied it too — stall, stall |
| Test split | seed 3/4, final 3/4: the same harness, the same result |

That is the default run: about an hour and a half on an idle laptop, every rollout
graded, nothing retried — and no improvement, which is what two generations on a
two-task validation split can honestly produce: all three children tied their parent
(point 5).
<!-- /MINI-TIMED -->

## What the study changed in nanoRSI

The fixed loop is not the improver's to change; when it is the problem, that is a
finding and it is fixed in the open. In order:

| Commit | What the study showed | What changed |
| --- | --- | --- |
| `59697f1` | A verifier whose `uv` bootstrap was reset read as a zero for every agent alike. | One fresh trial after an infrastructure failure; a graded trial is never repeated. |
| `363616f` | A rate limit that lasted minutes killed rollouts at their second step. | The client waits out 429/5xx for up to three minutes. |
| `1317f0f` | 34 % of replies were rejected: half of them the model's native tool-call syntax, a fifth real newlines inside JSON strings, a tenth unescaped quotes. A rejected reply shown again taught the next one. A prescription that broke the contract cost a child. | `parse_action` reads what models actually produce (recovers 885 of the 1,463 real malformed replies; 1,500 accepted replies unchanged); a rejected reply is kept in the trajectory but never echoed; a prescription is checked in full and sent back once. |
| `181b4d3` | Two rollouts died on an SSL error from the endpoint and the zero went against the seed; three were ended by Harbor's limit with no step count recorded (read at the time as a container that had stopped answering — see the re-measurement section). | An endpoint failure is ungraded; every command is bounded by `timeout` inside the container. |
| `8c2099d` | The reference line's holdout job ran through a closed lid: containers froze mid-trial and a verifier graded what was left. | A trial during which the host slept is an infrastructure failure. |
| `f13a10d` | The study profile takes hours, not the two the README promised: 4.3–4.5 with the two arms side by side, about 3.3 for one arm alone. | A `mini` profile is the default; durations are stated as measured. |
| `40a53a5` | The re-measurement voided a finished rollout: the verifier's bootstrap ran inside Harbor's time limit for the agent and past it. | The bootstrap is bounded by the time left; the sleep marker is filed however the trial ends. |
| `f5a7735` | Four trials ended at the limit with no trace of what the agent was doing. | Every wait is bounded — a model call by five minutes and by the time left, a command by its limit, an upload by three minutes — and every step writes a line to `agent/nano-trace.log`. |
| `3fbcee9` → `2fc30b1` | A rule "a trial with no recorded step is not a score" was written and withdrawn within the hour: 27 scored ledger rows carry no step count and four of them are passes. | Reverted before it touched a run; the ledgers stay as they ran. |
| `e3a7d49` | Zero step counts in the ledgers are rollouts ended mid-turn, not rollouts that never acted. | A command ends by the agent's deadline and a model call is cut just past it; the loop ends the rollout as `time budget reached` with its record written. |
| `d5a2d37` | The reference agent's trials died before its agent started: Terminus-2 installs tmux itself inside Harbor's two-minute budget, which on this machine it outran — 14 of 20 holdout trials, and 2 of 3 while the host was awake. | tmux is installed before Harbor's own setup, with retries; the holdout reference was re-run with it. |
| `dcb44fa` | 17 of the 48 trials of the first default profile needed a second attempt, and 10 stayed ungraded: a task's verifier could not download the `uv` its own test script installs, and the failed downloads were slow to fail. | The `uv` of each pinned version is downloaded once on the host, checked against its published SHA-256 and copied into the container before the verifier runs. No task file is modified. |
| `48a78f5` | That profile took 4 h 44 min, not the two hours the README promised. | The default profile is 2 train / 2 val / 4 test tasks, two generations: 86 minutes, measured once. |
| `8187a1c` | The reference line's top-up: a trial that passed all six of its tests was left ungraded over a package-manager lock warning beside them, and an agent that Harbor's limit cut off raised past the line that prepares the verifier's uv, so its verifier found none (2 of 10 trials). No published score is affected — among the study's 371 Harbor trials, the one passing trial with a marker was a superseded first attempt. | A pass is graded whatever else its logs say; the reference agent's verifier is prepared however its agent ends. |

The study's own numbers were produced by `dea1cca` (arms) and `363616f` (holdout) and
are published as they ran.

## Budgets

<!-- BUDGET -->
### Budgets
| Run | Code | Workers | Rollouts | Unfinished | Ungraded | Improver calls | Input / output tokens | Minutes |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| recursive | dea1cca | 3 | 98 | 29 | 5 | 11 | 12.93 M / 536 k | 267 |
| iterative | dea1cca | 3 | 98 | 26 | 8 | 9 | 11.44 M / 484 k | 256 |
| holdout | 363616f | 3 | 60 | 22 | 1 | 0 | 10.60 M / 508 k | 148 |
| seed-tolerant | 8c2099d | 3 | 16 | 5 | 4 | 0 | 1.37 M / 58 k | 70 |
| mini-4-4-6 | d5a2d37 | 3 | 48 | 14 | 10 | 7 | 7.69 M / 371 k | 285 |
| mini | 48a78f5 | 3 | 24 | 5 | 0 | 6 | 3.89 M / 149 k | 86 |
| terminus2-test | 363616f / 8c2099d | 3 | 13 | — | 5 | — | — | 61 |
| terminus2-holdout | d5a2d37 | 3 | 22 | — | 10 | — | — | 162 |
| terminus2-holdout-rest | 48a78f5 | 3 | 10 | — | 4 | — | — | 76 |
| terminus2-holdout-rest2 | 8187a1c | 2 | 4 | — | 2 | — | — | 85 |
<!-- /BUDGET -->

## Files

```
collect.py            regenerates every table above from the ledgers; exit 1 if a chain is broken
terminus2_grade.py    the reference agent's trials under nanoRSI's grading rule
split.json            the committed split with every chosen task's health row and the rejected tasks
health.json           the health check: reference solution and verifier of each candidate task
mini.json             wall-clock and load of the default-profile run
mini-4-4-6.json       the same for the first, larger default profile
seed-tolerant.json    the seed re-measurement's code, workers and conditions
runs.json             code, workers and order of every run
terminus2-*.json      the reference agent's grades per task (reward, or the reason it is ungraded)
records/<run>/
  ledger.jsonl        byte-exact copy of the run's ledger (hash chain over local paths)
  report.md, report.json   nanoRSI's own derived report
  nanorsi.toml        the run's configuration (key path replaced by a placeholder)
  harbor_config.yaml  the Harbor job config
  harness.final/      the frozen harness
  improver/*.md       every improver call: system prompt, user prompt, reply
  trajectories/*.md   every rollout's transcript, named <label>__<task>.md — except that the two
                      tokens the task `sanitize-git-repo` plants are written `hf_<masked>`: GitHub
                      refuses a push that spells them out, and they are that task's own fixtures
```

## Reproduce

```bash
# prerequisites: Docker running, `uv tool install harbor`, task images present
# (see ../../benchmarks/terminal_bench/README.md), a key file outside the repository
python examples/benchmarks/terminal_bench/prepare.py prepare ./tb-recursive --profile nano \
  --mode recursive --model YOUR_MODEL --base-url https://HOST/v1 --api-key-file ~/.nanorsi/keys/provider.key
nanorsi doctor --workspace ./tb-recursive --check-model
nanorsi evolve --workspace ./tb-recursive && nanorsi freeze --workspace ./tb-recursive \
  && nanorsi eval --workspace ./tb-recursive && nanorsi verify --workspace ./tb-recursive

# the control arm: the same with --mode iterative
# the transfer test: --profile holdout, then
nanorsi eval --workspace ./tb-holdout --harness evolved=./tb-recursive/harness.final --harness seed=./tb-recursive/harness

# this document's tables, from the published records
python examples/results/terminal-bench-v0.6/collect.py
```

A rerun will not reproduce these numbers draw for draw — point 5 above is about that. It
will reproduce the shape: the same split, the same seed harness, the same budgets, and
a ledger that can be verified the same way.
