# Minimal RSI: the v0.6 design

Status: implemented on the core; the controlled Terminal-Bench study has been run and is
published, with its ledgers, at [`examples/results/terminal-bench-v0.6/`](../../examples/results/terminal-bench-v0.6/)
(summarised in section 8).
This document records why v0.5 was replaced, what v0.6 claims and does not claim, and
the protocol every reported number has to pass.

## 1. Why v0.5 was not recursive self-improvement

v0.5 reimplemented the Harness² recursion faithfully and was measured against the
paper's own code on the paper's own benchmark, with the same models and judge
([three rounds on LAB](../../examples/results/harness2-lab-nanorsi/README.md)). The
implementation was sound; the shape had four structural problems.

| # | Problem | Evidence |
| --- | --- | --- |
| 1 | The selection signal was an opinion. Adoption was decided by a model comparing trajectories "under matched configuration", with no ground truth. | Round 2: 2 of 5 `mitigates` verdicts pointed at a lower score, and 3 of 3 `neutral` verdicts missed a real gain. |
| 2 | There was no generation. Each task got its own one-shot propose/probe/compose pass; no improved system carried into a next round. | `recursion.py`: per-task `base → INV/DOM → compose → final`; nothing survives except a lesson line. |
| 3 | The improver was outside the improved surface. Its prompts were source code. | `propose.py`, `probe.py`, `select.py`. |
| 4 | The evaluation was not one the field recognises as an RSI benchmark, and its base was near ceiling. | LAB appears in 3 of the 241 papers in our notes; base 0.85–0.87 partial. |

The one mechanism that did work — rescuing visibly broken runs — needs no judgement of
quality, which is exactly what the contrast gate could not supply.

## 2. What v0.6 claims

**Definition.** A system `S` = an agent harness plus the improver's own instructions,
all in one editable tree. Each generation: run `S` on the train split, have the
improver diagnose the failures (train rollouts plus the parent's own earlier validation
rollouts, already paid for — with eight train tasks the train split alone can be all
passes while validation still fails; test rollouts are never shown) and prescribe
children, score the parent and every valid child on the val split in the same session,
keep a child only if it passes strictly more val tasks than its parent. The improved `S`
is both the next performer and the next improver. Every improver call is filed as a
transcript (`.nanorsi/improver/`): what it read and what it answered.

**What makes it recursive rather than iterative.** `improver/improver.md` and
`improver/lessons.md` are editable by the improver itself from the record of which
hypotheses survived validation. In `iterative` mode they stay as seeded. That control
is the whole point: if recursive ≈ iterative, that is the finding.

**What it does not claim.** General RSI, accelerating returns, or gains that survive
every benchmark. The loop is monotone on validation by construction; whether the gain
transfers to held-out tasks is an empirical question answered once per run.

## 3. Shape

```
nanorsi/  (14 modules, ~1,850 lines, standard library only)
  agent.py     the built-in terminal agent — the "self"; fixed loop, editable knobs and text
  improve.py   diagnose → prescribe → self-edit, three structured calls in one reply grammar
  evolve.py    generations: evidence, children, same-session validation, archive, resume
  scoring.py   objective scores through the workspace evaluator; the test split is scored once
  harness.py   the editable surface and its validation (text, policy schema, improver files)
  ledger / model / runner / tasks / config / report / cli / templates
examples/benchmarks/terminal_bench/
  the benchmark adapter: Harbor agent, command runner, fixed splits, health check
```

The loop code is fixed. Everything the improver changes is a readable diff of text or
of `policy.toml` (step limit, output truncation, condensation window, verification
nudge, loop detection, periodic reminder). Nothing the model writes is executed by the
loop.

## 4. Benchmark: Terminal-Bench 2.0

Across the 241 RSI papers in `docs/research/notes/`, the benchmarks that appear are:
SWE-bench 22, ALFWorld 17, AIME 17, **Terminal-Bench 14**, WebShop 8, AppWorld 7,
LiveCodeBench 6, ScienceWorld 6, BFCL 5. Terminal-Bench was chosen because

- every task ships its own tests — the reward is programmatic, which is precisely the
  signal v0.5 lacked;
- harness sensitivity is an industry result there: with one model held fixed, harness
  work alone moved Terminal-Bench 2.0 from 52.8 % to 66.5 % (LangChain, gpt-5.2-codex);
- it runs on one laptop: Docker, 89 tasks, 50 of the 57 measured images under 0.5 GB.

SWE-bench Verified, the most cited benchmark in the notes, needs 1 GB+ of environment
image per instance and was out of reach of this machine's free disk.

### Splits

Terminal-Bench 2.0 has a single test split of 89 tasks and no official train split, so
the split is ours and published:

1. **Health check first.** Each candidate task's own reference solution is run once on
   the machine that will run the study (`health.py`). Only tasks with reward 1 are
   eligible — a task that cannot grade its own solution cannot grade an agent.
2. **Fixed draw.** Among healthy tasks with an agent timeout of at most 900 s,
   train / val / test are drawn by a seeded, category-stratified order
   (`prepare.py draw-splits`); the result is committed under `splits/`.
3. **Holdout.** Every healthy task outside train/val/test is a holdout the loop never
   touches, scored afterwards with `nanorsi eval --harness evolved=DIR`. Tasks the health
   check rejected are listed in the split file and never scored: their reference solution
   fails on this machine, so they would read as a harness failure for every harness.

| Profile | train | val | test | Generations | Wall-clock on the pilot machine, 3 workers |
| --- | ---: | ---: | ---: | ---: | --- |
| `mini` (default) | 2 | 2 | 4 | 2 | 86 min, measured once on an idle machine (a first version twice as large took 4 h 44 min) |
| `nano` — the study profile | 8 | 6 | 10 | 3 | 4.3–4.5 h with the two arms side by side; ≈ 3.3 h alone, derived |
| `holdout` | — | — | the 20 healthy tasks outside every split | — | ≈ 50 min per harness; the transfer test |

A finished rollout takes about three minutes; one that runs out of its 60 steps or its
time budget takes eleven, and more than a quarter do — that is what sets the pace. The
`mini` profile takes, among the committed train and validation tasks that the loop's
harnesses failed in at least a third of their study draws, the two fastest of each, plus
the first four committed test tasks: it is for watching the loop run end to end, not for
measuring it.

### Running Terminal-Bench on this network

Measured facts from the pilot, each with its mitigation (no task file is modified):

| Fact | Mitigation |
| --- | --- |
| All 89 prebuilt images are amd64-only. | Rosetta emulation in Docker Desktop; ≈ 1.8× CPU on a pure-Python loop. |
| Docker Hub returns 429 to anonymous pulls; the limit is shared on this IP. | Pre-pull through a mirror and tag with the official name. |
| Container egress to GitHub asset hosts is reset intermittently; the host reaches them through its own proxy. | A per-job Harbor config gives task containers the host proxy; package mirrors stay direct. |
| Every test script installs `uv` from astral.sh/GitHub at verify time; a failed download voids the trial and used to read as zero. | The `uv` of each pinned version is downloaded once on the host (`seed_uv.py`) and copied into the container before the verifier runs; a trial whose verifier still could not run is left ungraded, never zero. |

## 5. Protocol for every reported number

- **Arms**, same seed harness, same splits, same budgets: `recursive` (improver may
  rewrite itself), `iterative` (improver frozen), and the seed harness itself.
- **Selection** uses val only; the parent is re-measured in the same session as its
  children; a child must be strictly better on the tasks graded for both.
- **Test** is scored once per harness after `freeze`. Report the mean, a percentile
  bootstrap band over tasks, and the paired win/tie/loss against the seed.
- **Noise is measured, not assumed.** On the smoke benchmark the same harness scored
  0.5 and 1.0 on the same task in consecutive draws; agent calls therefore run at
  temperature 0, and val has several tasks rather than one.
- **Published with the result**: the ledger, the accepted edits as a readable list, the
  improver's own rewrites, budgets (rollouts, improver calls, tokens, wall time), and
  the list of tasks excluded by the health check.

## 6. Pilot measurements (2026-12-17/18, one M1 Pro, GLM-5.3)

| Measurement | Value |
| --- | --- |
| Official Terminus-2 + GLM-5.3 on six short Terminal-Bench 2.0 tasks, 3 workers | 5 / 6 passed; 16 min for the whole job |
| Per rollout on those tasks | 4–9 steps; ≈ 20 k input tokens (≈ 80 % cached), ≈ 6 k output; 2–4 min wall |
| nanoRSI v0.6 on the eight-task smoke benchmark, 2 generations, recursive | 22 rollouts, 5 improver calls, 142 k input / 10.6 k output tokens; evolve 209 s, test 100 s |

In the smoke run the improver's first prescription (an always-on format reminder) tied
the re-measured parent and was rejected; it then rewrote its own instructions
("an always-on instruction is probably the wrong shape for a minority lapse"; "a tied
score is a rejection; do not re-prescribe the same edit hoping for a better draw") and
prescribed a different mechanism, a periodic reminder in `policy.toml`, which was
adopted. That is the recursion operating as designed on a real model. It is a
mechanism demonstration on a toy benchmark and is not evidence of anything.

A dress rehearsal on three short Terminal-Bench tasks (one train, two validation, one
test; two generations; the same code the study runs) showed three things the offline
tests could not:

- The whole lifecycle runs on the real benchmark: 12 rollouts, every one graded by its
  task's own tests, 52 ledger events verified, 25 minutes at two workers on a loaded
  machine.
- **Single draws are noisy even at temperature 0.** The same seed harness passed
  `log-summary-date-ranges` in two draws and failed it in a third. The failure was the
  agent's, not the infrastructure's: it invented a reference date, ended with `done`
  after seven steps while its own recount contradicted its output. A one-draw
  validation split therefore measures luck as well as harness quality.
- Given that failure, the improver quoted both mechanisms from the transcript and
  prescribed two valid children; it also rewrote its own instructions to stop treating
  "no quotable failure" as a dead end. Neither child could be adopted, because the
  parent already passed every validation task: a child that fixes the failure it was
  prescribed for earns no credit unless a validation task shows the same failure.

## 7. Open questions the study set out to answer

1. Does the evolved harness beat the seed on held-out Terminal-Bench tasks, and by how
   much against the measured noise band?
2. Does `recursive` differ from `iterative` at equal budget?
3. How does the evolved nanoRSI agent compare with the official Terminus-2 harness on
   the same model and tasks (the strawman check)?
4. Where does the loop stall — and are stalls honest (no better child exists at this
   budget) or an artefact of single-draw validation?
5. The evidence/selection split: with six validation tasks, a harness that fixes a
   train failure is invisible unless validation fails the same way. Should the failed
   train tasks be re-run under a child as a "fix confirmed" check, on top of a
   non-regression test on validation? That trades a sharper signal for a stronger
   pull toward the tasks the improver has already read.

## 8. The study: what it answered

Two arms on the committed split, side by side, three generations each; the frozen
harnesses then scored once on the twenty healthy tasks outside every split; Harbor's
own Terminus-2 with the same model as the reference line. Everything is in
[`examples/results/terminal-bench-v0.6/`](../../examples/results/terminal-bench-v0.6/).

| Question | Answer |
| --- | --- |
| 1. Does the evolved harness beat the seed on held-out tasks? | Each final passed four more tasks than its seed out of about thirty, in one draw each (`iterative` 6 wins / 2 losses, `recursive` 4 / 1; sign test p = 0.29 and 0.38). Only the recursive harness's holdout gain clears its own bootstrap band (+21 pp, +5 to +42), and it does not on the test split (−11 pp). Consistent with a modest transfer; not established. |
| 2. Does `recursive` differ from `iterative`? | Not separable: +30 pp for iterative on the test split, −10 pp on the holdout, both inside their bands. And the recursion was barely exercised — both adoptions came in generation 1, before any self-edit; the recursive improver rewrote itself in generations 2 and 3 and both stalled, so no rewrite survived. Three generations under a strict gate do not price the recursion. |
| 3. Against the official Terminus-2? | Terminus-2 passed 7 of the 9 test tasks and 7 of the 19 holdout tasks it was graded on. On the test tasks it is ahead of both seed draws (25–33 pp, no win for the seed) and the iterative final ties it on all nine (0 / 9 / 0); on the holdout it is behind the seed (10.5 pp; 2 wins / 17 ties / 0 losses for the seed) and further behind both evolved harnesses (21 and 32 pp). One harness, one model, two samples of tasks, opposite orders against the same seed: a calibration, not a ranking. |
| 4. Where does the loop stall, and are stalls honest? | After generation 1, everywhere. Of eight second- and third-generation children, none beat its re-measured parent: six tied it exactly, two lost by one task. Whether a better child existed is not something a six-task validation split with single draws can say. |
| 5. The evidence/selection split | Confirmed as a limit: the recursive arm's seed passed all eight train tasks in its first generation, so the diagnosis ran on validation failures alone. Not changed; a "fix confirmed" re-run of failed train tasks remains the candidate. |

Three things the study changed in the design's own instruments, each because the fixed
loop turned out to be the problem: the reply parser now reads what models produce
instead of rejecting a third of it; every command is bounded inside the container and
every turn ends inside the agent's budget; and a rollout the endpoint failed, a trial
the host slept through, or a verifier that could not run is ungraded, never zero.

What a next study needs, by this one's evidence: more generations, so the recursion is
exercised before it is priced; repeated draws per harness on validation, so that
adoption is not decided against one low draw of the parent; and a validation split
large enough that one task is not the whole margin.

