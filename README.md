<p align="center">
  <img src="docs/assets/brand/nanorsi-hero.png" alt="nanoRSI" width="480">
</p>

<p align="center">
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#use-a-model">API setup</a> ·
  <a href="#run-terminal-bench">Benchmark</a> ·
  <a href="#terminal-bench-20-pilot">Results</a>
</p>

**Run an agent self-improvement experiment with your own model.** The model tackles tasks, analyzes failures, proposes code changes and reviews candidates. Its weights stay fixed. Task checks supply the scores and nanoRSI selects the next agent.

## Quick start

**A live search requires a model endpoint and a valid API Key.** This walkthrough uses GLM-5.3 and Terminal-Bench 2.0. You need Git, Python 3.11+, Bash and Docker. On Windows, use WSL. Without Docker, complete the model setup and use the [practice tasks](#run-the-practice-tasks). They also call your model.

> [!WARNING]
> Use a disposable, isolated environment and a limited API key. Generated Python and Bash can run with your permissions. Candidate Python can run on the host even when Docker runs the tasks. Model calls may incur charges. Read the [security guide](SECURITY.md) first.

<a id="use-a-model"></a>

### 1. Clone and install

```bash
git clone https://github.com/xxwtiancai/nanoRSI.git
cd nanoRSI
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
nanorsi --version
```

Already cloned the repo? Start at line three from its root. If needed, use `python3.11` or a newer interpreter to create the environment. Expect `nanoRSI 0.7.0`. In a new terminal, return to the repo root, activate the environment again and set the variables below.

### 2. Set the model, endpoint and API key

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

### 3. Check Docker and Harbor

Start Docker. If you use `uv`, install the tested [Harbor](https://github.com/laude-institute/harbor) version with `uv tool install harbor==0.28.0`.

```bash
docker info
harbor --version
```

### 4. Prepare a fresh experiment

Use the [published task split](examples/results/terminal-bench-v0.7/split.json). The model searches on a university graph query and a log-matching task for two rounds, with two candidates per round and two trials per task. Four other tasks are reserved until the agent is frozen.

The first setup downloads the tasks and caches tools. Let `prepare` create a new `tb/` workspace with the original seed. The `nano` profile reads the custom split, and the following flags set the actual scale.

```bash
python examples/benchmarks/terminal_bench/prepare.py prepare ./tb \
  --profile nano --split-file examples/results/terminal-bench-v0.7/split.json \
  --model "$MODEL_ID" \
  --base-url "$MODEL_BASE_URL" \
  --api-key-file "$MODEL_KEY_FILE" \
  --rounds 2 --candidates 2 --trials 2 --workers 3 --delta 0.017 \
  --max-rollouts 48 --max-calls 62 --runner-timeout-s 4200
nanorsi doctor --workspace ./tb
```

Look for `dry run ok` and `train 2, val 2, test 4`. This local check makes no model request. To test the API key and connection first, optionally run `nanorsi doctor --workspace ./tb --check-model`. That sends a live request.

### 5. Start the live search

**The next command calls the model and may incur charges.** The budget covers up to 48 rollout reservations and 62 search-role invocations. Each can involve multiple model requests. Infrastructure failures can trigger an extra Harbor attempt within a rollout. The published run took about 93 minutes on an M1 Pro, excluding setup.

```bash
nanorsi run --workspace ./tb
cat tb/reports/report.md
```

Resume an interrupted run with `nanorsi run --workspace ./tb`. Read the report in this order.

1. **Rounds** shows which candidate won. Inspect `tb/.nanorsi/rounds/r0/` for the first round’s diagnosis, proposals and reviews.
2. **Selected agent** identifies the frozen version. Compare `tb/harness/` and `tb/harness.final/`. If the seed remains, no candidate won.
3. **Test results** shows the scores and graded trial counts. A new run may select different edits or show no improvement.

[Other run sizes and troubleshooting](examples/benchmarks/terminal_bench/) · [Published results](#terminal-bench-20-pilot)

## How the agent changes

**The following example comes from a completed GLM-5.3 run.** Each round compares two candidates, A and B. The fractions show passes on the graph query and log task. The initial agent is `seed`.

```text
Agent  Passes   Tokens/run  Decision
seed  1/2 + 2/2     80,068  start
r0A   1/2 + 2/2    114,638  rejected
r0B   2/2 + 2/2    180,874  selected
r1A   0/2 + 2/2    264,557  rejected
r1B   2/2 + 2/2    142,479  selected
Selected: seed -> r0B -> r1B
```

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

This run froze `r1B`. Each agent ran twice on each of four tasks that played no part in selection.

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

[Run record and limitations](examples/results/terminal-bench-v0.7/) · [Try the frozen agent](examples/benchmarks/terminal_bench/#try-a-frozen-harness) · [Compare the v0.6 recursion study](examples/results/terminal-bench-v0.6/)

## Optional offline checks

`collect.py` reads the [public ledger](examples/results/terminal-bench-v0.7/ledger.jsonl) and recomputes the recorded decisions and scores. This check needs no API key because it makes no model calls, creates no new agents and runs no benchmark tasks.

```bash
PYTHONPATH=src python3 examples/results/terminal-bench-v0.7/collect.py
```

**Try it.** The numbers in parentheses after each task are total tokens. Both tasks with extra passes used more tokens. How did the average still fall? Compare the two totals for `code-from-image`.

<details>
<summary>Optional · Run a scripted smoke test locally without an API key</summary>

```bash
python3 demo.py
cat nano-demo/.nanorsi/rounds/r0/A/diff.patch
cat nano-demo/reports/report.md
```

[Scripted replies](src/nanorsi/templates/demo.json) drive the practice tasks. The commands, grading and selection run locally in `nano-demo/`. Use `python3 demo.py another-demo` to run again in a new folder. This separate exercise produces its own scores.

</details>

## Run the practice tasks

**This alternative also requires an API key.** Complete [model setup](#use-a-model) to run the eight bundled exercises without Docker. Skip this section if you chose the benchmark.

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
