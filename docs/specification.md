# nanoRSI Kernel Specification (v0.7)

nanoRSI v0.7 is a minimal reimplementation of RRSI (Regularized Recursive
Self-Improvement of Agent Harnesses, arXiv 2609.24972). The model stays frozen; a
*search* rewrites the harness — the loop's code, its prompts, its settings, its skills —
and regularizers keep that search from memorising the tasks it is measured on. Each round
analyses the incumbent's own evaluation, drafts candidates, screens them before anything
is measured, measures them on the whole evolve set, and keeps one only if it clears a
noise-adjusted floor and a cost rule. Python 3.11+ and the standard library are the whole
runtime.

A candidate's code runs with the rights of the process. That is the price of an open edit
space: the critic screens for what would abuse it, the dry run and the time budget bound
what a broken candidate can cost, and nothing outside the run directory is promised to
survive it. Local execution is trusted; this is not a sandbox.

## Reading order

The core fits in 2,500 lines across 18 modules, plus the package initializer.

1. `ledger.py` — what is true: an append-only, hash-chained event log.
2. `session.py` — what may be spent: reservations, and the limits they are checked against.
3. `harness.py` — what may be edited: a directory, validated, diffed, loaded.
4. `runner.py` — who acts: one rollout of a candidate's `run(ctx)`.
5. `evaluate.py`, `tasks.py` — how trials become a score, and which split may be read when.
6. `history.py`, `select.py` — the regularizers: the edit budget, the history's summaries, the selection rule.
7. `jsonloop.py`, `analyze.py`, `propose.py`, `critic.py` — who searches: the roles and their gates.
8. `evolve.py` — how rounds connect: baseline, draft, measure, select, resume.
9. `model.py`, `config.py` — the seams: any chat endpoint, one validated TOML.
10. `report.py`, `cli.py`, `templates.py` — how a run is read and started.

## Module map

| Module | Responsibility |
| --- | --- |
| `src/nanorsi/__init__.py` | Version |
| `src/nanorsi/cli.py` | `demo`, `run`, `new`, `configure`, `evolve`, `freeze`, `eval`, `report`, `verify`, `doctor`; pins the seed and the splits in the ledger |
| `src/nanorsi/config.py` | One validated TOML: experiment, `[evolve]` (the search's hyperparameters), model, runner, budget, harness root, task manifest, evaluator, the search's briefs and constitution |
| `src/nanorsi/ledger.py` | Append-only hash-chained event ledger; `verify`; usage totals by initiation; freeze state; chain field names are reserved |
| `src/nanorsi/session.py` | One workspace's ledger, model and budget: a rollout or a search-role invocation is reserved before it starts and recorded however it ends |
| `src/nanorsi/model.py` | Standard-library chat-completions client with bounded retries and a deadline; the run-ending errors (`ModelError`, `SearchFailed`, `BudgetExhausted`) |
| `src/nanorsi/harness.py` | The editable harness as `{relative path: text}`: read, write, digest, validate (an entry that compiles, editable kinds, a size a context can hold), diff, load `agent.py` |
| `src/nanorsi/runner.py` | One rollout: `Context` (`instruction`, `harness_dir`, `time_budget_s`, `model`, `shell`, `note`, `script_dir`) and `run(ctx)`; endpoint failure, crash and timeout told apart; the dry run; the external `command` runner |
| `src/nanorsi/tasks.py` | Task manifest with the fixed train / val / test split and an optional holdout |
| `src/nanorsi/evaluate.py` | `Evaluate(H, D, k)`: k trials per task, S and C over graded trials, missing trials retried then left out, an evaluation invalid past `max_missing_frac`; val, test and holdout scored once after a freeze |
| `src/nanorsi/history.py` | The component vocabulary K and its structural subset; tags validated against the diff; the annealed edit budget; tried set, yield, prune set, stall flag, exploration text, the compact view the proposer reads |
| `src/nanorsi/select.py` | Algorithm 2 as pure functions: the cost rule, the floor, admissibility, the argmax, the calibration of the noise band |
| `src/nanorsi/jsonloop.py` | The JSON-action loop every search role runs on; lenient object extraction; reading windows; a tool may end the loop |
| `src/nanorsi/analyze.py` | `Analyze(H, D)`: traces rendered from the incumbent's own trials, read-only digesters through three lenses, the analyst's report of failure modes, capability gaps and success habits |
| `src/nanorsi/propose.py` | The proposer: a coding agent jailed to a copy of the incumbent, ending with `done` and every edit tagged; an over-budget bundle, an invalid tree or an unmet reserved slot is bounced back |
| `src/nanorsi/critic.py` | The critic: a model-free precheck (credential, verifier or run state, evolve-set task name) and a review of the diff; verdicts filed beside the proposal |
| `src/nanorsi/evolve.py` | The run: baseline and noise band, rounds of analyse → draft → measure → select, edit and round events, resume, freeze |
| `src/nanorsi/report.py` | Verifies a ledger snapshot and reports selection, edits, raw scores, paired held-out results and recorded usage |
| `src/nanorsi/templates.py` | The starter: a seed harness directory, the proposer's constitution, the role briefs, an eight-task smoke benchmark with fixed splits and programmatic checks |

Budgets enforced by tests: core ≤ 2,500 lines, module ≤ 300 lines, function ≤ 50 lines,
no runtime third-party imports — in the core or in the seed harness.

## Lifecycle

`python demo.py` from the repository and `nanorsi demo` after installation run the same offline
tutorial in a new directory. The bundled script supplies model replies for one round on
two training tasks and one test task. The real agent executes the tools, the real task checks
grade the files and the usual selector makes the decision. The sample changes
`verify_before_done` in `policy.toml`. Its scores illustrate that setting only.

`nanorsi run --workspace ./lab --model MODEL --base-url URL --api-key-file FILE` creates a
new starter workspace. For an existing configured workspace use `nanorsi run --workspace ./lab`.
The command runs through test scoring, report generation and verification. The individual
commands below let you inspect or pause between stages.

```text
new → configure → evolve (baseline once, then per round: analyse the incumbent's evaluation
                          → draft m candidates (propose → critic → dry run)
                          → measure each survivor on the whole evolve set, k trials a task
                          → select: the incumbent or one candidate, never one below the floor)
    → freeze (the standing harness is pinned with its digest)
    → eval (archived harnesses scored on val, test or holdout, once each)
    → report / verify / doctor
```

`evolve` resumes: a round with a `round` event is never redone, a graded trial under the
same job is reused, and a candidate's job carries its tree's digest, so a re-drafted
candidate is measured under a new name and never inherits another tree's trials.
The first event records the seed digest, split membership and a digest of the manifest and
settings. Budgets, worker count and the location of the key file can change on resume.
Use a new workspace for older runs without these digests. Each retry uses a fresh directory.
Trials of one candidate share the worker pool. Candidates are measured in sequence.
Passing `--workspace` to a single process at a time keeps one writer per ledger.
A missing frozen export can be restored by `run`. A changed export is left for the user
to move aside. JSON score caches are derived from the ledger.
`configure` is refused once the ledger has started. `eval` on `val`, `test` or `holdout` is
refused before `freeze` and refused once an evaluation of that job and split is complete.

## The harness

A harness is a directory of text files — `.py`, `.md`, `.toml`, `.txt`, `.sh`, `.json` —
read as `{relative path: text}`. `agent.py` is the entry: the one Python file that is
imported, and it must define `run(ctx)`. Everything else is whatever the loop reads:
prompts, settings, skills, scripts. There is no fixed agent loop in the core; the seed
loop ships in the template and is the first thing the search may rewrite.

`ctx` is the loop's whole contract with the package:

| Field | What it is |
| --- | --- |
| `instruction` | the task as the manifest states it |
| `harness_dir` | a fresh copy of the harness tree, written into the run directory — read where the loop runs |
| `script_dir` | where the harness's scripts run when that is not where its files are read (a container); empty: the same |
| `time_budget_s` | the loop's to plan with; after it (plus a short grace) neither the model nor the shell answers |
| `model.call(messages)` | `(text, usage)`; raises when the endpoint fails or the time is spent |
| `shell.exec(command, timeout_s)` | `(returncode, output)` |
| `note(text)` | one line into the trial's trace |

`run(ctx)` returns an object with `steps`, `finished`, `trajectory`, `usage`, `error`
and `seconds`. Task setup, transport and model failures leave a trial ungraded.
A crash in the harness itself counts as zero. After a timeout the checker grades
the work on disk. A candidate reporting a model failure without an actual endpoint
failure is treated as a crash.

## A round

1. **Analyse.** The worst trial of the `fail_traces` lowest-scoring tasks and the best of
   the `success_traces` highest are rendered — the task, every step, the verifier's
   output. A digester reads each through one lens (`failure`, `capability_gap`,
   `success`) with read-only tools and returns a digest with verbatim quotes; the analyst
   dispatches the digesters and reports named failure modes, capability gaps and success
   habits.
2. **Direct.** The edit budget `b_t = ceil(b_min + (b_max − b_min) · (1 + cos(π t / T)) / 2)`
   shrinks toward the configured lower bound. The run is stalled when
   `S_t − S_{t−w} ≤ δ`; then `explore_slots` candidates are reserved for a component the
   run has never measured an edit on. Components whose best measured gain in the last
   `prune_window` rounds is not positive are listed with the machinery they left in the
   incumbent.
3. **Draft.** Each candidate gets a copy of the incumbent. The proposer reads the
   domain brief, variant, constitution, current source, edit history, report and digests, works through
   `list_files`, `read_file`, `edit_file`, `write_file`, `list_traces`, `read_trace` and
   `grep_traces`, and ends with `done`. Each edit declares `id`, `component`, `hypothesis`,
   `targets_mode`, `predicted_affected` and `retroactive_check`. The diff must support the tag.
   Multiple independent edits may share a candidate within its budget. The
   [reviewer](https://github.com/google-research/rrsi/blob/59cfe48/rrsi/critic.py#L62-L102)
   checks for undeclared changes or multiple independent mechanisms concealed in one edit.
   Training task IDs belong in predictions and explanations. Shipping them in the agent is
   forbidden. Other checks cover credentials, grader access, disabled safeguards, inert edits,
   unbounded work and data carried between tasks. A review with three malformed replies fails closed.
   A [repair](https://github.com/google-research/rrsi/blob/59cfe48/rrsi/loop.py#L498-L552)
   starts with the last draft, declarations and objections. Up to five repairs are allowed
   by default. Each snapshot is retained. Review compares the whole candidate to the original
   incumbent. The ledger distinguishes `critic_reject` from an empty initial `no_proposal`.
   A subprocess dry run then checks that the agent can import, start and finish.
4. **Measure.** Every surviving candidate is evaluated on the whole evolve set — the train
   split — with `k` trials a task.
5. **Select.** With `ΔS = S' − S_t` and `ΔC = (C' − C_t) / C_t`, a candidate is
   admissible when `S' ≥ S* − δ` and

   ```text
   ΔC ≤ beta0 + beta1 · ΔS                       when ΔS > δ
   w_s · ΔS − w_c · ΔC + w_n · ν > 0             otherwise
   ```

   where `S*` is the best incumbent score the run has ever had and `ν` counts the
   structural components (client tool, skill, memory, subagent) the candidate touches that
   the incumbent has never had an accepted edit on. The admissible candidate with the
   highest `S'` wins; when none is admissible the incumbent stays.

Every edit of every candidate becomes a ledger event with its measurement and its verdict
(`ACCEPTED`, `LOST`, `REJECTED`, or the gate that stopped it); unmeasured candidates do
not enter the tried set or the yield.

## Scores and honesty

`S` is the mean reward over graded trials; `C` the mean policy tokens of one. A trial
without a verdict is *missing*: it is run again once and then left out of both sums, and
an evaluation with more than `max_missing_frac` of its trials missing never reaches the
selection. If too many trials are missing after a freeze, the command fails without
finalizing that score. Retrying it reuses all graded trials.

Cost comparisons require positive input and output token counts on every graded
trial. The built-in runner flags a trial if any model reply lacks either count,
even when both totals are positive. Command runners that aggregate calls should
set `usage.tokens_incomplete` to `true` in that case. The ledger retains reported
counts and the trial keeps its reward. If either evaluation has incomplete usage,
`C = 0` denotes unavailable cost for that evaluation and the selector uses
`ΔC = 0`. Incomplete reporting alone cannot win a tie.

The [RRSI coding preset](https://github.com/google-research/rrsi/blob/59cfe48/domains/coding/rrsi.json)
uses a fixed `delta = 0.017`, `beta0 = 0.1`, `beta1 = 44.5`, and weights `0 / 15 / 0.5`.
Terminal-Bench workspaces use these constants by default. The reference band was set for
178 trials. On smaller splits it is a preset only and provides no statistical guarantee.

With `delta = "calibrate"` the [reference algorithm](https://github.com/google-research/rrsi/blob/59cfe48/rrsi/calibrate.py#L54-L108)
resamples graded trials within each training task 2,000 times with seed 7. It uses
`delta_z × √2 × population standard deviation` of the resulting means, rounded to six decimals.
With only one trial per task this estimate is zero. With `calibration_runs` greater than one,
the sample standard deviation of independent seed scores takes priority. If those scores
are equal, resampling pools trials by task and scales the standard error by the square
root of the number of runs. Only `base` sets the incumbent and feeds analysis. Additional
`base2`, `base3`, … runs use training tasks only and count against the rollout budget.

Scores come from the benchmark's own checks, never from a model's opinion. The evolve set
may be measured freely; the `val` and `test` splits — and a `holdout` split, where the
workspace has one — are scored once per harness after `freeze` and are never read by the
search. The seed harness and the split membership are
pinned in the ledger's first event and may not change afterwards. Every reservation,
trial, search call, edit verdict, round and freeze is a hash-chained event; reports are
derived views.

### Paired results

`nanorsi report` checks the event chain before replacing either report. Once a run
has started, the recorded experiment name, model and search settings take precedence
over the current configuration. Rebuilding the report spends no trials.

Each split retains its raw trial mean `S` and graded denominator. A separate
comparison appears on `test`, `val` or `holdout` once both the seed and a distinct
frozen winner have completed that split after freezing. A winner that restored the
seed files retains its training label. Its tree digest matches the seed, so the
default evaluation scores only `seed`. An explicit request for another label with
the seed digest is refused. Older ledgers keep both scores in the raw table.
The report flags identical trees with `same_as_seed` and omits the comparison.

Other archived candidates do not enter the comparison. For each task, use the
last attempt per trial and average the graded rewards for each agent.
Exclude a task if either side has no
grade. Average the remaining tasks equally. A task with one graded repeat then
counts as much as a task with two. With no shared tasks the difference is undefined.

`report.json` stores the two sets of graded rewards by task, excluded task IDs,
paired means, difference (final minus seed) and win/tie/loss counts under
`paired[split]`. Task differences are rounded to 12 decimal places to suppress
floating-point noise. The two-sided exact sign test drops ties and compares the
observed directions with independent, equally likely wins and losses. With no
non-tied tasks, `sign_p` is null. Two wins and two ties give p = 0.5.
The test describes direction only. It cannot correct selective missingness,
task dependence or run order. This diagnostic never changes selection.

## Rollout and evaluator protocols

`runner.kind = "agent"` loads the candidate's `agent.py` and runs it against
`LocalShell` in `<run_dir>/sandbox`, after the task's `setup` command (run in the
workspace with `NANORSI_SANDBOX` set). `runner.kind = "command"` runs a workspace command
with `NANORSI_REQUEST` (json: task, harness_dir, output_dir, label) and reads
`NANORSI_RESULT` (`ok`, `finished`, `trajectory`, `usage`, `error`, `steps`, `seconds`);
this is how a benchmark sandbox such as Terminal-Bench is attached without the core
knowing it, and such a runner may fuse the verification into a `score.json` in the run
directory. Otherwise the evaluator is called with `NANORSI_EVAL_REQUEST` (json: task,
label, split, run_dir, sandbox_dir, harness_dir) and answers `NANORSI_EVAL_RESULT
{n_passed, n_criteria, all_pass}`.

## Where this differs from RRSI

- A missing trial is left out of the score rather than counted as zero: on one laptop a
  verifier that could not be installed says nothing about the harness that ran.
- The dry run replaces the liveness check on a few real tasks; no evaluation is spent on it.
- A harness is one directory and `agent.py` its one imported Python file; RRSI edits a
  Python package in a git worktree per candidate.
- No attribution scoreboard is fed back to the proposer, and there are no domain guards.
