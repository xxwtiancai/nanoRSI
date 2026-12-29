# Experiment records

## Terminal-Bench 2.0

**[v0.7 · Did the selected agent transfer to other tasks?](terminal-bench-v0.7/README.md)**
The GLM-5.3 search used two training tasks and kept the search roles fixed.
Across four held-out tasks, the seed passed 5/8 trials and the frozen agent
passed 7/8. Two tasks improved and two tied. One small run leaves
repeatability open.

From the repository root with Python 3.11+, run the first command to replay
the decisions offline. The optional second command also uses Git to export
the selected agent to a new directory.

```bash
python3 replay.py
python3 replay.py --export ./r1B
```

The [149 public events](terminal-bench-v0.7/ledger.jsonl) let you check
the selection and scores against the [task split](terminal-bench-v0.7/split.json).
The [study notes](terminal-bench-v0.7/README.md#follow-the-decisions) explain
individual failures and the limits of the redacted record.
[Inspect the exported files or start a new run](../README.md#inspect-the-selected-agent).

**[v0.6 · Did rewriting the improver help?](terminal-bench-v0.6/README.md)**
This earlier search selected on validation tasks. Both groups adopted their
only change in generation one, before the first improver rewrite. The
[generation records](terminal-bench-v0.6/README.md#the-two-arms-generation-by-generation)
show why those adoptions cannot establish a benefit from rewriting.

## Earlier studies by question

Each record describes its own code, model, task split and scoring rules.
Use the recorded revision for historical commands. Some adapters now live
under [v0.5](../v0.5/README.md) or [v0.4](../v0.4/).

### What changed when the agent loop changed?

- [Harness² on LAB, simplified pilot](harness2-lab/README.md) compares two executions of the starting agent with a single recursion step. See how a missing deliverable affects the mean.
- [Harness² with OpenCode](harness2-lab-opencode/README.md) uses the upstream pipeline on the [same eight tasks](harness2-lab-opencode/setup/split-eight.json) and documents the model substitutions.
- [nanoRSI v0.5 on LAB](harness2-lab-nanorsi/README.md) compares implementations. In a later run, two recovered failures accounted for the net gain across 29 graded tasks.

### Did a skill help on new tasks?

- [ALFWorld with GLM-5.3](alfworld-phase2/README.md) reached 12/12 with and without the skill. Inspect the rejected edits when the test set leaves no room to improve.
- [ALFWorld with Flash](alfworld-flash/README.md) records the [accepted fourth proposal](alfworld-flash/attempt4-proposal.diff). The initial gain did not replicate.
- [ALFWorld replication](alfworld-flash-replication/README.md) repeats the test panel three times and measures variation between identical skills.
- [HumanEval](humaneval-coding/README.md) compares three draws on 36 problems, including a control with skills disabled.
- [Frozen proposer versus self-use](live-skills-frozen-selfuse/README.md) shows both groups passing the same two of three unseen tasks.

### Why did a proposal pass or fail?

- [Selector dry run](selector-dryrun/README.md) replays a scripted one-line fix to count how often a wide noise band blocks it.
- [Live selector pilot](selector-pilot-live/README.md) records a comparison where even the strict baseline accepted no proposal.
- [Gate diagnostic](gateability-diagnostic/README.md) replays an earlier ALFWorld edit. Compare the validation ties with the [follow-up test results](gateability-diagnostic/recheck-final.json).
- [Counterfactual challenge](counterfactual-live-ab/README.md) changes file and key names to expose a proposal that memorized validation answers.
- [Rejected-edit memory](rejected-memory-ab/README.md) asks whether showing past rejections prevents repeats. Neither group repeated a proposal.

### Which programs improved, and where did they fail?

- [OpenEvolve function minimization](openevolve-fnmin/README.md) provides the [initial](openevolve-fnmin/initial-program.py) and [selected](openevolve-fnmin/evolved-program.py) search algorithms.
- [Sine approximation and K-Module](glm53-real-tasks/README.md) illustrate the difference between testing on a denser grid and measuring one fixed target again.
- [BIG-Bench Hard](bbh-phase1/README.md) explains why the [selected Boolean parser](bbh-phase1/bool/evolved-program.py) still missed three examples.

### What did the early controls measure?

- [v0.4.0 demonstrations](v0.4.0/README.md) separate live proposals from CPU training. A parser passed all four final cases despite a [known failure](v0.4.0/README.md#known-counterexample) on another input.
- [v0.4.1 handwritten digits](recursive-digits-v0.4.1/README.md) compares checkpoint reuse with frozen, uniform and random controls across ten training seeds. This study updates model parameters.
