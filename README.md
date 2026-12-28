<p align="center">
  <img src="docs/assets/brand/nanorsi-hero.png" alt="nanoRSI" width="480">
</p>

<p align="center">
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="#quick-start">Replay</a> ·
  <a href="#use-a-model">Setup</a> ·
  <a href="#run-terminal-bench">Benchmark</a> ·
  <a href="#terminal-bench-20-pilot">Results</a>
</p>

**How can a query run successfully and still miss a professor?** In this Terminal-Bench 2.0 experiment, nanoRSI used a knowledge graph and a log parser to improve a terminal agent while keeping GLM-5.3 fixed. After two rounds, we froze the agent and tested it on new work, including invoice processing and a million-row CSV.

## Quick start

**Replay the real selection decisions locally.** You need Git, Python 3.11+ and Bash. The command runs nanoRSI’s [selector](src/nanorsi/select.py) on recorded trials without installing the package, calling a model or starting Docker. On Windows, use WSL.

```bash
git clone https://github.com/xxwtiancai/nanoRSI.git
cd nanoRSI
python3 --version
PYTHONPATH=src python3 examples/results/terminal-bench-v0.7/collect.py
```

Already cloned the repo? Run the last two lines from its root. If needed, replace `python3` with a newer interpreter such as `python3.11`.

The first round compares two candidates, `r0A` and `r0B`, with the original agent (`seed`). The fractions show passes on the graph query and log parser respectively. Token counts are averages per training trial.

```text
Agent  Passes   Tokens/run  Decision
seed  1/2 + 2/2     80,068  start
r0A   1/2 + 2/2    114,638  rejected
r0B   2/2 + 2/2    180,874  selected
r1A   0/2 + 2/2    264,557  rejected
r1B   2/2 + 2/2    142,479  selected
Selected: seed -> r0B -> r1B
```

This replays decisions from the [public measurement ledger](examples/results/terminal-bench-v0.7/ledger.jsonl). To generate new edits and solve the tasks yourself, [configure a model](#use-a-model) and [run the benchmark](#run-terminal-bench).

## How the agent changes

### Round 1 · Query a university knowledge graph

The [SPARQL task](https://github.com/harbor-framework/terminal-bench-2/blob/2fd12b88aafdd04a52c298e3940bcb189f9766d6/sparql-university/instruction.md) asks for professors who qualify under several conditions on rank, department, enrollment and location. For each person, the query must also list every country where they currently work.

In one seed trial, the agent saw truncated data and checked the query by hand. The file existed and the query ran, but the result missed one person. The search added explicit truncation warnings, guidance to reread missing sections and a check before accepting the first `done`.

**Why B?** Candidate `r0A` still passed 3/4 training trials and used 43% more tokens per trial than the seed. Candidate `r0B` passed the graph query twice, reaching 4/4 overall. The selection rule allowed its higher cost for that gain.

### Round 2 · Extract the last valid date from a log line

The [log task](https://github.com/harbor-framework/terminal-bench-2/blob/2fd12b88aafdd04a52c298e3940bcb189f9766d6/regex-log/instruction.md) requires a valid IPv4 address on the same line, the last qualifying date and careful handling of lookalikes embedded in other strings. Both trials passed. Why keep editing?

On step 19 of one `r0B` trial, the model wrote `done` on its own line and the parser rejected the reply. Candidate `r1B` added a fallback for that signal and kept truncation warnings in condensed history. Both versions passed 4/4, but `r1B` used **21.2% fewer tokens per training trial**. That broke the tie. Several edits changed together, so the run cannot isolate which edit saved tokens.

[Inspect the actual patch](examples/benchmarks/terminal_bench/variants/glm53-r1b.patch) · [Follow the decisions in the ledger](examples/results/terminal-bench-v0.7/#follow-the-decisions)

![Read traces, edit a candidate, review and test it, then select the next agent](docs/assets/brand/search-loop.svg)

The code, prompts and settings together form the **harness**. nanoRSI implements the core [RRSI](https://github.com/google-research/rrsi) search in at most 2,500 lines of standard-library Python. Follow `round_` in [evolve.py](src/nanorsi/evolve.py) to `judge` in [select.py](src/nanorsi/select.py).

## Terminal-Bench 2.0 pilot

### After freezing · Do the edits transfer to different work?

Read the `Held-out trials` section of the output. Each agent ran twice on each of four tasks that played no part in selection.

| Task | Seed | Frozen r1B |
| --- | ---: | ---: |
| [Process mixed invoices](https://github.com/harbor-framework/terminal-bench-2/blob/2fd12b88aafdd04a52c298e3940bcb189f9766d6/financial-document-processor/instruction.md) | 1/2 | **2/2** |
| [Edit a million-row CSV in Vim](https://github.com/harbor-framework/terminal-bench-2/blob/2fd12b88aafdd04a52c298e3940bcb189f9766d6/large-scale-text-editing/instruction.md) | 0/2 | **1/2** |
| Recreate code from an image | 2/2 | 2/2 |
| Schedule under constraints | 2/2 | 2/2 |
| **Total** | **5/8** | **7/8** |

- **Invoices.** Sort mixed JPGs and PDFs, extract amounts and VAT, and produce a reconciled CSV. One seed trial reported completion but passed only six of seven checks because an amount was wrong. One frozen trial reached the 60-step limit, yet its files passed all seven checks. The verifier grades the work on disk.
- **Vim macros.** The script must follow command restrictions and match the target file byte for byte. Both frozen trials triggered a final check. One still failed because it used a disallowed command. A reminder alone cannot guarantee correct output.

Pass rate rose from **62.5% to 87.5%** (+25 percentage points). Mean tokens per test trial fell from **184,650 to 160,148** (−13.3%), excluding search. Two tasks improved and two tied. Four distinct tasks are too few to establish a repeatable gain.

**Try it.** The numbers in parentheses after each task are total tokens. Both tasks with extra passes used more tokens. How did the average still fall? Compare the two totals for `code-from-image`.

[Run record and limitations](examples/results/terminal-bench-v0.7/) · [Try the frozen agent](examples/benchmarks/terminal_bench/#try-a-frozen-harness) · [Compare the v0.6 recursion study](examples/results/terminal-bench-v0.6/)

<details>
<summary>Optional · Run a scripted smoke test locally without an API key</summary>

```bash
python3 demo.py
cat nano-demo/.nanorsi/rounds/r0/A/diff.patch
cat nano-demo/reports/report.md
```

[Scripted replies](src/nanorsi/templates/demo.json) drive the practice tasks. The commands, grading and selection run locally in `nano-demo/`. Use `python3 demo.py another-demo` to run again in a new folder. This separate exercise produces its own scores.

</details>

## Use a model

To let a model propose its own edits, complete both steps below. Then choose [Terminal-Bench](#run-terminal-bench) or the [practice tasks](#run-the-practice-tasks).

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

## Run the practice tasks

**Use this route to try the full loop with your model.** The eight bundled exercises run without Docker. Skip this section if you chose the benchmark.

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

## Troubleshooting

- **Directory already exists.** Use a new directory for `demo`, `new` or `prepare`. Resume a configured experiment with `nanorsi run --workspace ./lab`. Create a fresh workspace for a different model or search protocol.
- **Command not found.** Run `source .venv/bin/activate` from the repo root, then `nanorsi --version`.
- **Connection failed.** Check model access, the key file and the URL. Avoid a duplicate `/chat/completions` suffix. Use `nanorsi doctor --workspace ./lab --check-model` for a live request. For Terminal-Bench, replace `./lab` with `./tb`.

[Specification](docs/specification.md) · [Research notes](docs/research/notes/) · [Design](docs/design/minimal-rsi-v0.7.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [CI](https://github.com/xxwtiancai/nanoRSI/actions/workflows/ci.yml) · [Apache-2.0](LICENSE)

---

OpenAI provided six months of ChatGPT Pro through [Codex for Open Source](https://openai.com/form/codex-for-oss/) to support nanoRSI development and testing.
