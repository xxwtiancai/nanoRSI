# Minimal RSI: the v0.7 design

**Current evidence.** The [published v0.7 experiment](../../examples/results/terminal-bench-v0.7/)
used a separate four-task test split. Its [ledger](../../examples/results/terminal-bench-v0.7/ledger.jsonl)
and [offline replay](../../replay.py) cover that run.
The original pilot in section 6 used a different protocol and remains a historical
record. See the [kernel specification](../specification.md) for current behavior.

**Historical context for the original pilot, 19 December 2026.** The initial
implementation passed 83 offline tests on Python 3.11, 3.12 and 3.13. A fresh
wheel installation completed the lifecycle against a local stub endpoint. A
29.5-minute smoke run on two real Terminal-Bench tasks exposed two issues in
one round. The analyst kept running after reporting, and the noise band
collapsed at k = 1. The seed passed every task, leaving no room to measure a gain.

Section 6 preserves the original pilot protocol and the first stopped attempt.
The second attempt also stopped (21:16–22:21 that day). The host loop received
the harness's container path and could read neither its prompts nor its settings.
All real trials up to that point used default settings and omitted the prompt
files. This invalidated both baselines and the one candidate measurement. The
path fix gained a [regression test](../../tests/test_tb_harbor_agent.py#L142-L164).
At that point the corrected seed had yet to be measured on the original evolve set.

This document records why v0.6 was replaced, what v0.7 is and is not, where it departs
from the method it reimplements, and the protocol every reported number has to pass.

## 1. Why v0.6 was replaced

The v0.6 study ([its record](../../examples/results/terminal-bench-v0.6/)) ran a whole
loop on Terminal-Bench 2.0 and could not show an improvement. An audit of that run, after
it was published, found five reasons — each a design choice and not a bug:

1. After 32 steps the agent's condensed digest kept only each step's `[exit N]` stamp, so
   every long task lost its earlier results. Rollouts longer than that passed 28–40 %;
   shorter ones 80–84 % (a correlation: the same commands were repeated at 1 % before and
   after, so the cause was never isolated by an A/B).
2. The improver was shown a tenth of the evidence: 8 steps of a 20-step failure.
3. Every one of the 13 accepted edits was a one-line reminder, while most failures were the
   tasks' own ambiguity.
4. The default profile's two-task validation split, with the parent at 2/2, could not
   resolve anything.
5. An improver self-edit was thrown away on every stall, so recursion could not compound.

Patching any one of them leaves the others. The design was replaced instead.

## 2. What v0.7 is

A minimal reimplementation of **RRSI** — Regularized Recursive Self-Improvement of Agent
Harnesses (Xia et al., arXiv 2609.24972, ICLR 2027; Apache-2.0 at
`github.com/google-research/rrsi`) — chosen after a survey of the open-source systems that
report a real gain with the model frozen. RRSI evolves a terminal agent's harness on
Terminal-Bench 2.1 and reports 74.2 → 80.2 with Claude Opus 4.8 and 64.6 → 78.7 with
Gemini 3.5 Flash (the authors' numbers, not reproduced here), keeps a gain out of
distribution on SWE-bench Verified (+1.8 / +2.2), and its regularizers aim at exactly what
the v0.6 audit found. Its published run is 7,000+ rollouts over 20 rounds and its three
search roles hard-code a Vertex client; neither fits one laptop, so what is reimplemented
is its *method*, at a scale this machine can measure, and nothing here is a reproduction
of its numbers.

The original design aimed for a small standard-library implementation auditable
through one ledger. The [architecture tests](../../tests/test_architecture.py) enforce
the size limits. The published experiment leaves repeatability open.

## 3. The shape

- **The model is frozen; the harness is a directory.** `agent.py` holds the loop and
  defines `run(ctx)`; beside it are the prompts, `policy.toml` and whatever skills or
  scripts the loop reads. The core holds no agent loop of its own. The search may rewrite
  any of it, code included — the edit space v0.6 did not have.
- **The proposer's rulebook is outside the harness.** `search/constitution.md` says how
  work is judged, the hard rules and the levers; `search/briefs.md` gives each role its
  paragraph about the task domain. The proposer cannot edit them.
- **One round** (Algorithm 1 of the paper):
  1. *Analyse.* The incumbent's own last evaluation — it is not measured again — is
     rendered into traces: the worst trial of the lowest-scoring tasks and the best of the
     highest. A read-only digester reads each through one lens (`failure`,
     `capability_gap`, `success`) and returns a digest with verbatim quotes; the analyst
     dispatches them and reports named failure modes, capability gaps and success habits.
  2. *Direct.* The edit budget anneals from several edits a candidate to one. A run that
     has not moved by more than the noise band for `stall_window` rounds reserves
     candidate slots for components never yet measured. Components with no positive gain
     in the last `prune_window` rounds are listed with the machinery they left behind.
  3. *Draft.* Each candidate is written on a copy of the incumbent by a coding agent whose
     files are jailed to that copy, which may read every trace, and which ends with `done`
     and every edit tagged — component, failure mode, predicted tasks, a retroactive
     check. A tag is kept only where the diff carries a sign of it. The critic refuses, by
     a model-free precheck, any credential, any reference to the verifier or the run's own
     state, and the name of an evolve-set task; by review, task knowledge, a disabled
     safety mechanism, undeclared edits and unbounded work. Several edits with separate
     declarations are allowed within budget. A refusal returns the current draft and review
     to the proposer for up to five repairs. A subprocess dry run checks that the candidate
     imports, starts and ends.
  4. *Measure.* Every surviving candidate runs the whole evolve set, `k` trials a task.
  5. *Select* (Algorithm 2). With ΔS = S′ − S and ΔC the relative change in tokens per
     trial, a candidate is admissible when S′ ≥ S* − δ and

     ```text
     ΔC ≤ beta0 + beta1 · ΔS                when ΔS > δ
     w_s · ΔS − w_c · ΔC + w_n · ν > 0      otherwise
     ```

     S* is the best incumbent score the run has ever had; ν counts structural components
     (client tool, skill, memory, subagent) the incumbent has never had an accepted edit
     on. The admissible candidate with the highest S′ wins; when none is, the incumbent
     stays.
- **The seed loop** is the v0.6 agent moved into the template, with its digest fixed: an
  older step now keeps its first line of output beside its command.

## 4. Where it departs from RRSI

| RRSI | nanoRSI v0.7 | Why |
| --- | --- | --- |
| A trial with no verdict counts 0 with the full denominator | It is run again once, then left out of both sums; more than 20 % missing makes an evaluation invalid | On one laptop a verifier that could not be installed says nothing about the harness that ran |
| Terminal-Bench 2.1 with 89 tasks and two trials each | Terminal-Bench 2.0 subsets with the same fixed coding preset or opt-in calibration | The fixed 0.017 is a reference setting. Its statistical interpretation depends on the evaluation size. See [calibration](../specification.md#scores-and-honesty). |
| Liveness on a couple of real tasks | A dry run: import, start and end, under a hard timeout | No evaluation is spent on a candidate that cannot run |
| A Python package edited in a git worktree per candidate | One directory; `agent.py` the one imported Python file; candidates as directory copies | A worktree per candidate and a multi-file package are more than a minimal loop needs |
| An attribution scoreboard fed back to the proposer; domain guards | Neither, yet | Neither has been missed at this scale; both have a place in the edit event |

The current [coding configuration](https://github.com/google-research/rrsi/blob/59cfe48/domains/coding/rrsi.json)
provides the selection constants. Earlier pilot settings in section 6 describe the original experiments.

## 5. What an open edit space costs, and what bounds it

A candidate's code runs with the rights of the process — on the host, for the local
runner, and in Harbor's own process for Terminal-Bench. That is the price of letting the
search change the loop itself, and it is accepted deliberately. What stands between a bad
candidate and the run:

- the critic's precheck and review happen before a single trial is spent;
- the dry run is a subprocess with a hard timeout, and neither the model nor the shell
  answers a loop after its time budget;
- only the endpoint's own giving up leaves a trial ungraded — a loop that reports a model
  failure the endpoint did not have is graded zero — and a candidate's crash is zero;
- nothing the search writes may name a task of the evolve set, reference the verifier or
  keep what one trial saw for the next;
- the run is bounded by `max_rollouts`, `max_calls` and `max_seconds`, reserved before
  they are spent.

A candidate can still delete files under the workspace it runs in. The workspace is a
directory made for the run; nothing else in it is promised to survive.

## 6. The pilot on Terminal-Bench 2.0, pre-registered

The user's instruction for this step: get the small-scope validation right first, and
start the full validation set only once an effect is confirmed. The pilot below is fixed
before it runs; its outcome is reported against the rule in this section whatever it is.

- **Machine and model.** One M1 Pro laptop, GLM-5.3 as policy and as every search role,
  Harbor 0.28.0, three workers (the endpoint rate-limits past six to eight concurrent
  calls).
- **Evolve set (8 tasks).** Chosen from the v0.6 records for speed and for headroom — the
  seed harness passes them sometimes or never: `kv-store-grpc`, `db-wal-recovery`,
  `regex-log`, `polyglot-c-py`, `password-recovery`, `cancel-async-tasks`,
  `sanitize-git-repo`, `git-multibranch` (median rollout 158–450 s there).
- **Held-out set (11 tasks).** The fast tasks of the v0.6 holdout split, which no search
  has touched, chosen by speed alone and not by outcome: val `modernize-scientific-stack`,
  `openssl-selfsigned-cert`, `git-leak-recovery`; test `fix-git`, `pypi-server`,
  `vulnerable-secret`, `headless-terminal`, `configure-git-webserver`,
  `largest-eigenval`, `raman-fitting`, `pytorch-model-cli`.
- **Search.** T = 3 rounds, k = 2 trials a task, m = 2 candidates a round, the seed
  harness of `examples/benchmarks/terminal_bench/harness/`, δ calibrated at the baseline
  with z = 2, the edit budget annealing 4 → 1, `fail_traces` 8. Caps for the search
  itself: 200 rollouts and 120 search-role calls — a call is one invocation of a role (a
  digester, the analyst, a proposer attempt, a critic), not one model request. The
  held-out measurement that follows has its own 88 rollouts.
- **Measurement.** After `freeze`, the seed and the standing harness are each scored once
  on the 11 held-out tasks with 4 trials a task (44 trials each), on the same split, in
  the same session.
- **Decision rule.** With S the held-out score over trials and δ_H = 2 · √2 · sd, where sd
  is estimated from the seed's own held-out trials as in section 4: the effect is
  *confirmed* when S_final − S_seed ≥ δ_H, *refuted* when S_final ≤ S_seed − δ_H, and
  *not resolved at this scale* in between. The per-task table of both harnesses is
  published either way. If the seed saturates the held-out set (no task left to gain), the
  pilot reports that and measures nothing else.
- **What this scale can see.** With 11 tasks and 4 trials, δ_H is about 0.17 when half the
  tasks are uncertain and smaller when they are not: a gain of roughly seven trials in
  forty-four. A smaller gain will read as *not resolved*, which is a statement about the
  pilot and not about the method.
- **The first attempt, stopped.** The pilot was started at 20:04 on 2026-12-19 and stopped
  at 20:43 — after its baseline and the first round's analysis, before any candidate was
  measured — when the analyst's report showed a baseline trial that the verifier had
  failed for a network reason: the task's own test installs a package with `apt`, the
  mirror answered 502, and the test stopped before its first check. That is a zero against
  the network, not against the harness, so the adapter now leaves such a trial ungraded
  and gives it one fresh trial — only when the failed fetch is inside the tests; a fetch
  failure in the test script's preamble, in front of a genuine zero, is graded as it
  stands. The stopped run is kept unmeasured and published with the pilot. What had been
  seen before the restart: the seed's baseline on the evolve set (S = 0.5625 over 16
  trials, δ = 0.177) and nothing of any candidate or of the held-out set. No task,
  parameter or rule was changed after that, and the pilot was started again from a new
  workspace with the split and the settings pre-registered above. A trial that is re-drawn
  can only replace a failure (a pass is never voided), so re-draws nudge a score upward;
  the pilot publishes how many trials each evaluation re-drew.
- **What was known about the held-out tasks before the pilot ran** (recorded on
  2026-12-19, from the published v0.6 record, before the first pilot trial): in that
  study's single draw the seed harness passed 7 of the 11 and failed
  `configure-git-webserver`, `largest-eigenval`, `raman-fitting` and `pytorch-model-cli`.
  The headroom on the held-out set is therefore four tasks, and the set is kept as
  pre-registered — re-drawing it after looking at outcomes would be choosing a test the
  method is likely to pass.

A fresh full validation starts again from the seed harness and the committed split; the
pilot's evolved harness is not its starting point, so the tasks the pilot evolved on are
not carried into it.

## 7. Protocol for every reported number

- Every count comes from a ledger by script, never from a table read by eye; every
  duration is measured and says where it was measured, and anything derived says so.
- The seed, the split and the evolve settings are pinned in the ledger's first event; the
  held-out split is scored once per harness and never read by the search.
- All of it is published with the numbers: every stall, every candidate refused at a gate,
  every trial left ungraded, the transcripts of the proposer, analyst and critic, the
  budget spent and the wall clock.
- A candidate's code is model-written and is run as such; the pilot publishes what it
  wrote.
- No Terminal-Bench number goes into the README before its ledger, budget and excluded
  tasks are published beside it.
