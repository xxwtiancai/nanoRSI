<p align="center">
  <img src="docs/assets/brand/nanorsi-hero.png" alt="nanoRSI" width="420">
</p>

<p align="center">
  <strong>Keep model weights fixed. Let an agent rewrite its own code using evidence from failed runs.</strong>
</p>

<p align="center">
  <a href="README.zh-CN.md">简体中文</a> · English　｜　<a href="#quick-start">Quick start</a> · <a href="#source-and-data">Source and data</a> · <a href="#search-algorithm">Search algorithm</a> · <a href="#terminal-bench-20-pilot">Results</a> · <a href="docs/tutorial/README.md">Build from scratch</a>
</p>

**nanoRSI** lets you study recursive self-improvement (RSI) on a laptop. Give it a terminal agent, tasks with their own tests and a model endpoint. It analyzes failures, proposes code changes and runs the candidates. When the search ends, you can inspect the selected agent in `harness.final/`.

The **harness** is the software around the model, including the Python loop, prompts, policies, skills and tool scripts. Version 0.7 implements the core [RRSI](https://github.com/google-research/rrsi) search in at most 2,500 lines of standard-library Python. The same model runs tasks and performs the search. Each task's tests determine the score. The winner starts the next round. The search roles and instructions stay fixed.

**Published pilot.** GLM-5.3 ran two search rounds on two Terminal-Bench 2.0 training tasks. On four held-out tasks with two trials each, the seed passed **5/8** and the frozen agent `r1B` passed **7/8**. Two tasks improved and two tied. The sample is too small to establish a repeatable gain.

![Two GLM-5.3 search rounds. A solid line connects selected agents and dashed lines lead to rejected candidates. Training passes and average tokens per trial appear on the left, with held-out results after freezing on the right.](docs/assets/brand/pilot.svg)

Training passes and mean tokens per graded trial appear on the left. Blue connects the winners. The four test tasks on the right ran only after freezing.

[Inspect the patch](examples/benchmarks/terminal_bench/variants/glm53-r1b.patch) · [Check all 149 public events](examples/results/terminal-bench-v0.7/ledger.jsonl) · [Read the run conditions](examples/results/terminal-bench-v0.7/README.md) · [Browse past experiments](examples/results/README.md)

## Quick start

You'll need Git, Python 3.11+ and Bash. On Windows, you can use WSL.

```bash
git clone https://github.com/xxwtiancai/nanoRSI.git
cd nanoRSI
python3 --version
```

### Replay the published experiment and export the winner

```bash
python3 replay.py --export ./r1B
```

This command reconstructs both selection decisions from the training records, checks the held-out scores after freezing and applies the [winning patch](examples/benchmarks/terminal_bench/variants/glm53-r1b.patch) to a temporary copy of the seed. The seed and frozen file digests must match the ledger. Replay needs no installation, API key or Docker and never runs the exported code. For just the results, run `python3 replay.py`.

```text
Selected: seed -> r0B -> r1B
seed: 5/8 (62.5%), 184,650.4 tokens per trial
r1B: 7/8 (87.5%), 160,147.6 tokens per trial
```

Inspect `r1B/agent.py` to see how the agent handles truncated output. Read `r1B/skills/self-verify/SKILL.md` to see how it checks its work. Choose a fresh export directory. To start a new search from this agent, follow the [frozen harness guide](examples/benchmarks/terminal_bench/README.md#try-a-frozen-harness). To repeat the pilot protocol, start from the original seed.

<a id="use-a-model"></a>

### Connect a model and run your own search

> [!WARNING]
> Use a disposable, isolated environment and a key with a spending limit. Candidates can rewrite Python that runs on the host even when Docker handles benchmark tasks. Live requests send tasks and traces to your provider and may incur charges. Read the [security guide](SECURITY.md) first.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
nanorsi --version
```

Choose a model your account can access and a Chat Completions endpoint. This example uses the [Z.ai general API](https://docs.z.ai/api-reference/introduction). Save the key as a single line in a private file outside the repository and experiment directories. Set the third variable to the file path. Keep the key itself out of shell history.

```bash
MODEL_ID="glm-5.3"
MODEL_BASE_URL="https://api.z.ai/api/paas/v4"
MODEL_KEY_FILE="$HOME/.nanorsi/keys/provider.key"
test -r "$MODEL_KEY_FILE" && test -s "$MODEL_KEY_FILE" && echo "Key file ready"
```

Once you see `Key file ready`, stay in the same terminal and choose a setup below. nanoRSI appends `/chat/completions` to the base URL.

| Setup | Train / val / test / holdout | Rounds | When to use it |
| --- | --- | ---: | --- |
| [Built-in file tasks](#run-the-practice-tasks) | 4 / 2 / 2 / 0 | 2 | Run locally with Bash, no Docker required |
| [Published pilot split](#run-terminal-bench) | 2 / 2 / 4 / 0 | 2 | Repeat the Terminal-Bench 2.0 pilot settings |
| [Default mini](examples/benchmarks/terminal_bench/README.md#first-run) | 2 / 2 / 4 / 0 | 2 | Same size as the pilot, with different validation and test tasks |
| [Full nano profile](examples/benchmarks/terminal_bench/README.md#choose-the-size-before-you-start) | 8 / 6 / 10 / 20 | 6 | Allow a larger search budget and an optional holdout evaluation |

### Run the practice tasks

The following `run` command calls the model. It creates a workspace, measures the seed, searches, freezes the winner and runs the tests. The default budget allows up to 60 task executions and 60 search-role calls. Each can involve multiple model requests.

```bash
nanorsi run --workspace ./lab \
  --model "$MODEL_ID" --base-url "$MODEL_BASE_URL" \
  --api-key-file "$MODEL_KEY_FILE"
cat lab/reports/report.md
```

To resume after an interruption, run just `nanorsi run --workspace ./lab`. Check `Rounds` to see which candidates won, then compare `lab/harness/` and `lab/harness.final/`. If the seed remains, there's no new agent to compare.

### Run Terminal-Bench

Start Docker and make sure Harbor is on your path. The pilot used Harbor 0.28.0. The first setup downloads tasks and tools. Here `--profile nano` reads the custom split and the explicit flags set the experiment size.

```bash
docker info
harbor --version
python examples/benchmarks/terminal_bench/prepare.py prepare ./tb \
  --profile nano --split-file examples/results/terminal-bench-v0.7/split.json \
  --model "$MODEL_ID" --base-url "$MODEL_BASE_URL" \
  --api-key-file "$MODEL_KEY_FILE" \
  --rounds 2 --candidates 2 --trials 2 --workers 3 --delta 0.017 \
  --max-rollouts 48 --max-calls 62 --runner-timeout-s 4200
nanorsi doctor --workspace ./tb
```

Look for `dry run ok` and `train 2, val 2, test 4`. The default `doctor` check makes no model calls. Adding `--check-model` sends a live request. The next command starts the live search.

```bash
nanorsi run --workspace ./tb
nanorsi verify --workspace ./tb
cat tb/reports/report.md
```

[Setup and network troubleshooting](examples/benchmarks/terminal_bench/README.md) · [Check reference solutions and choose a split](examples/benchmarks/terminal_bench/README.md#optional-machine-specific-split)

## Source and data

Start with [`round_` in `evolve.py`](src/nanorsi/evolve.py#L74-L98). Follow one change through the code and compare each step with the evidence in your workspace.

| Stage | Source | Workspace evidence |
| --- | --- | --- |
| Run a task | [Agent loop](src/nanorsi/templates/default/harness/agent.py) · [Runner](src/nanorsi/runner.py) | `harness/` and each trial's `trajectory.md` |
| Prepare data | [Built-in tasks](src/nanorsi/templates/default/tasks/manifest.json) · [Benchmark adapter](examples/benchmarks/terminal_bench/prepare.py) | `tasks/manifest.json` |
| Diagnose and edit | [Analysis](src/nanorsi/analyze.py) · [Proposal](src/nanorsi/propose.py) · [Review](src/nanorsi/critic.py) | Analysis, drafts, verdicts and patches in `.nanorsi/rounds/r0/` |
| Score and select | [Evaluation](src/nanorsi/evaluate.py) · [Selection](src/nanorsi/select.py) | `scored`, `edit` and `round` events in `.nanorsi/ledger.jsonl` |
| Freeze and compare | [Freeze](src/nanorsi/evolve.py#L208-L228) · [Report](src/nanorsi/report.py) | `harness.final/`, `reports/report.md` and `reports/report.json` |

The Terminal-Bench adapter builds its seed from the [shared agent loop](src/nanorsi/templates/default/harness/agent.py) and [benchmark prompts and settings](examples/benchmarks/terminal_bench/harness/). The [search instructions](examples/benchmarks/terminal_bench/search/) for analysis, proposals and review live separately, outside the files candidates can edit.

### Where the data comes from

The [built-in tasks](src/nanorsi/templates/default/tasks/) ship with inputs and checks. The [word count task](src/nanorsi/templates/default/tasks/wordcount/) asks for the three most frequent words in `notes.txt`, one per line in `out/top3.txt`. Its [checker](src/nanorsi/templates/default/tasks/wordcount/check.py) tests file existence, line count, ranking and format. A trial earns the fraction of checks it passes.

On [Terminal-Bench](examples/benchmarks/terminal_bench/README.md), Harbor starts a container and runs the benchmark's own tests. Each trial in this pilot earned zero or one. Only training tasks are available during search. Validation, test and optional holdout tasks open after freezing. A verifier that could not run leaves a missing grade, distinct from a failed check.

**Bring your own tasks.** Give each task a unique `task_id`, a fixed `split` and instructions the agent can act on. For local tasks, prepare input files in a directory and check the output with an independent program. For other sandboxes, follow the [runner and evaluator protocols](docs/specification.md#rollout-and-evaluator-protocols). The ledger pins the tasks and seed at the start of a run. Create a new workspace when changing tasks.

[Source walkthrough](src/README.md) · [Examples and adapters](examples/README.md) · [Kernel specification](docs/specification.md) · [Design decisions](docs/design/minimal-rsi-v0.7.md)

## Search algorithm

**Within a task**, the model uses tool output to decide what to do next. **Across tasks**, the search uses training traces to propose edits that can carry into the next round. The seed and candidates face the same training tasks. Held-out tasks play no part in selection.

In this run, the same selector accepted a cost increase in round one and rewarded a saving in round two.

### Round one · Why accept a more expensive agent?

In the [university graph task](https://github.com/harbor-framework/terminal-bench-2/blob/2fd12b88aafdd04a52c298e3940bcb189f9766d6/sparql-university/instruction.md), the seed's query ran but missed one qualifying professor. The agent had seen truncated output and relied on a manual check.

`r0B` flagged missing output, instructed the agent to reread it in chunks, enabled a check before finishing and added a self-verification skill. Training passes rose from 3/4 to 4/4. Average tokens per trial rose from 80,068 to 180,874. The gain exceeded the selection tolerance and the extra cost stayed within the allowed limit.

### Round two · Why replace a perfect score?

On step 19 of a [log-matching trial](https://github.com/harbor-framework/terminal-bench-2/blob/2fd12b88aafdd04a52c298e3940bcb189f9766d6/regex-log/instruction.md), the model wrote `done` on its own line and the parser missed it. `r1B` recognized that completion signal and kept truncation warnings when condensing history. Both versions passed 4/4. At 142,479 tokens per training trial, `r1B` used **21.2% fewer tokens** than `r0B`. Several edits changed together, so we can't isolate their individual effects.

The [selector](src/nanorsi/select.py#L44-L76) first checks that a candidate scores at least the historical best minus the tolerance. Gains above that tolerance must meet a cost cap. Within the band, the rule also weighs cost and structural novelty. If nobody qualifies, the current agent stays. The tolerance of `0.017` is a search setting and carries no guarantee of statistical significance.

### What if you change one selection rule?

Use the second round's recorded values in the [cost rule](src/nanorsi/select.py#L44-L53). When scores tie and a candidate introduces no new structure, only one term matters under these settings. Run this from the checkout root without a model.

```bash
PYTHONPATH=src python3 - <<'PY'
from nanorsi.config import EvolveConfig
from nanorsi.select import cost_rule

change = (142478.75 - 180874) / 180874
for weight in (15, 0):
    ok, reason = cost_rule(0, change, 0, 0.017, EvolveConfig(w_c=weight))
    print(weight, ok, reason)
PY
```

At weight 15 the merit is about +3.18, so B qualifies. At zero the merit is exactly zero and falls short of the strict positive threshold. A passed only 2/4, so the search would keep `r0B`. This explains one recorded decision. It cannot tell us how `r0B` would have performed on test.

## Terminal-Bench 2.0 pilot

After freezing, the seed and `r1B` each ran twice on the same four test tasks. All 16 trials received grades. Each cell shows passes and total tokens over both trials.

| Test task | Seed | Frozen r1B |
| --- | ---: | ---: |
| Recreate code from an image | 2/2 · 582,781 | 2/2 · 133,505 |
| Schedule under constraints | 2/2 · 43,679 | 2/2 · 51,840 |
| [Process invoices and total the amounts](https://github.com/harbor-framework/terminal-bench-2/blob/2fd12b88aafdd04a52c298e3940bcb189f9766d6/financial-document-processor/instruction.md) | 1/2 · 602,790 | **2/2** · 688,635 |
| [Edit a million-row CSV with Vim macros](https://github.com/harbor-framework/terminal-bench-2/blob/2fd12b88aafdd04a52c298e3940bcb189f9766d6/large-scale-text-editing/instruction.md) | 0/2 · 247,953 | **1/2** · 407,201 |
| **Total** | **5/8** · **1,477,203** | **7/8** · **1,281,181** |

Both tasks with an extra pass used more tokens. Average tokens per test trial fell **13.3%** overall, mainly because of the image task. In one invoice trial the seed finished normally at step 47 but got an amount wrong. In another the frozen agent reached the 60-step limit and passed every check. The tests grade the files on disk.

**Run costs.** The pilot used an Apple M1 Pro with 32 GiB of memory, GLM-5.3 with thinking disabled, temperature 0 and three workers. Search through final verification took 93 minutes 19 seconds, excluding downloads and reference checks. The run started 39 task executions and 23 search-role calls. The ledger recorded about 6.75 million tokens. Usage was missing for 81 replies from interrupted training attempts, so the actual total is unknown. The test averages exclude search costs.

**What can we conclude?** The frozen agent passed two more trials in this run. Four tasks, one search and a fixed evaluation order leave repeatability unresolved. Test the next improvement on fresh tasks kept out of development. Version 0.7 keeps the improver's roles and instructions fixed. The [v0.6 recursion study](examples/results/terminal-bench-v0.6/README.md) separately tested whether letting the improver rewrite itself helped. Both groups adopted only one change, before the first self-edit, so the study couldn't attribute a gain to recursion.

[Run code at f4082c0](https://github.com/xxwtiancai/nanoRSI/commit/f4082c061cd8408f7f1e0c1e8cb6282f299a92ae) · [Task split](examples/results/terminal-bench-v0.7/split.json) · [Evidence and exclusions](examples/results/terminal-bench-v0.7/README.md) · [Replay source](examples/results/terminal-bench-v0.7/collect.py)

## Reproduce and extend

- **Run one stage at a time.** In a prepared workspace, run `nanorsi evolve`, `freeze`, `eval`, `report` and `verify` in sequence, adding `--workspace ./tb` to each `nanorsi` command. If the budget runs out, resume the search before freezing. After freezing, each agent can complete one evaluation per held-out split.
- **Check the environment.** Run `python3 demo.py` for one local search round with scripted replies. Inspect the files and report in `nano-demo/`. Choose a new directory name for another run.
- **Build your own.** The [ten lessons and interactive exercises](docs/tutorial/README.md) use a separate practice program. Open `docs/index.html#en-course` in your browser from the checkout. The practice scores are separate from the pilot results above.
- **Explore the research.** The [research notes](docs/research/notes/README.md) group papers by what they improve and document the limits of reproduction. The [experiment index](examples/results/README.md) lists measurements from this project.

[Documentation](docs/README.md) · [Project charter](docs/PROJECT_CHARTER.md) · [Contributing and tests](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [CI](https://github.com/xxwtiancai/nanoRSI/actions/workflows/ci.yml) · [Apache-2.0](LICENSE)

OpenAI provided six months of ChatGPT Pro through [Codex for Open Source](https://openai.com/form/codex-for-oss/) to support nanoRSI development and testing.
