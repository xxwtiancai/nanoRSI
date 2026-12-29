# nanoRSI lab · From an empty function to two rounds of self-improvement

[Project home](../../README.md) · [简体中文](README.zh-CN.md) · **[Start Lesson 1](lessons/01.md)** · [Connect a live model](../../README.md#quick-start) · [Study appendix](#appendix)

Start with an agent that writes a file you can grade. Use failures to change how it acts next time. Finally, give it a new task and compare a fixed proposer with one allowed to revise its own rules. You'll finish with your own Python program, a task set, frozen versions and trial records.

## Use one file for all ten lessons

Use Python 3.11+ and Bash. After downloading the repository, follow the lesson links below or open the local `docs/index.html` in your browser and add `#en-course` to the address for the interactive course. If you downloaded just the course bundle, open its `lab` directory and skip the first line. Everything runs offline without an API key.

```bash
cd docs/tutorial/lab
python3 check.py 1 --jump
python3 check.py 1
```

- **Expect the first check to fail.** The `--jump` option creates `my_rsi.py` only when it doesn't exist. If you already have the file, go straight to the check. Walk through two actions in [Lesson 1](lessons/01.md) and implement `run`.
- **Build on your work.** Edit the same file in this directory. For example, `python3 check.py 4` checks the first four lessons. If you get stuck, inspect the failing case before using `python3 check.py 4 --show` to see the reference for that lesson. The `--reference` option checks the reference implementation.
- **Skip ahead without losing work.** In a fresh copy of the lab, `python3 check.py 4 --jump` fills in just the first three lessons. Create any experiment directories separately as described in the lessons.

The [practice environment](lab/environment.py) supplies scripted actions. Your functions determine how to act, grade, propose edits and pick a winner. Lesson 9 also uses separate historical data. The simulation tests program behavior. Claims about live model performance require independent evidence.

| Lesson | What you'll build |
| --- | --- |
| [01 How does a reply turn into an action?](lessons/01.md) | Connect model requests, tools and observations in `run` |
| [02 Who decides whether the file is correct?](lessons/02.md) | Write `grade` and challenge it with wrong files |
| [03 Can a reminder survive the next task?](lessons/03.md) | Use `remind` to separate persistent policy from trial state |
| [04 Which failures warrant a change?](lessons/04.md) | Write `propose`, then remove the evidence and try again |
| [05 Why reject an edit that passes the task?](lessons/05.md) | Use `review` to reject memorized answers and out-of-scope edits |
| [06 Why replace a perfect score?](lessons/06.md) | Weigh scores, costs and structural changes with `admit` |
| [07 Which agent starts the next round?](lessons/07.md) | Build `evolve_step`, keep the parent and resume a run |
| [08 Did a jump from 40% to 60% prove a gain?](lessons/08.md) | Use `compare` to pair tasks graded on both sides |
| [09 Which rewrite led to a new agent?](lessons/09.md) | Replay real decisions with `choose`, then use `revise` and `draft` to change proposal rules |
| [10 Will a retry fix the new guest list?](lessons/10.md) | Write `make_task` and submit your own controlled experiment |

<a id="appendix"></a>

## Appendix · Trace a real failure to a frozen agent

An agent writes a query, the database reports no errors and the agent says it's done. What evidence would you need before giving this agent to the next user?

The appendix requires a full checkout. Open a fresh terminal at the repository root. These exercises use the project's own code and published records, independently of the `my_rsi.py` lab.

[A Read a failure](#trace) · [B Trace the loops](#loop) · [C Change the step limit](#experiment) · [D Pick a winner](#select) · [E Test transfer](#transfer) · [F Design a control](#recursion)

### Setup

Use Bash and Python 3.11 or newer. On Windows, you can use WSL. If you already have the repository, go to its root and run just the last line.

```bash
git clone https://github.com/xxwtiancai/nanoRSI.git
cd nanoRSI
python3 --version
```

Once you've downloaded the repository, you can work through the appendix locally without installing dependencies, setting an API key or starting Docker. If your Python version is too old, activate a Python 3.11+ environment first. Copy each Bash block in full, including any final line containing just `PY`. Each section stands alone. Use the same terminal within each section.

| Materials | What you can learn |
| --- | --- |
| Sections A, D and E use the [public ledger of a real experiment](../../examples/results/terminal-bench-v0.7/ledger.jsonl) | What happened? Which version should the rules have picked? |
| Sections B and C use [scripted replies](../../src/nanorsi/templates/demo.json) and real file checks | What happens when you change one setting and hold everything else constant? |

The real experiment and the practice run each have their own `seed` (starting version) and candidate labels. When you see `r0A`, check which experiment you're in. Round numbers start at zero, so `r0A` means candidate A in the first round.

<a id="trace"></a>

### A · Read a failure · Why did a working query score zero?

The [university knowledge graph task](../../examples/results/terminal-bench-v0.7/README.md#follow-the-decisions) asks for every professor who meets a set of conditions and the countries where each one currently works. Leave out one person and the result is wrong.

Look up events 4, 57 and 59. These numbers come from the ledger's `seq` field. All three events belong to the same training task. One attempt at a task, from receiving the instructions to stopping, is called a **rollout**. You can run several independent rollouts on the same task.

```bash
PYTHONPATH=src python3 - <<'PY'
from pathlib import Path
from nanorsi.ledger import Ledger

book = Ledger(Path("examples/results/terminal-bench-v0.7/ledger.jsonl"))
print("Events", book.verify())
rows = book.events()
print("seq agent steps finished reward")
for i in (4, 57, 59):
    r = rows[i]
    assert r["split"] == "train" and r["task"].endswith("/sparql-university")
    run = r["rollout"]
    print(i, r["harness"], run["steps"], run["finished"], r["reward"])
PY
```

```text
Events 149
seq agent steps finished reward
4 seed 10 True 0.0
57 r0B 12 True 1.0
59 r0B 29 True 1.0
```

**Cover the last column.** Can you spot the wrong answer from the step count and `finished` alone?

- `finished` tells you whether the agent ended the loop with a completion action. All three did.
- `reward` comes from the task's own tests. The answer in event 4 failed.
- The [review of the original run](../../examples/results/terminal-bench-v0.7/README.md#follow-the-decisions) explains that the query missed one professor and offers two clues. The agent saw truncated output and relied on manual checks. The public ledger preserves scores and step counts but omits conversations. The three rows alone can't tell you why the agent missed someone.

**Think like the proposer.** Every task has a different answer. What change could help across tasks? Write down a hypothesis in one sentence before you read on.

<details>
<summary>See what changed and how to test your hypothesis</summary>

The [frozen patch](../../examples/benchmarks/terminal_bench/variants/glm53-r1b.patch) shows several approaches. Flag missing output when a command returns too much text, tell the agent to reread it in chunks, and ask the agent to check its work the first time it says it's done. Some of these edits change what the agent sees. Another gives it a chance to act again.

Let's test the last idea. Our hypothesis is that one reminder can help the agent produce a missing file. If we see the reminder and the file is still missing, we'll have to find out what else the agent needs. Two successful rollouts alone can't tell us which edit helped.

</details>

<a id="loop"></a>

### B · Trace the two loops · Who changed which line?

**The inner loop solves one task.** The model reads the instructions and requests an action. The program carries it out and sends the result back to the model. The model weights stay fixed. The files that govern actions, prompts, tools and stopping conditions make up the **harness**, the program that runs the agent.

**The outer loop changes that program.** It gathers traces from training tasks, looks for patterns, proposes edits, tries them on copies and compares versions on the training tasks. The winner becomes the starting point for the next round. If no candidate qualifies, the current version stays.

![Read traces, edit a copy, review and try it, then choose the starting point for the next round](../assets/brand/search-loop.svg)

Switch from the query to a word count task so you can inspect the output file yourself. The practice run supplies scripted model replies, proposals and reviews. The actual code runs commands, checks files, picks a winner and records the events. You'll use a temporary directory so your existing workspaces stay untouched.

```bash
lab=$(mktemp -d)
echo "$lab"
python3 demo.py "${lab:?}/normal"
round="$lab/normal/.nanorsi/rounds/r0"
cat "$round/traces/wordcount.txt"
```

Find `# TASK`, `# RUN` and `# VERIFIER`. The task asks for the three most frequent words in `out/top3.txt`. The seed says `done` on its first step. It never creates the file, so all four checks fail. Now follow the evidence through four files.

```bash
cat "$round/report.json"
cat "$round/A/diff.patch"
cat "$round/A/gates.json"
cat "$lab/normal/reports/report.md"
```

| File | What to look for | Code behind it |
| --- | --- | --- |
| `report.json` | The analyst calls the symptom `premature_done` | [Analyze training traces](../../src/nanorsi/analyze.py) |
| `A/diff.patch` | `verify_before_done` changes from `false` to `true` | [Propose edits to a copy](../../src/nanorsi/propose.py) |
| `A/gates.json` | Both `critic.ok` and `smoke.ok` are true. The candidate can enter evaluation | [Review](../../src/nanorsi/critic.py) and [try the candidate](../../src/nanorsi/runner.py) |
| `reports/report.md` | The Rounds table names `r0A` as the winner | [Score trials](../../src/nanorsi/evaluate.py) and [select a winner](../../src/nanorsi/select.py) |

**Check that the agent actually used the setting.** This fresh workspace has just one candidate A in the first round. The wildcards match its version digest and the trial directory name.

```bash
cat "$lab/normal"/.nanorsi/evals/r0A-*/wordcount*/trajectory.md
cat "$lab/normal"/.nanorsi/evals/r0A-*/wordcount*/sandbox/out/top3.txt
```

You should be able to trace three steps. The first `done` prompts a reminder starting with `Before you finish`. At step two, a command writes `the`, `and` and `dog` in that order. The next `done` ends the run at step three.

These lines in [`_nudge` in `agent.py`](../../src/nanorsi/templates/default/harness/agent.py#L233-L240) control what happens.

```python
if observation is _DONE:
    if policy["verify_before_done"] and not loop.verified:
        loop.verified = True
        return VERIFY_NUDGE, False
    return "", True
```

The second return value tells the loop whether to stop. Returning `False` the first time gives the model another chance to act. Here `verified` just remembers that the agent has seen the reminder. The program hasn't checked the file yet. You'll use that distinction to build a counterexample in the next section.

<a id="experiment"></a>

### C · Change one number · Give the agent one step, then two

**Predict the outcome.** If the agent has just one step, can the reminder still help? With two steps it can write the file but runs out of time to say it's done again. What score will the tests give it?

Start at the repository root. Copy the practice program and change `max_steps` only in the temporary copy. Each setting gets a fresh workspace. Within each workspace, the seed and the candidate have the same step limit.

```bash
lab=$(mktemp -d)
mkdir "${lab:?}/src"
cp demo.py "$lab/"
cp -R src/nanorsi "$lab/src/"
policy=nanorsi/templates/default/harness/policy.toml
for n in 1 2; do
  sed "s/^max_steps = .*/max_steps = $n/" "src/$policy" > "$lab/src/$policy"
  python3 "$lab/demo.py" "$lab/steps-$n"
done
```

Read how the two candidate runs ended on the word count task, then check the score files. The evidence stays available even when a candidate loses.

```bash
for n in 1 2; do
  root="$lab/steps-$n/.nanorsi"
  head -n 1 "$root"/evals/r0A-*/wordcount*/trajectory.md
  cat "$root"/evals/r0A-*/wordcount*/score.json
  echo
done
```

| Step limit | What the candidate did on the word count task | Checks passed | Winner across both training tasks |
| ---: | --- | ---: | --- |
| 40 (default) | Got the reminder, wrote the file and said it was done again | 4/4 | `r0A` |
| 1 | Ran out of steps after the reminder | 0/4 | `seed` |
| 2 | Ran out of steps after writing the file | 4/4 | `r0A` |

Both traces say `limited`, yet the scores differ. **After the reminder, the agent needs another step to act. The verifier checks what it delivered.** Here 4/4 counts four checks on one task. In the next section 4/4 counts four complete rollouts.

Open `$lab/steps-1/.nanorsi/rounds/r0/A/gates.json`. The candidate passed both the review and the dry run, then lost the selection. The dry run only checks whether the candidate starts. Scripted replies let us reproduce the mechanism. Whether a live model takes the reminder seriously needs a separate test.

<a id="select"></a>

### D · Pick the winner · Which perfect score would you keep?

Return to the GLM-5.3 experiment from section A. Each version ran twice on each of two training tasks. This table uses only the training records available at the time. Compare each candidate with the version that started its round.

| Version | Training trials passed | Mean tokens per trial | First impression |
| --- | ---: | ---: | --- |
| `seed` | 3/4 | 80,068 | Starting point |
| `r0A` | 3/4 | 114,638 | Tied, more expensive |
| `r0B` | 4/4 | 180,874 | One more pass, more expensive |
| `r1A` | 2/4 | 264,557 | Lower score |
| `r1B` | 4/4 | 142,479 | Tied with `r0B`, cheaper |

**Why allow more tokens in round one?** Tokens measure how much text a model reads and writes. We add the input and output tokens for each rollout to measure its cost. The [selector](../../src/nanorsi/select.py) sets a score floor by subtracting a tolerance from the best score so far. The tolerance here was 0.017. When the score gain exceeds it, the rule allows a cost increase that depends on the gain.

With `r0B`, the score rose from 0.75 to 1, a gain of 0.25. The [rule for this run](../specification.md#a-round) allowed a relative cost increase of `0.1 + 44.5 × 0.25 = 11.225`. The actual increase was `(180874 − 80068) / 80068 ≈ 1.26`, so `r0B` qualified for round two. This generous limit can let a much more expensive version win.

**Why switch again in round two?** At 0.5, `r1A` fell below the floor of 1 − 0.017 = 0.983. Candidate `r1B` tied the current version and earned zero bonus for structural novelty. That leaves just the cost term in the selection formula. It has to be strictly positive for this candidate to win.

```text
Relative cost change = (142479 − 180874) / 180874 ≈ −0.2123
Cost term            = −15 × (−0.2123) ≈ +3.18
```

Change the cost weight `w_c` from 15 to 0 and keep all other inputs fixed. Use the project's own `cost_rule` to reconsider candidate B at event 113. The weight changes only in memory, so the ledger stays intact.

```bash
PYTHONPATH=src python3 - <<'PY'
from dataclasses import replace
from pathlib import Path
from nanorsi.config import EvolveConfig
from nanorsi.ledger import Ledger
from nanorsi.select import cost_rule

book = Ledger(Path("examples/results/terminal-bench-v0.7/ledger.jsonl"))
book.verify()
rows = book.events()
settings = EvolveConfig(**rows[0]["evolve"])
step = rows[113]
b = next(c["decision"] for c in step["candidates"] if c["label"] == "r1B")
for weight in (settings.w_c, 0):
    rule = replace(settings, w_c=weight)
    ok, reason = cost_rule(b["delta_S"], b["delta_C"], b["novelty"], step["delta"], rule)
    print(weight, ok, reason)
PY
```

<details>
<summary>Check your choice</summary>

Weight 15 returns `True` with a selection score of about +3.1841. Weight 0 returns `False` because a score of zero fails the strict threshold. Candidate A already fell below the score floor, so the second setting would keep `r0B`.

You've shown that **this decision depended on rewarding savings**. We held the starting agent, drafts and measurements for round two fixed. Changing the rule for the whole search could produce different drafts. We also have no results for `r0B` on this set of held-out tasks.

</details>

<a id="transfer"></a>

### E · Test transfer · How does the winner handle different work?

The search has already seen training failures and used training results to choose a winner. Reusing those results to judge performance on new tasks would make us overconfident. First lock in a version with `freeze`, then give the seed and frozen agent the same held-out tasks. Keep those results away from the proposer.

Run the [public replay script](../../examples/results/terminal-bench-v0.7/collect.py). It reconstructs both choices using the training records available at each decision, checks which agent was frozen and then verifies results for four held-out tasks. It makes no model calls.

```bash
PYTHONPATH=src python3 examples/results/terminal-bench-v0.7/collect.py
```

Find these three lines. Which two tasks gained a pass each?

```text
Selected: seed -> r0B -> r1B
seed: 5/8 (62.5%), 184,650.4 tokens per trial
r1B: 7/8 (87.5%), 160,147.6 tokens per trial
```

The agent gained one pass each on financial document processing and large-scale text editing. The other two tasks were ties. Look closer at the financial documents. In event 128, the seed finished normally at step 47 and scored zero because it got an amount wrong. In event 145, the frozen agent used all 60 steps and its output passed every check. You saw this pattern in section C.

**Have we established a repeatable gain?** There were four distinct tasks with two attempts each. Counting by task gives 2 wins, 2 ties and 0 losses. Set the ties aside and just two tasks remain. If those two outcomes were independent and a win and a loss were equally likely on each, the chance of two wins or two losses would be 2/4. Random variation could still explain the result. The 25 percentage point gain in this run is worth testing again.

**One more question.** Both tasks with more passes used more tokens. How did average token use across the test trials fall by 13.3%? Look at the two totals in parentheses for `code-from-image`, then check the [original analysis and what the costs cover](../../examples/results/terminal-bench-v0.7/README.md#follow-the-decisions).

<a id="recursion"></a>

### F · Can the improver improve itself?

Recursive self-improvement (RSI) raises a question that's easy to miss. In v0.7 the search can change the task agent's `agent.py`, prompts and settings. Each winner becomes the starting agent for the next round. The roles and instructions for analysis, proposals and review stay fixed. Two rounds tell us how many times the search ran.

To test **what the improver gains by rewriting itself**, start with the [v0.6 comparison](../../examples/results/terminal-bench-v0.6/). Design two experiments with equal budgets. Keep the improver fixed in one and let it edit its own instructions in the other. Check whether it actually rewrote anything, examine how later proposals changed, then compare the frozen agents on fresh tasks.

#### Try this with your own model

Choose either the [practice tasks](../../README.md#run-the-practice-tasks) or a [live Terminal-Bench search](../../README.md#quick-start). Both make model calls. Configure your key, isolate the environment and set a budget first. The four published tasks are useful for learning. For an independent check, choose fresh tasks that played no part in development.

After your first run, try filling in these four lines using only your own evidence. Even if the seed stays, you'll have an experiment worth sharing.

```text
In training trace ______ I saw ______. I think it happened because ______.
The candidate changed ______ in file ______. At runtime I saw ______.
The candidate and its parent scored ______ on training tasks and cost ______, so ______.
After freezing, both agents received grades on ______ tasks. Wins / ties / losses were ______. I'm still unsure about ______.
```

[Back to the project](../../README.md) · [Follow a round in the source](../../src/nanorsi/evolve.py#L74-L104) · [Read the selection formula and evaluation protocol](../specification.md#scores-and-honesty)
