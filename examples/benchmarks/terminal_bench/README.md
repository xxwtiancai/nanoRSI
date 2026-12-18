# nanoRSI on Terminal-Bench 2.0

This adapter runs the nanoRSI loop on [Terminal-Bench 2.0](https://www.tbench.ai/)
(89 tasks, every one graded by its own test script) through
[Harbor](https://github.com/laude-institute/harbor). The core stays free of benchmark
code: nanoRSI speaks two command protocols and this directory is the only place that
knows what Harbor, Docker or a Terminal-Bench task is.

Nothing here is evidence yet. The controlled study is being run; its results go under
`examples/results/` with the ledger, budgets and excluded tasks.

## What the pieces do

```
health.py      run each task's own reference solution once; keep tasks with reward 1
prepare.py     draw-splits: seeded, category-stratified train / val / test from healthy tasks
               prepare: write a nanoRSI workspace with the manifest, the seed harness, the config
prepull.py     pull task images through a mirror and tag them with their official names
harbor_agent.py  three Harbor agents (see below)
runner.py      NANORSI_REQUEST → one Harbor trial (a second one only if the first was ungraded) → NANORSI_RESULT + score.json
harness/       the seed harness for the terminal agent (what the loop edits)
```

| Agent | Role |
| --- | --- |
| `NanoAgent` | nanoRSI's built-in terminal agent, driven from this process; one trial = one rollout under the harness named by `NANORSI_HARNESS_DIR` |
| `PreparedOracle` | the task's reference solution — used only by the health check |
| `PreparedTerminus2` | Harbor's own Terminus-2, unchanged — the reference line the evolved harness is compared with |

All three end by repeating the verifier's own `uv` bootstrap with retries. No task
file, test or solution is modified.

## Running a study

```bash
uv tool install harbor                                   # Apache-2.0; needs Docker running
export PATH="$PATH:$HOME/.local/bin"

# 1. Which tasks can grade themselves on this machine? (≈ 50 trials, overnight at 3 workers)
python health.py --out .omx/health.json --config harbor_config.example.yaml

# 2. Fix the split once. Writes splits/nano.json — commit it.
python prepare.py draw-splits --health .omx/health.json

# 3. Build a workspace (model, endpoint and key are yours; the key stays outside the workspace)
python prepare.py prepare ./tb-nano --model glm-5.3 \
  --base-url https://api.z.ai/api/coding/paas/v4 \
  --api-key-file ~/.nanorsi/keys/provider.key \
  --proxy http://host.docker.internal:7897            # omit on an open network
python prepull.py ~/.cache/nanorsi/terminal-bench-2 $(python -c "import json;print(' '.join(sum([v for k,v in json.load(open('splits/nano.json'))['splits'].items() if k!='holdout']],[])))")

# 4. The loop. `nano` profile: 8 train / 6 val / up to 12 test (10 in splits/nano.json) ≈ 2 h on one laptop.
nanorsi doctor --workspace ./tb-nano --check-model
nanorsi evolve --workspace ./tb-nano && nanorsi freeze --workspace ./tb-nano && nanorsi eval --workspace ./tb-nano

# 5. The transfer test: score the frozen harness on the healthy tasks the loop never touched.
python prepare.py prepare ./tb-holdout --profile holdout --model ... --base-url ... --api-key-file ...
nanorsi eval --workspace ./tb-holdout --harness evolved=./tb-nano/harness.final --harness seed=./tb-nano/harness
```

For the control arm, build a second workspace with `--mode iterative` (same split, same
seed, same budgets) and run step 4 again.

## Why every step exists

**Health first.** A task whose reference solution fails on the running machine — a
package mirror that is unreachable, an image that does not start — would score zero for
every agent alike and look like a harness failure. `health.py` runs the reference
solution once per task and only reward-1 tasks enter the split. The list of excluded
tasks is published with any result.

**A fixed, published split.** Terminal-Bench 2.0 has one test split and no official
train split, so the split is ours: among healthy tasks with an agent timeout of at most
900 s, `draw-splits` orders tasks by a seeded hash inside each category and deals them
round-robin into train, val and test. `splits/nano.json` records the rule, the seed and
the health row of every chosen task; it is committed, so a later run uses the same
split. The healthy tasks not dealt are the holdout; the tasks the health check rejected are
listed in `rejected_by_health` and never scored.

**The scoring is not separable from the run.** Terminal-Bench tests must execute inside
the container the agent just used, so the runner reports the rollout and its score
together: Harbor's verifier reward becomes `score.json` (`n_passed` 0 or 1, one
criterion per task).

**Ungraded is not zero.** If the verifier could not run for an infrastructure reason
(its `uv` download was reset, `apt` could not resolve a mirror), the trial is left
without a score, `infra-failure.txt` names the marker, and the runner starts one fresh
trial. A graded trial — pass or fail — is never repeated, so the retry cannot shop for
a better result. A rollout still ungraded after the fresh trial counts against the
budget and is never a zero for the harness: adoption is compared on the tasks graded
for both parent and child.

## Running Terminal-Bench on a restricted network

These were the facts on the pilot machine; the mitigation changes no task file.

| Fact | Mitigation |
| --- | --- |
| All 89 prebuilt images are amd64-only. | Rosetta emulation in Docker Desktop (≈ 1.8× CPU on a pure-Python loop). |
| Docker Hub returns 429 to anonymous pulls; the limit is shared per IP. | `prepull.py` pulls through `docker.1ms.run` and tags the official name. Do not run large registry censuses — manifest requests count as pulls. |
| Container egress to GitHub is reset intermittently; the host has a proxy. | A per-job Harbor config (`harbor_config.yaml`, written by `prepare.py --proxy`) gives task containers the host proxy. Package mirrors stay direct: `NO_PROXY` entries are plain domain suffixes, the form apt and curl both honour — `*.debian.org` is silently ignored by apt. |
| A container can stop answering a command; Harbor's own timeout then waits out the whole agent budget. | Each command runs as `timeout -k 5 <limit> bash -c …` inside the container (`runner.bounded`), so it ends with exit code 124 as on a local shell. |
| Every test script bootstraps `uv` from astral.sh at verify time, and the download is not retried by the script. | Every agent repeats that bootstrap with retries after it finishes (`prepare_verifier`); a trial whose verifier still could not run is ungraded and gets one fresh trial (`runner.py`). |

The proxy settings live only in the workspace's `harbor_config.yaml`; nothing in the
user's Docker or system settings is touched.

## Files a trial leaves behind

```
<run_dir>/result.json          the rollout: finished, steps, seconds, usage, error
<run_dir>/score.json           n_passed / n_criteria / all_pass / reward — or absent if ungraded
<run_dir>/infra-failure.txt    present only when the verifier could not run
<run_dir>/harbor/trial/<task>__*/agent/trajectory.md   the agent's full transcript
<run_dir>/harbor/trial/<task>__*/verifier/test-stdout.txt
<run_dir>/harbor-2/            the fresh trial, when the first was ungraded (the first stays on disk)
<run_dir>/harbor.log           Harbor's own stdout and stderr
<run_dir>/runner.log          the adapter's own stdout and stderr, kept by nanoRSI
```
