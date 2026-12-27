<p align="center">
  <img src="docs/assets/brand/nanorsi-hero.png" alt="nanoRSI" width="480">
</p>

<p align="center">
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#use-a-model">Setup</a> ·
  <a href="#run-terminal-bench">Benchmark</a> ·
  <a href="#terminal-bench-20-pilot">Results</a>
</p>

**nanoRSI lets you run an agent self-improvement experiment on a laptop.** The model weights stay fixed. The agent studies failures, edits its own code, prompts or settings, and uses task checks to decide which changes to keep.

## Quick start

Run one round with [scripted model replies](src/nanorsi/templates/demo.json). File operations, grading and selection run locally. You need Git, Python 3.11+ and Bash. No install, API key or Docker required. On Windows, use WSL.

```bash
git clone https://github.com/xxwtiancai/nanoRSI.git
cd nanoRSI
python3 --version
python3 demo.py
```

Already cloned the repo? Run the last two lines from its root. If Python is older than 3.11, substitute a newer interpreter such as `python3.11` for `python3` throughout.

Look for these three lines in the output.

```text
Round 1   A 100.0% · selected r0A
Test      seed   0.0%  (1/1 graded)
Test      r0A    100.0%  (1/1 graded)
```

`seed` is the original agent. `r0A` is candidate A from the first round. Open `nano-demo/reports/report.md` for the full report. These scores illustrate the workflow only. To repeat the demo in a fresh directory, run `python3 demo.py another-demo`.

## How the agent changes

**Why did the agent say “done” and still score zero?** Follow one word-count task through the demo. Run these commands from the repo root.

### 1. Find the failure

```bash
round=nano-demo/.nanorsi/rounds/r0
cat "$round/traces/wordcount.txt"
cat "$round/report.json"
```

The task asks for the three most frequent words in `out/top3.txt`. The seed's first action was `done`. The trace says `finished True`, yet all four checks failed because the file was missing. The analyst called this `premature_done`.

### 2. Read the proposed fix

```bash
cat nano-demo/.nanorsi/rounds/r0/A/diff.patch
```

Candidate A changed one setting in [policy.toml](src/nanorsi/templates/default/harness/policy.toml).

```diff
-verify_before_done = false
+verify_before_done = true
```

### 3. Check what actually ran

```bash
runs=nano-demo/.nanorsi/evals
cat "$runs"/r0A-*/wordcount*/trajectory.md
```

The first `done` now triggers a reminder. The agent runs a command, writes `the`, `and` and `dog` to the file, then says `done` again. What lets the second `done` end the run? Follow `loop.verified` in the `_nudge` function in [agent.py](src/nanorsi/templates/default/harness/agent.py).

![Read traces, edit a candidate, review and test it, then select the next agent](docs/assets/brand/search-loop.svg)

The code, prompts and settings together form the **harness**. nanoRSI implements the core [RRSI](https://github.com/google-research/rrsi) search in at most 2,500 lines of standard-library Python. Follow `round_` in [evolve.py](src/nanorsi/evolve.py) to `judge` in [select.py](src/nanorsi/select.py). A candidate can also win a tie by using fewer tokens.

## Use a model

To check the [published results](#terminal-bench-20-pilot), skip this setup. No key is needed. To run your own experiment, complete both steps below, then choose the practice tasks or Terminal-Bench.

> [!WARNING]
> Use a disposable, isolated environment and a limited API key. Generated Python and Bash can run with your permissions. Candidate Python can run on the host even when Docker runs the tasks. Model calls may incur charges. Read the [security guide](SECURITY.md) first.

### 1. Install the command-line tool

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
nanorsi --version
```

Expect `nanoRSI 0.7.0`. In a new terminal, return to the repo root, activate the environment again and set the variables below.

### 2. Set the model, endpoint and key file

This example uses the [Z.ai general API](https://docs.z.ai/api-reference/introduction). Choose a model available to your account and a Chat Completions base URL. nanoRSI appends `/chat/completions` automatically.

Save the key as one line in a private file outside the repo and workspace. Set the third variable to the **file path**. Keep the key itself out of shell history. Run the remaining steps in the same Bash session.

```bash
MODEL_ID="glm-5.3"
MODEL_BASE_URL="https://api.z.ai/api/paas/v4"
MODEL_KEY_FILE="$HOME/.nanorsi/keys/provider.key"
test -r "$MODEL_KEY_FILE" && test -s "$MODEL_KEY_FILE" && echo "Key file ready"
```

If you don't see `Key file ready`, check the path and permissions. This checks only that the file is readable and nonempty.

## Run the practice tasks

**Use this route to try the full loop with your model.** The eight bundled exercises run without Docker. If you only want the benchmark, [skip ahead](#run-terminal-bench).

### 1. Create and check a workspace

Run from the repo root. Let `new` create the `lab/` directory.

```bash
nanorsi new ./lab
nanorsi configure --workspace ./lab \
  --model "$MODEL_ID" \
  --base-url "$MODEL_BASE_URL" \
  --api-key-file "$MODEL_KEY_FILE"
nanorsi doctor --workspace ./lab
```

Look for `dry run ok` and `train 4, val 2, test 2`. This checks the workspace locally. To send a live connectivity request, optionally run `nanorsi doctor --workspace ./lab --check-model`.

### 2. Choose the experiment size

Open `lab/nanorsi.toml` before the first run. To try one round, change the existing `rounds = 2` to `rounds = 1` and leave the other settings alone.

| Setting | Default | Meaning |
| --- | ---: | --- |
| `[evolve] rounds` | 2 | Search rounds |
| `[evolve] candidates` | 2 | Candidates per round |
| `[evolve] trials` | 1 | Attempts per task per agent |
| `[runner] workers` | 2 | Concurrent trials |
| `[budget] max_rollouts` | 60 | Maximum task executions |
| `[budget] max_calls` | 60 | Search-role invocations. Each can make several model requests. |

### 3. Start the search and read the report

**This step calls your model.**

```bash
nanorsi run --workspace ./lab
cat lab/reports/report.md
```

The search uses only `train`. Then `run` freezes the selected agent, evaluates `test`, writes the report and checks the ledger. It leaves `val` for optional evaluation. Repeat the same `run` command to resume after an interruption.

- **Selected agent** shows the frozen version. If it says `seed`, no candidate won.
- **Test results** compares scores and graded trial counts. Missing verdicts are excluded from the score.
- Compare `lab/harness/` with `lab/harness.final/` to see the edits. Inspect `lab/.nanorsi/rounds/r0/` for the first round's analysis and reviews.

<details>
<summary>Want to pause before freezing? Use these steps instead of run</summary>

Start in a configured workspace that has not run yet.

```bash
nanorsi evolve --workspace ./lab
```

If the output includes `stopped`, check the budget and resume with `evolve`. After the search finishes, inspect the proposals before freezing. Freezing ends search. Each archived agent can complete one evaluation per held-out split.

```bash
nanorsi freeze --workspace ./lab
nanorsi eval --workspace ./lab --split test
nanorsi report --workspace ./lab
nanorsi verify --workspace ./lab
```

</details>

## Run Terminal-Bench

Complete the [model setup](#use-a-model), then choose one route.

- **First benchmark run.** Follow the steps below for the default `mini` tasks.
- **Repeat the GLM-5.3 pilot.** Use the [pilot commands](examples/results/terminal-bench-v0.7/#repeat-the-protocol) instead. The pilot used a different test split.
- **Start with the frozen agent.** [Apply the r1B patch](examples/benchmarks/terminal_bench/#try-a-frozen-harness) in a fresh workspace before starting a search.

### 1. Check the environment

Start Docker. If you use `uv`, install the tested [Harbor](https://github.com/laude-institute/harbor) version with `uv tool install harbor==0.28.0`.

```bash
docker info
harbor --version
```

### 2. Prepare the default tasks

The `mini` profile uses 2 training, 2 validation and 4 test tasks, with two rounds and two trials per task. The first setup downloads tasks and caches verifier tools. `prepare` creates and configures a fresh `tb/` workspace. Skip `new` and `configure` for this route.

```bash
python examples/benchmarks/terminal_bench/prepare.py prepare ./tb \
  --model "$MODEL_ID" \
  --base-url "$MODEL_BASE_URL" \
  --api-key-file "$MODEL_KEY_FILE"
nanorsi doctor --workspace ./tb
```

### 3. Run and compare

Check that `doctor` shows `train 2, val 2, test 4`. Expect 36 task executions if every candidate runs, a new agent wins and no retries are needed. Check your spending limit first.

```bash
nanorsi run --workspace ./tb
cat tb/reports/report.md
```

In **Test results**, compare the seed and frozen agent on the same tasks. Check the graded counts before interpreting the scores. The [benchmark guide](examples/benchmarks/terminal_bench/) covers budgets, reference checks and network issues.

## Terminal-Bench 2.0 pilot

We kept GLM-5.3 fixed and froze `r1B` after two search rounds. Each agent ran twice on each of four tasks held out from search.

| Metric | Seed | Frozen agent |
| --- | ---: | ---: |
| Trials passed | 5/8 (62.5%) | 7/8 (87.5%) |
| Mean tokens per test trial | 184,650 | 160,148 |

Pass rate rose **25 percentage points** and mean tokens per test trial fell **13.3%**, excluding search. Two tasks improved and two tied. This single small run cannot establish a repeatable gain.

**Check the numbers without a key.** From the repo root, read the public measurement ledger with the command below. Look for `Verified 149 events` and the per-task results.

```bash
PYTHONPATH=src python3 examples/results/terminal-bench-v0.7/collect.py
```

[Inspect the run](examples/results/terminal-bench-v0.7/) · [Try the frozen agent](examples/benchmarks/terminal_bench/#try-a-frozen-harness) · [Compare the v0.6 recursion study](examples/results/terminal-bench-v0.6/)

## Troubleshooting

- **Directory already exists.** Use a new directory for `demo`, `new` or `prepare`. Resume a configured experiment with `nanorsi run --workspace ./lab`. Create a fresh workspace for a different model or search protocol.
- **Command not found.** Run `source .venv/bin/activate` from the repo root, then `nanorsi --version`.
- **Connection failed.** Check model access, the key file and the URL. Avoid a duplicate `/chat/completions` suffix. Use `nanorsi doctor --workspace ./lab --check-model` for a live request. For Terminal-Bench, replace `./lab` with `./tb`.

[Specification](docs/specification.md) · [Research notes](docs/research/notes/) · [Design](docs/design/minimal-rsi-v0.7.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [CI](https://github.com/xxwtiancai/nanoRSI/actions/workflows/ci.yml) · [Apache-2.0](LICENSE)

---

OpenAI provided six months of ChatGPT Pro through [Codex for Open Source](https://openai.com/form/codex-for-oss/) to support nanoRSI development and testing.
