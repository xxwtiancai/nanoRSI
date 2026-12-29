# Run nanoRSI on Terminal-Bench 2.0

[Terminal-Bench](https://www.tbench.ai/) gives the agent real terminal tasks. [Harbor](https://github.com/laude-institute/harbor) starts the task containers and runs each task’s own tests. The default `mini` profile uses eight tasks from the [published split](splits/nano.json).

> [!WARNING]
> Use an isolated, disposable host with restricted credentials. Docker contains the task shell. Candidate Python, including the agent loop, runs on the **host** with your permissions. The search sends task content and traces to your model endpoint and can incur API charges.

## First run

Start in the repository root. Follow [model setup](../../../README.md#use-a-model) to install nanoRSI and set `MODEL_ID`, `MODEL_BASE_URL` and `MODEL_KEY_FILE`. Keep that terminal open. Use Python 3.11+, a running Docker engine and Harbor on your PATH. The adapter was developed with Harbor 0.28.0.

### 1. Check the tools

```bash
# If Harbor is missing, install it separately with uv.
uv tool install harbor==0.28.0
harbor --version
docker info
```

### 2. Choose a starting point

- **Run the default mini experiment.** Use the commands below. [Check the scale and budget](#choose-the-size-before-you-start) before creating the workspace.
- **Repeat the GLM-5.3 pilot.** Switch to the [custom split and commands](../../results/terminal-bench-v0.7/#repeat-the-protocol). The test tasks differ from `mini`.
- **Try the frozen agent.** [Export the selected files](#try-a-frozen-harness) locally and inspect them before preparing a workspace.

### 3. Prepare a new workspace

```bash
python examples/benchmarks/terminal_bench/prepare.py prepare ./tb \
  --model "$MODEL_ID" \
  --base-url "$MODEL_BASE_URL" \
  --api-key-file "$MODEL_KEY_FILE"
nanorsi doctor --workspace ./tb
```

`prepare` downloads the tasks and caches the verifier's pinned `uv` binaries on first use. It also configures the model. The local check should show `dry run ok` and `train 2, val 2, test 4`. Add `--check-model` to `doctor` only if you want a live connectivity check.

### 4. Start the model run

```bash
nanorsi run --workspace ./tb
cat tb/reports/report.md
```

`run` searches on **train**, freezes the winner, scores **test**, writes a report and checks the ledger. Repeat the same command to resume. Each completed test evaluation is final. Read the [selection rules](../../../docs/specification.md) alongside the report. Compare `tb/harness/` with `tb/harness.final/` to see what survived.

## Try a frozen harness

The optional [GLM-5.3 r1B patch](variants/glm53-r1b.patch) captures the agent selected in a two-round search with [this version of nanoRSI](https://github.com/xxwtiancai/nanoRSI/commit/f4082c061cd8408f7f1e0c1e8cb6282f299a92ae). It flags truncated output, adds a self-check skill, requests verification before finishing and accepts a final line of `done` when action parsing fails. The default seed stays available for comparison.

From the checkout root, export the frozen agent to a **new** directory. This
step requires Python 3.11+ and Git. It does not need a model, Docker, Harbor
or benchmark data. It does not execute the generated agent.

```bash
python3 replay.py --export ./r1B
cat r1B/policy.toml
cat r1B/skills/self-verify/SKILL.md
```

The benchmark [harness](harness/) supplies prompts and settings. Its Python loop
comes from the [shared seed](../../../src/nanorsi/templates/default/harness/agent.py).
The export verifies that combination against event 0, applies the patch in a
temporary directory and checks the resulting files against freeze event 114.
The expected tree digests are `c844e0d9ab912869` and `c0e4e5db6b00dc89`.

To start a **new search from r1B**, review the generated code and [execution risks](../../../SECURITY.md),
then complete model setup and the tool checks above. The following command can download
tasks. Keep this workspace separate from the original seed run.

```bash
python examples/benchmarks/terminal_bench/prepare.py prepare ./tb-r1b \
  --harness ./r1B --model "$MODEL_ID" \
  --base-url "$MODEL_BASE_URL" --api-key-file "$MODEL_KEY_FILE"
nanorsi doctor --workspace ./tb-r1b
```

This uses the default mini split. The variant may install tools in containers or
accept a premature completion. Its next search starts with those changes already
present. To reproduce the published protocol, [use the original seed instead](../../results/terminal-bench-v0.7/#repeat-the-protocol).

## Choose the size before you start

Pass `--profile nano` to `prepare` to run the larger study. Each profile defaults to two candidates per round, two trials per task and three workers.

| Profile | Train / val / test / holdout | Rounds | Rollouts through test¹ | Rollout budget |
| --- | --- | ---: | ---: | ---: |
| `mini` (default) | 2 / 2 / 4 / 0 | 2 | 36 | 48 |
| `nano` | 8 / 6 / 10 / 20 | 6 | 248 | 400 |

¹ Estimates assume every candidate runs, the winner differs from the seed and no trials need retries. Rejected proposals can reduce the count. Each rollout can involve many model calls. Task timeouts, image downloads and API limits affect elapsed time. The [v0.7 GLM-5.3 pilot](../../results/terminal-bench-v0.7/) used a custom test split. The [v0.6 study](../../results/terminal-bench-v0.6/) used a different loop.

For a smaller first run, add `--rounds 1 --candidates 1` to `prepare`. To reduce simultaneous work, add `--workers 1`. See `python examples/benchmarks/terminal_bench/prepare.py prepare --help` for budget options.

### Selection settings

The default follows [Google RRSI's coding configuration](https://github.com/google-research/rrsi/blob/59cfe48/domains/coding/rrsi.json).
It allows five repairs per candidate and fixes the noise band at `0.017`. Google used 178 trials per evaluation.
On `mini`, one extra pass out of four changes the score by 0.25. Passing this rule alone cannot establish a reliable gain.

Choose settings **before** the run. For local noise estimates, add `--delta calibrate` to `prepare`.
To measure the unchanged seed twice, add `--delta calibrate --calibration-runs 2`. Each extra baseline
uses four more rollouts on `mini` or sixteen on `nano` at default trial counts. With a single trial per task,
within-task resampling gives a zero band. The [specification](../../../docs/specification.md#scores-and-honesty)
explains the estimator and fallback.

The `mini` search budget now allows 62 role calls to accommodate repairs. One role call may make many model requests.
Use `--max-calls` to set a lower cap. Start a fresh workspace when changing search settings.

### Optional evaluation

The search never reads val, test or holdout results. After freezing, each harness can be scored once on each of these splits. The following commands use the remaining rollout budget. Only the `nano` profile includes the extra holdout tasks from the published split.

```bash
nanorsi eval --workspace ./tb --split val
# Only for a workspace prepared with --profile nano and a nonempty holdout.
nanorsi eval --workspace ./tb --split holdout
```

To inspect intermediate steps manually, use `nanorsi evolve`, `nanorsi freeze` and `nanorsi eval` with the same `--workspace` in place of `nanorsi run`. The default evaluation scores the seed and, if different, the frozen winner.

### Optional machine-specific split

The published split comes from 44 tasks whose reference solutions passed on the original machine. The quick profile uses two train and two val tasks chosen using v0.6 results, then the first four test tasks. Treat it as a small end-to-end exercise.

For a study on another machine, first download the data with `prepare`. Then run the reference solutions and save a **new** split. This step can pull many images. Review [the image mirror settings](prepull.py) before running the health check.

```bash
python examples/benchmarks/terminal_bench/health.py --out "$PWD/health.json"
python examples/benchmarks/terminal_bench/prepare.py draw-splits \
  --health health.json --out split.json
```

Use `--profile nano --split-file split.json` when preparing a fresh workspace. Check the counts in the new split. The draw uses a seeded order within task categories. Tasks with a passing reference solution that remain after the draw form the holdout. Keep the split and the excluded tasks with your results.

## If a trial fails

| Symptom | What to check |
| --- | --- |
| Harbor cannot start a task | Check `docker info`, available disk space and support for Linux AMD64 images. |
| Containers cannot reach package mirrors | Pass `--proxy` with a URL reachable from Docker to `prepare`. Inspect the generated `harbor_config.yaml`. |
| A trial has no grade | Check `infra-failure.txt`, `verifier.txt` and `harbor.log` in the trial directory under `tb/.nanorsi/evals/`. Infrastructure failures can trigger a fresh trial. Missing grades are excluded from the score. |
| The agent misses a step | Read `trajectory.md` and the trial’s `harness/` directory. The trajectory records the prompt files and settings actually loaded. |

`verifier.txt` gives the analyst up to 12,000 characters of verifier output. If pytest warnings push the entire failure section out of the tail, the runner can recover the diagnostic lines marked `E` alongside the final test summary. Harbor keeps the full log in `verifier/test-stdout.txt` under the trial directory. The excerpt has no effect on grading or retries.

The [adapter](harbor_agent.py) loads the candidate’s `agent.py` on the host. The [runner](runner.py) returns the trial record and verifier score together. For an audit, keep the [search instructions](search/), generated task manifest and ledger with your results. Redact private paths and credentials before sharing.
