# nanoRSI documentation

[Project and quick start](../README.md) · [中文首页](../README.zh-CN.md) · [Source guide](../src/README.md) · [Experiment records](../examples/results/README.md)

## Work with the current search

| Question | Where to look |
| --- | --- |
| What does the search change? | [Project charter](PROJECT_CHARTER.md) and the [seed agent](../src/nanorsi/templates/default/harness/agent.py) |
| What happens between a failed task and an accepted edit? | [One round](specification.md#a-round) and its [implementation](../src/nanorsi/evolve.py#L74-L98) |
| How do I repeat a run or inspect a frozen agent? | [Terminal-Bench guide](../examples/benchmarks/terminal_bench/README.md) and the [GLM-5.3 pilot](../examples/results/terminal-bench-v0.7/README.md) |
| How do I interpret scores, costs and missing trials? | [Scoring](specification.md#scores-and-honesty) and [paired results](specification.md#paired-results) |
| Where can I plug in my own benchmark? | [Task manifest](../src/nanorsi/tasks.py) and [command protocols](specification.md#rollout-and-evaluator-protocols) |
| What can run on my machine? | [Execution and credential boundaries](../SECURITY.md) |
| How do I change the code and check it? | [Contributing](../CONTRIBUTING.md) and [release notes](../CHANGELOG.md) |

## Research and earlier designs

The [v0.7 design record](design/minimal-rsi-v0.7.md) explains the move to a fixed
improver and training-only search. The [v0.6 two-arm study](../examples/results/terminal-bench-v0.6/)
asked whether letting the improver edit itself helped. Its selection used validation tasks.
The [v0.5](v0.5/) and [v0.4](v0.4/) documents describe older implementations.

For prior work, browse the [research notes](research/notes/README.md) or the
[archived survey](research/industry-rsi/README.md). Reported paper results and
[local measurements](../examples/results/README.md) have different sources.

## Build a small version yourself

[中文十课](tutorial/README.zh-CN.md) · [English course](tutorial/README.md).
The exercises use a separate scripted environment. They do not modify the default agent.
Open `docs/index.html` in a local browser and choose the course for interactive examples.
