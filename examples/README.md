# Examples

| Path | What it is |
| --- | --- |
| [`benchmarks/`](benchmarks/) | Public benchmarks attached through the runner and evaluator protocols; start with [`benchmarks/terminal_bench/`](benchmarks/terminal_bench/) |
| [`results/`](results/) | Every published study, including those of earlier cores, kept unchanged |
| [`v0.5/`](v0.5/) | The Harness²-shaped core, its tests and the LAB adapter, archived |
| [`v0.4/`](v0.4/) | The first core's task packs and runners, archived |

The core carries no benchmark code. A benchmark lives in an adapter that answers
`NANORSI_REQUEST` with a rollout and `NANORSI_EVAL_REQUEST` with a score produced by the
benchmark's own checks.
