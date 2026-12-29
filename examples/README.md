# Examples

## Replay a real search

From the repository root, use Python 3.11+ to check the
[v0.7 Terminal-Bench pilot](results/terminal-bench-v0.7/README.md) offline.
No installation, API key or Docker is needed.

```bash
python3 replay.py
```

Follow `seed → r0B → r1B`. The [launcher](../replay.py) runs the
[study script](results/terminal-bench-v0.7/collect.py), which rebuilds both
decisions from training trials using the [selector](../src/nanorsi/select.py).
It then checks the recorded test results, 5/8 for the seed and 7/8 for the
frozen agent. Each agent ran twice on each of four tasks. Replay uses the
original verdicts and makes no new model requests.

## Inspect the selected agent

With Git on your path, export the frozen harness to a **new** directory.

```bash
python3 replay.py --export ./r1B
```

The Terminal-Bench seed combines the [agent loop](../src/nanorsi/templates/default/harness/agent.py)
with [benchmark prompts and settings](benchmarks/terminal_bench/harness/).
The [winning patch](benchmarks/terminal_bench/variants/glm53-r1b.patch)
changes the loop, `policy.toml` and `tool_guidance.md`, and adds
`skills/self-verify/SKILL.md`. The export checks the harness against the
frozen version in the [ledger](results/terminal-bench-v0.7/ledger.jsonl).
Look for seven files and digest `c0e4e5db6b00dc89`.

To use that version as the **seed of a new search**, add `--harness ./r1B` to
the [workspace preparation command](benchmarks/terminal_bench/README.md#3-prepare-a-new-workspace).
To repeat the original study, start from the default seed and the
[pilot's custom split](results/terminal-bench-v0.7/README.md#repeat-the-protocol).
Review [execution risks](../SECURITY.md) first. Candidate Python can run on
the host even when Docker runs task commands. Live requests may incur charges.

## Run or extend nanoRSI

| Goal | Entry point |
| --- | --- |
| Execute a local search without a model | [`python3 demo.py`](../demo.py) uses scripted replies and real file checks. Inspect `nano-demo/reports/report.md` and `nano-demo/harness.final/`. |
| Run a benchmark with your model | [Terminal-Bench setup and budgets](benchmarks/terminal_bench/README.md). The default `mini` profile uses different test tasks from the pilot. |
| Add a benchmark | Implement the [runner and evaluator protocols](../docs/specification.md#rollout-and-evaluator-protocols). See how the [Terminal-Bench runner](benchmarks/terminal_bench/runner.py) returns the verifier's score. |
| Investigate a previous result | The [study index](results/README.md) groups earlier experiments by question, including the [v0.6 fixed-improver control](results/terminal-bench-v0.6/README.md). |
