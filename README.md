<p align="center">
  <img src="docs/assets/brand/nanorsi-hero.png" alt="nanoRSI — Small code. Measurable change." width="100%">
</p>

<p align="center"><strong>See how an agent improves its code while the model stays fixed.</strong></p>

<p align="center">
  <a href="https://github.com/xxwtiancai/nanoRSI/actions/workflows/ci.yml"><img src="https://github.com/xxwtiancai/nanoRSI/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&amp;logoColor=white" alt="Python 3.11+"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/runtime_dependencies-0-f4512c" alt="Zero third-party runtime dependencies"></a>
  <a href="CHANGELOG.md"><img src="https://img.shields.io/badge/version-0.7.0-f4512c" alt="Version 0.7.0"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-171717" alt="Apache-2.0 license"></a>
</p>

<p align="center">
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#use-a-model">Use a model</a> ·
  <a href="examples/benchmarks/terminal_bench/">Terminal-Bench</a> ·
  <a href="docs/research/notes/">Research notes</a>
</p>

## Terminal-Bench 2.0 pilot

With **GLM-5.3** held fixed, nanoRSI edited the agent over two rounds, then froze it. We ran the seed and frozen agents twice each on four tasks held out from search.

| Held-out results | Seed | Frozen agent (`r1B`) | Change |
| --- | ---: | ---: | ---: |
| Trials passed | 5/8 (62.5%) | 7/8 (87.5%) | **+25 percentage points** |
| Mean agent tokens per trial | 184,650 | 160,148 | **−13.3%** |

The agent improved on two tasks and tied on two. This single run is too small to establish a repeatable gain across the benchmark. Token counts above exclude search.

[See the four tasks and verify the results](examples/results/terminal-bench-v0.7/) · [Try the frozen agent](examples/benchmarks/terminal_bench/#try-a-frozen-harness)

## Quick start

Run one round from the repository root with **Python 3.11+** and Bash. No install, API key or Docker required. On Windows, use WSL.

```bash
python demo.py
```

The agent says “done” before it writes a file. On the next attempt, a reminder prompts it to check its work and create the missing file. The two runs differ by [one setting](src/nanorsi/templates/default/harness/policy.toml).

```diff
-verify_before_done = false
+verify_before_done = true
```

Open **`nano-demo/reports/report.md`** to see which version won. The demo uses [scripted replies](src/nanorsi/templates/demo.json). File operations, grading and selection run locally. The scores illustrate the workflow only.

<details>
<summary>Need a checkout or a fresh demo?</summary>

```bash
git clone https://github.com/xxwtiancai/nanoRSI.git
cd nanoRSI
python demo.py
```

Existing folders stay intact. Choose a new one with `python demo.py another-demo`. If your default Python is older, try `python3.11 demo.py` or a newer interpreter.

</details>

## How the agent changes

![Analyze traces, edit a candidate, check it and select the starting point for the next round](docs/assets/brand/search-loop.svg)

nanoRSI implements the core search loop from [Google RRSI](https://github.com/google-research/rrsi) in at most 2,500 lines of standard-library Python. The model weights stay fixed. The search can edit the [agent’s Python loop](src/nanorsi/templates/default/harness/agent.py), prompts, tools and settings.

1. **Read the traces.** Identify recurring failures and behaviors worth keeping.
2. **Edit a copy.** State the hypothesis behind each change. Later rounds allow fewer changes per candidate.
3. **Check the proposal.** Screen for task-specific shortcuts and out-of-scope edits. Dry-run the agent before grading it with the tasks’ own tests.
4. **Select the next agent.** Account for the best score so far, evaluation noise and token cost. Keep the current version if no candidate qualifies.

## Use a model

> **Run in an isolated environment.** Generated Python and Bash can run with your permissions. Even with Docker for the tasks, candidate Python can run on the host. Live calls may incur charges. [Security guide](SECURITY.md)

Install in a virtual environment. Replace the model name, Chat Completions endpoint and key file path. Keep the one-line key file outside the repository and workspace.

```bash
python -m pip install -e .
nanorsi run --workspace ./lab \
  --model YOUR_MODEL \
  --base-url https://example.com/v1 \
  --api-key-file \
    ~/.nanorsi/keys/provider.key
```

`run` searches, freezes the selected agent, scores it on test tasks, writes the report and verifies the ledger. Resume with `nanorsi run --workspace ./lab`. Check the setup with `nanorsi doctor --workspace ./lab`.

| Question | Where to look in the workspace |
| --- | --- |
| Which agent won and how many tokens did it use? | `reports/report.md` |
| What changed in the code? | `diff -ru harness harness.final` |
| Why was a change accepted or rejected? | `.nanorsi/rounds/r0/` and `reports/report.json` |

## Explore further

- **Read the code.** Start with [one round](src/nanorsi/evolve.py) and the [selection rule](src/nanorsi/select.py). The [specification](docs/specification.md) lists differences from the paper.
- **Run a benchmark.** Follow the [Terminal-Bench 2.0 guide](examples/benchmarks/terminal_bench/). The eight bundled practice tasks are for learning and installation checks.
- **Compare experiments.** The [v0.7 pilot](examples/results/terminal-bench-v0.7/) tested changes to the agent. The [v0.6 controlled study](examples/results/terminal-bench-v0.6/) separately tested whether the improver benefits from rewriting its own instructions. That question remains open.
- **Get involved.** [Research notes](docs/research/notes/) · [Design decisions](docs/design/minimal-rsi-v0.7.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

---

<p align="center">
  <strong>Six months of ChatGPT Pro sponsored by OpenAI</strong><br>
  Thanks to <a href="https://openai.com/form/codex-for-oss/">Codex for Open Source</a>, we’ll use Codex to develop and test nanoRSI.
</p>
