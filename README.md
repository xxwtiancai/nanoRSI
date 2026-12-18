<p align="center">
  <img src="docs/assets/brand/nanorsi-hero.png" alt="nanoRSI — Small code. Measurable change." width="100%">
</p>

<p align="center"><strong>The minimind of recursive self-improvement.</strong><br>
A frozen model. A harness it acts through. An improver that edits the harness from execution evidence —<br>
and whose own instructions sit in the same harness, behind the same gate.</p>

<p align="center">
  <a href="https://github.com/xxwtiancai/nanoRSI/actions/workflows/ci.yml"><img src="https://github.com/xxwtiancai/nanoRSI/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&amp;logoColor=white" alt="Python 3.11+"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/runtime_dependencies-0-f4512c" alt="Zero third-party runtime dependencies"></a>
  <a href="CHANGELOG.md"><img src="https://img.shields.io/badge/version-0.6.0-f4512c" alt="Version 0.6.0"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-171717" alt="Apache-2.0 license"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#the-loop">The loop</a> ·
  <a href="#a-real-benchmark-terminal-bench-20">A real benchmark</a> ·
  <a href="#results">Results</a> ·
  <a href="#how-to-read-a-run">How to read a run</a> ·
  <a href="docs/research/notes/">Research notes</a> ·
  <a href="README.zh-CN.md">简体中文</a>
</p>

---

nanoRSI is to recursive self-improvement what
[minimind](https://github.com/jingyaogong/minimind) is to LLM training: the whole
process, small enough to read in an afternoon and to run on one laptop, with nothing
simulated. The model never changes. What changes is the harness around it — its
instructions, memory, skills and loop policy — and the improver that changes it, which
is itself part of the harness. The core is fourteen modules and about 1,700 lines of
standard-library Python; every rollout, score, improver call and decision is a
hash-chained ledger event.

| What is editable | How an edit is admitted | What stays honest |
| --- | --- | --- |
| instructions · guardrails · memory · tool guidance · skills · scripts · loop policy · **the improver's own instructions and lessons** | children are scored by the benchmark's own tests on a validation split, with the parent re-measured in the same session; only a strictly better child is kept | the test split is scored once, after a freeze; the seed harness and the splits are pinned in the ledger; `verify` fails on any rewrite |

## Quick start

Minutes, on any OpenAI-compatible endpoint:

```bash
git clone https://github.com/xxwtiancai/nanoRSI.git && cd nanoRSI
python3 -m venv .venv && source .venv/bin/activate && pip install -e .

nanorsi new ./lab --goal "Make the terminal agent finish every task correctly"
nanorsi configure --workspace ./lab --model YOUR_MODEL --base-url https://api.example.com/v1 \
  --api-key-file ~/.nanorsi/keys/provider.key        # the key stays outside the workspace
nanorsi doctor --workspace ./lab --check-model

nanorsi evolve --workspace ./lab      # generations: evidence → diagnosis → children → validation → keep the best
nanorsi freeze --workspace ./lab      # pin the standing harness as `final`
nanorsi eval  --workspace ./lab        # score seed and final on the test split, once
nanorsi report --workspace ./lab && nanorsi verify --workspace ./lab
```

The starter ships a seed harness for the built-in terminal agent, the improver's
instructions, and an eight-task smoke benchmark with fixed train / val / test splits and
programmatic checks. It exercises the whole loop offline and is not evidence of
anything. Open `reports/report.md` afterwards: it lists each generation's failure
families, every hypothesis with its validation result, what the loop changed in the
harness, and what the improver rewrote in itself.

## The loop

```text
generation g
  evidence    run the parent harness on the train split; the benchmark's tests score each rollout.
              Its earlier validation rollouts count as evidence too (test rollouts never do)
  diagnose    the improver groups the failures into families, each with quoted evidence
  self-edit   (recursive mode) the improver rewrites its own instructions from the generation record
  prescribe   one child per family: one or two harness edits under a falsifiable hypothesis
  validate    parent and children scored on the val split in the same session
  select      adopt a child only if it passes strictly more val tasks than its parent; otherwise stall
freeze → the standing harness becomes `final`; seed and final are scored once on the test split
```

One harness serves the whole task set, so an adopted child is a better *system* for the
next generation, not a per-task tweak. `iterative` mode runs the identical loop with the
improver frozen; the difference between the two modes is what the recursion is worth.

## A real benchmark: Terminal-Bench 2.0

Terminal-Bench is where harness quality is measured in public: with one model held
fixed, harness work alone moved it from 52.8 % to 66.5 %. Every task ships its own
tests, so the reward is programmatic — the signal v0.5 lacked. nanoRSI attaches it
through two command protocols and keeps the core free of benchmark code
([adapter](examples/benchmarks/terminal_bench/)):

```bash
uv tool install harbor && pip install -e .        # Harbor runs Terminal-Bench (Apache-2.0); Docker must be running
python examples/benchmarks/terminal_bench/prepare.py prepare ./tb-nano --model YOUR_MODEL \
  --base-url https://api.example.com/v1 --api-key-file ~/.nanorsi/keys/provider.key
nanorsi evolve --workspace ./tb-nano && nanorsi freeze --workspace ./tb-nano && nanorsi eval --workspace ./tb-nano

# On another machine, first find which tasks can grade themselves there, then draw that machine's split:
python examples/benchmarks/terminal_bench/health.py --out health.json --config examples/benchmarks/terminal_bench/harbor_config.example.yaml
python examples/benchmarks/terminal_bench/prepare.py draw-splits --health health.json
```

A task enters a split only if its own reference solution passes on the machine that
runs the study: one that cannot grade its own solution cannot grade an agent. The split
drawn on the pilot machine is committed (`splits/nano.json`, 8 / 6 / up to 12 tasks —
8 / 6 / 10 there); train / val / test are a seeded, category-stratified draw over the
healthy tasks and the healthy remainder is a holdout the loop never touches. The `nano`
profile is a complete run in about two hours on one laptop; the measured costs are in
the [design note](docs/design/minimal-rsi-v0.6.md).

## Results

Nothing is claimed yet on Terminal-Bench: the controlled study is the next step and
will be published under [examples/results/](examples/results/) with its ledger, budgets
and excluded tasks.

What has been measured so far (one MacBook Pro M1, GLM-5.3):

| Measurement | Value |
| --- | --- |
| Official Terminus-2 + GLM-5.3 on six short Terminal-Bench 2.0 tasks | 5 / 6 passed; 16 min for six trials at three workers |
| One rollout on those tasks | 4–9 steps, ≈ 20 k input tokens (≈ 80 % cached), ≈ 6 k output, 2–4 min |
| nanoRSI v0.6 on the smoke benchmark, two generations, recursive | 22 rollouts, 5 improver calls, 142 k input / 10.6 k output tokens; 209 s to evolve, 100 s to test |

Studies of the earlier cores stay published unchanged under
[examples/results/](examples/results/) — including the three LAB rounds that showed why
a model's opinion cannot be the selection signal ([v0.5](examples/results/harness2-lab-nanorsi/README.md)).

## How to read a run

- `reports/report.md` — the generation table, the accepted edits, the test result with
  its bootstrap band, the budget. A derived view: regenerate it any time.
- `.nanorsi/ledger.jsonl` — the only truth. `nanorsi verify` checks the hash chain.
- `.nanorsi/archive/<label>/` — every child harness exactly as it was validated.
- `harness/` is the seed and never changes during a run; `harness.final/` is written at
  the freeze.

A stall is a result: it means no child beat the re-measured parent. A tied score is a
rejection. An edit that names a task, breaks validation or changes nothing is sent back
to the model once, then recorded and never evaluated.

## Honesty rules

Author results are not local reproductions. Negative and null results are kept. No
claim that general recursive self-improvement is solved, that gains are guaranteed, or
that returns accelerate. Validation scores drive selection and are the only scores the
improver sees. Budgets, failed calls and unknown costs stay visible. The agent loop is
fixed code: the improver changes text and policy, and nothing the model writes is
executed by the loop. When the fixed code itself turns out to be the problem, that is
reported as a finding and fixed in the open, not left for the improver to paper over
with instructions.

## License

Apache-2.0. Harness² (Apache-2.0) informed earlier versions; Terminal-Bench and Harbor
(Apache-2.0) are used as installed dependencies. No upstream code is copied.
