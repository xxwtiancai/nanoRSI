# nanoRSI Charter

nanoRSI makes agent improvement small enough to study on one laptop. A frozen
model runs tasks through an editable directory called a *harness*. You can read
the agent loop, follow each proposed change and check why the search kept it.

## Mission

1. **Engineering.** Build a small, auditable implementation of the search in
   [RRSI](https://arxiv.org/abs/2609.24972). A first-time user should be able
   to try a scripted example with `nanorsi demo`, then run a configured
   workspace with `nanorsi run`. Each stage also has its own command.
2. **Research.** Maintain [daily notes](research/notes/) on RSI papers,
   classified by the improvement target and the degree of automation used in
   the [1,250-paper survey](https://arxiv.org/abs/2607.07663).

## What changes

The search can edit the agent's loop in `agent.py`, prompts, settings, skills
and scripts. Each winning harness becomes the starting point for the next
round. The search roles and their instructions stay fixed in v0.7. The
[earlier v0.6 experiment](../examples/results/terminal-bench-v0.6/) separately
tested whether letting the improver rewrite its own instructions helped.

## How we measure progress

- The search uses only `train`. A critic screens proposed edits and a dry run
  checks whether the agent starts. Task checks supply the scores.
- Candidates must clear a score threshold based on the best result and the
  noise estimate. Selection also considers token cost and, within the noise
  band, new structural components. A candidate can win without a higher score.
  The [specification](specification.md#a-round) gives the exact rule.
- Freeze before scoring `val`, `test` or an optional `holdout`. Evaluate each
  archived harness at most once per held-out split. Preserve missing verdicts,
  rejected edits and inconclusive results.
- Label scripted demonstrations, published author results and measured local
  runs separately. Claims of improvement need a controlled comparison on a
  recognized benchmark with its own checks. Report task exclusions and
  uncertainty. For Terminal-Bench, check the reference solutions before drawing
  the split.

## What keeps it small

- Python standard library only. The core is capped at 2,500 lines, each module
  at 300 and each function at 50. [Architecture tests](../tests/test_architecture.py)
  enforce these limits.
- Use one model for the agent and all search roles. Keep benchmark adapters in
  [examples](../examples/). Check upstream licenses and implement methods
  independently.
- Target about two hours on an idle laptop for the default benchmark profile.
  Publish measured durations with the exact version, settings and hardware.
- Record reservations, trials, search calls, edits and decisions in a
  hash-chained ledger. Derive reports from the ledger.

Generated Python runs with host permissions, including in Harbor's agent
process. Read the [execution and credential guidance](../SECURITY.md) before
running a live search.
