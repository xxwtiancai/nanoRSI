# Follow a candidate through nanoRSI

Start at [`cli._experiment`](nanorsi/cli.py#L98-L136) for the installed `nanorsi run`
command. To see the same search machinery on a small, scripted input, run this from
the repository root with Python 3.11+ and Bash. The demo uses local file checks
and [scripted model replies](nanorsi/templates/demo.json). It measures no model gain.

```bash
lab="$(mktemp -d)/demo"
python3 demo.py "$lab"
cat "$lab/.nanorsi/rounds/r0/traces/wordcount.txt"
cat "$lab/.nanorsi/rounds/r0/A/diff.patch"
cat "$lab/reports/report.md"
```

The seed stops before producing the file. Candidate `r0A` enables
`verify_before_done`. Follow the change from the trace to the patch, then find its
selection in **Rounds**. The CLI calls this round 1. The ledger counts from zero.

## What the search can change

The workspace's `harness/` contains the task agent. The proposer edits a copy of the
current agent, including its [`run(ctx)` loop](nanorsi/templates/default/harness/agent.py#L99-L130),
prompts, settings, skills and scripts. The [kernel](nanorsi/) controls the experiment.
In v0.7 the model weights, search roles, [search instructions](nanorsi/templates/default/search/),
tasks, graders and selection rules stay fixed during a run.

- `nanorsi new` [copies the starter workspace](nanorsi/templates.py#L16-L26)
  from [templates/default](nanorsi/templates/default/).
- Terminal-Bench [builds a workspace](../examples/benchmarks/terminal_bench/prepare.py#L258-L269)
  from the [benchmark harness](../examples/benchmarks/terminal_bench/harness/) or
  `--harness`. If it lacks `agent.py`, [`seed_loop`](../examples/benchmarks/terminal_bench/prepare.py#L106-L112)
  supplies the template loop from this checkout or the installed package. The adapter
  copies its own [role instructions](../examples/benchmarks/terminal_bench/search/) separately.
  [Harbor runs candidate Python on the host](../examples/benchmarks/terminal_bench/harbor_agent.py#L164-L176).
  Read the [isolation guidance](../SECURITY.md) before live work.

## Where a proposal becomes a decision

1. **Establish the comparison.** The CLI reads `nanorsi.toml` and the task manifest,
   verifies `.nanorsi/ledger.jsonl` and [pins the seed, splits and protocol](nanorsi/cli.py#L77-L96).
   [`evolve`](nanorsi/evolve.py#L19-L35) measures the seed on `train` and skips
   completed rounds. [Session](nanorsi/session.py#L28-L65) reserves each rollout and
   search-role invocation before it starts.
2. **Explain a failure.** [`round_`](nanorsi/evolve.py#L74-L98) retrieves the
   incumbent's existing training results. [`analyze.build`](nanorsi/analyze.py#L67-L93)
   turns selected trials into traces. Inspect `.nanorsi/rounds/r0/report.json`
   for the analyst's diagnosis and `A/attempt1/` for the first draft.
3. **Check the actual edit.** [`_finish`](nanorsi/propose.py#L103-L133) validates the
   changed tree and declarations. [`_admitted`](nanorsi/evolve.py#L151-L172) sends the
   cumulative diff through [precheck and review](nanorsi/critic.py#L59-L65).
   Repairs start from the last draft. [`_draft`](nanorsi/evolve.py#L121-L149) saves
   the patch and runs a startup check. Inspect `A/gates.json` if it reached that check.
4. **Measure the survivor.** The training job combines the candidate label and tree
   digest. [`evaluate`](nanorsi/evaluate.py#L94-L119) reuses graded trials of that
   job and split. Each new [trial](nanorsi/evaluate.py#L124-L160) runs in a fresh
   directory. The [runner](nanorsi/runner.py#L138-L149) writes `trajectory.md`.
   The evaluator reads the checker's `score.json` and records a `scored` event.
   A candidate crash counts as zero. An endpoint failure leaves the trial ungraded.
5. **Choose once per round.** [`judge` and `select_round`](nanorsi/select.py#L44-L76)
   enforce the historical score floor and compare cost against the current parent.
   The highest-scoring admissible candidate wins. If none qualifies, the parent
   stays. [`_close`](nanorsi/evolve.py#L182-L205) records edit verdicts and the round.
   [`incumbent_of`](nanorsi/evolve.py#L247-L255) recovers the parent for the next round.

After [freeze](nanorsi/evolve.py#L208-L228), [the CLI](nanorsi/cli.py#L138-L175)
exports `harness.final/`. By default, `run` scores the seed on `test` and scores
the winner only if its files differ. [Reports](nanorsi/report.py#L14-L59)
rebuild the raw scores and paired comparison from the ledger. To trace a real
search offline, run [`python3 replay.py`](../replay.py) from the repository root.
It replays the [published pilot](../examples/results/terminal-bench-v0.7/)
through the selector and checks the recorded choices.

## Where to test a change

| Change | Start with | Check |
| --- | --- | --- |
| Task actions or stopping | [Seed harness](nanorsi/templates/default/harness/) | [Agent behavior](../tests/test_agent.py) |
| Draft repair or rejection | [Proposal loop](nanorsi/evolve.py#L151-L172) | [Repair cases](../tests/test_repair.py) |
| Grading or retries | [Evaluator](nanorsi/evaluate.py) | [Failure cases](../tests/test_run_failures.py) |
| Cost, identity or transfer | [Selection](nanorsi/select.py) and [reporting](nanorsi/report.py) | [Integrity](../tests/test_selection_integrity.py) and [pairing](../tests/test_paired_report.py) |
| Benchmark seed or host paths | [Terminal-Bench adapter](../examples/benchmarks/terminal_bench/) | [Preparation](../tests/test_tb_prepare.py) and [Harbor](../tests/test_tb_harbor_agent.py) |

See the [kernel specification](../docs/specification.md) for exact contracts and the
[contribution guide](../CONTRIBUTING.md) for the full checks.
