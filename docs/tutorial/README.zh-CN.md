# nanoRSI 实验课 · 从空函数到两轮自我改进

[返回首页](../../README.zh-CN.md) · [English](README.md) · **[开始第 1 课](lessons/01.zh-CN.md)** · [接入真实模型](../../README.zh-CN.md#快速开始) · [实验复盘附录](#appendix)

先让智能体写出一份能判分的文件，再让它利用失败记录改变下一次行动。最后给它一份新任务，比较「只改执行器」和「也允许改进器改变提案规则」的两组结果。你会交出一个自己的 Python 程序、任务包、冻结版本和逐题记录。

## 在同一个文件里完成十课

准备 Python 3.11+ 和 Bash。下载仓库后，可以直接点下表中的课名，也可以用浏览器打开本地 `docs/index.html`，点击「教程」做交互练习。若只下载了课程包，进入其中的 `lab` 目录并跳过第一行。全程离线，无需密钥。

```bash
cd docs/tutorial/lab
python3 check.py 1 --jump
python3 check.py 1
```

- **第一次看到失败是正常的。** `--jump` 只在练习文件不存在时新建 `my_rsi.py`。已有文件就直接运行检查。先在[第 1 课](lessons/01.zh-CN.md)手动走两步，再补完 `run`。
- **逐课累积。** 在同一个目录里改同一份文件。`python3 check.py 4` 检查前四课。遇到困难时，先读失败反例，再用 `python3 check.py 4 --show` 看这一课的参考解。`--reference` 检查的是参考实现。
- **跳读时保留原作业。** 在一份新的练习目录执行 `python3 check.py 4 --jump`，只有前三课会填入参考实现。实验目录也要按课程说明另行创建。

[练习环境](lab/environment.py)提供预设动作。你的函数决定如何执行、判分、提案和选择。第 9 课会用到单独的历史记录。模拟成绩只说明程序行为，不能证明真实模型能力提升。

| 跟着做 | 每课留下的实现 |
| --- | --- |
| [01 一句回答怎样变成行动？](lessons/01.zh-CN.md) | 在 `run` 里连接模型请求、工具和观察 |
| [02 谁来判断文件做对了？](lessons/02.zh-CN.md) | 写 `grade`，用错误的文件挑战判分器 |
| [03 一次提醒能留到下一题吗？](lessons/03.zh-CN.md) | 写 `remind`，区分跨题策略和本题状态 |
| [04 哪些失败值得改程序？](lessons/04.zh-CN.md) | 写 `propose`，移走失败证据再看提案 |
| [05 过了原题，为什么还要拒绝？](lessons/05.zh-CN.md) | 用 `review` 拒绝背答案和越界的修改 |
| [06 同样满分，为什么还要换版本？](lessons/06.zh-CN.md) | 用 `admit` 衡量得分、成本和结构变化 |
| [07 第二轮从哪个版本开始？](lessons/07.zh-CN.md) | 写 `evolve_step`，保存父版并中断续跑 |
| [08 从 40% 到 60%，真的变强了吗？](lessons/08.zh-CN.md) | 写 `compare`，按双方都能判分的题配对 |
| [09 两次自改写，哪一次促成了换代？](lessons/09.zh-CN.md) | 用 `choose` 复盘真实选择，用 `revise` 与 `draft` 修改并使用新规则 |
| [10 换一份名单，重试还管用吗？](lessons/10.zh-CN.md) | 写 `make_task`，换任务，提交自己的对照实验 |

<a id="appendix"></a>

## 附录 · 从真实失败追到冻结版本

智能体写了一条查询，数据库没报错，它说「完成」。你还需要什么证据，才愿意把这个版本交给下一个用户？

以下复盘需要完整仓库。请另开终端，回到仓库根目录。附录使用项目内核与公开记录，和十课里的 `my_rsi.py` 练习分开运行。

[A 读失败](#trace) · [B 拆循环](#loop) · [C 改步数](#experiment) · [D 选版本](#select) · [E 测迁移](#transfer) · [F 设计对照](#recursion)

### 准备环境

用 Bash 和 Python 3.11+，Windows 可用 WSL。如果已经有仓库，进入根目录后只执行最后一行。

```bash
git clone https://github.com/xxwtiancai/nanoRSI.git
cd nanoRSI
python3 --version
```

下载后，附录练习在本机运行，无需安装依赖、配置 API Key 或启动 Docker。若版本太旧，先激活 Python 3.11+ 环境。每个 Bash 代码块整段复制，包括末尾单独一行的 `PY`。各节可以单独开始。同一节的命令请在同一个终端里执行。

| 材料 | 可以回答的问题 |
| --- | --- |
| A、D、E 节用[真实实验的公开账本](../../examples/results/terminal-bench-v0.7/ledger.jsonl) | 当时发生了什么，按规则应选谁？ |
| B、C 节用[预设回复](../../src/nanorsi/templates/demo.json)和实际的文件检查 | 让其他条件固定，改一项设置会怎样？ |

真实实验和练习各有自己的 `seed`（初始版）和候选编号。读到 `r0A` 时，先看自己在哪个实验里。轮次从 0 编号，`r0A` 就是第一轮的 A 方案。

<a id="trace"></a>

### A · 读一次失败 · 查询能运行，为什么还是零分？

[大学知识图谱任务](../../examples/results/terminal-bench-v0.7/README.md#follow-the-decisions)要求找出所有满足条件的教授，还要列出每个人目前任职的国家。少一个人，结果集就错了。

先核对第 4、57、59 号事件。这三个编号来自账本的 `seq`，都属于同一道训练题。一次从接到任务到结束的执行叫一次 **rollout**。同一道题可以独立执行多次。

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

**先遮住最后一列。** 只看步数和 `finished`，能挑出错误的答案吗？

- `finished` 记录执行循环是否按完成动作结束。三次都正常结束。
- `reward` 来自任务自带的测试。第 4 号事件的结果没有通过。
- [原运行复盘](../../examples/results/terminal-bench-v0.7/README.md#follow-the-decisions)说明查询漏了一名教授，还记录了两条线索。长输出被截断，智能体依赖了手工核对。公开账本保留分数和步数，省略了对话。单看这三行无法确定漏人的原因。

**像提案器一样想一次。** 如果每道题的答案都不同，有什么办法可以复用？先写一句猜想，再读下面的改动。

<details>
<summary>展开看实际改动，以及怎样推翻这个猜想</summary>

[冻结版补丁](../../examples/benchmarks/terminal_bench/variants/glm53-r1b.patch)里有几种做法。输出太长就明确提示遗漏部分，指导智能体分段重读，并在第一次声明完成时提醒核查。它们分别改变了智能体看到的信息和下一次行动的机会。

选择最后一条来实验。假设是「多一次提醒可以让智能体补交遗漏的文件」。如果提醒确实出现，文件却仍然不存在，我们就需要找出它还缺了什么条件。两个成功样本不能单独说明哪项改动有效。

</details>

<a id="loop"></a>

### B · 拆开两个循环 · 谁改了哪一行？

**内层循环做一道题。** 模型读题，发出一个动作，程序执行动作，再把观察结果发给模型。模型权重不变。控制动作、提示词、工具和停止条件的这组文件叫 **harness**，可以把它理解成智能体的执行程序。

**外层循环改这个程序。** 收集多道训练题的记录，找出共性，提出修改，在副本上试跑，再用训练题比较版本。胜出的程序进入下一轮。没有合适的候选，原版继续工作。

![读记录、改副本、审查与试跑、选择下一轮起点](../assets/brand/search-loop.svg)

现在把复杂的查询换成一道看得见交付物的词频题。练习中的模型回复、提案和审查意见都已写好，执行、文件检查、选择和记账走真实代码。实验写到临时目录，保留你已有的工作区。

```bash
lab=$(mktemp -d)
echo "$lab"
python3 demo.py "${lab:?}/normal"
round="$lab/normal/.nanorsi/rounds/r0"
cat "$round/traces/wordcount.txt"
```

找到 `# TASK`、`# RUN` 和 `# VERIFIER`。任务要求把出现次数最多的三个词写到 `out/top3.txt`。初始版第一步就说 `done`，连文件都没有生成，四项检查全部失败。接下来按顺序找四份证据。

```bash
cat "$round/report.json"
cat "$round/A/diff.patch"
cat "$round/A/gates.json"
cat "$lab/normal/reports/report.md"
```

| 打开哪份文件 | 找到什么 | 负责的源码 |
| --- | --- | --- |
| `report.json` | `premature_done` 把症状归纳为过早结束 | [分析训练轨迹](../../src/nanorsi/analyze.py) |
| `A/diff.patch` | `verify_before_done` 从 `false` 变成 `true` | [提案器编辑副本](../../src/nanorsi/propose.py) |
| `A/gates.json` | `critic.ok` 和 `smoke.ok` 都为真，候选可参加评测 | [审查](../../src/nanorsi/critic.py)与[试跑](../../src/nanorsi/runner.py) |
| `reports/report.md` | 在 Rounds 中看到 `r0A` 获选 | [计分](../../src/nanorsi/evaluate.py)与[选优](../../src/nanorsi/select.py) |

**再查一次，确认配置真的被用上了。** 这个全新工作区只有一份第一轮 A 方案，星号匹配它的版本摘要和试验目录名。

```bash
cat "$lab/normal"/.nanorsi/evals/r0A-*/wordcount*/trajectory.md
cat "$lab/normal"/.nanorsi/evals/r0A-*/wordcount*/sandbox/out/top3.txt
```

你应该能跟着三步走一遍。第一步 `done` 后收到 `Before you finish`，第二步执行命令，文件依次写入 `the`、`and`、`dog`，第三步再次 `done` 才结束。

在 [`agent.py` 的 `_nudge`](../../src/nanorsi/templates/default/harness/agent.py#L233-L240) 里，真正控制流程的是这几行。

```python
if observation is _DONE:
    if policy["verify_before_done"] and not loop.verified:
        loop.verified = True
        return VERIFY_NUDGE, False
    return "", True
```

返回值的第二项表示是否停止。第一次返回 `False` 给了模型继续行动的机会。这里的 `verified` 只记住「已经提醒过」，程序还没有检查过文件。下一节利用这个区别做一个反例。

<a id="experiment"></a>

### C · 只改一个数字 · 给它一步，再给它两步

**先预测。** 如果最多只能走一步，检查提醒还来得及改变结果吗？给两步时，模型能写文件，却来不及再次声明完成。测试会给它几分？

从仓库根目录开始。下面复制一份练习程序，只在临时副本里改 `max_steps`，每个条件使用新工作区。原版与候选始终共享同一个步数上限。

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

直接查看两个候选在词频题上的轨迹结尾和判分文件。即使一个候选落选，它的证据也会留下。

```bash
for n in 1 2; do
  root="$lab/steps-$n/.nanorsi"
  head -n 1 "$root"/evals/r0A-*/wordcount*/trajectory.md
  cat "$root"/evals/r0A-*/wordcount*/score.json
  echo
done
```

| 上限 | 候选在词频题上做到了哪一步 | 通过的检查 | 两道训练题选出的版本 |
| ---: | --- | ---: | --- |
| 40（原设定） | 提醒、写文件、再次结束 | 4/4 | `r0A` |
| 1 | 收到提醒后耗尽步数 | 0/4 | `seed` |
| 2 | 写完文件后耗尽步数 | 4/4 | `r0A` |

两条轨迹都显示 `limited`，任务结果却不同。**收到提醒之后，还得有机会执行下一步。判分器只看交付物。** 这里的 4/4 是一道题里的四项检查。下一节的 4/4 是四次完整执行，分母不同。

再打开 `$lab/steps-1/.nanorsi/rounds/r0/A/gates.json`。审查和试跑都通过了，候选仍然没被采纳。试跑只回答能否启动。预设回复让我们能复现这个机制，真实模型收到提醒后是否会认真检查，仍要另测。

<a id="select"></a>

### D · 换你做选择 · 两个满分版本该留谁？

回到 A 节的 GLM-5.3 实验。两个训练任务各跑两次，表里只用当时的训练记录。每个候选都与本轮开始时的版本比较。

| 版本 | 训练通过次数 | 每次平均 token | 先做判断 |
| --- | ---: | ---: | --- |
| `seed` | 3/4 | 80,068 | 起点 |
| `r0A` | 3/4 | 114,638 | 同分，更贵 |
| `r0B` | 4/4 | 180,874 | 多过一次，更贵 |
| `r1A` | 2/4 | 264,557 | 退步 |
| `r1B` | 4/4 | 142,479 | 与 `r0B` 同分，更省 |

**第一轮为什么允许多花 token？** token 是模型读写文本的计量单位。这里把一次执行的输入和输出 token 相加，用它衡量成本。[选择器](../../src/nanorsi/select.py)先用历史最佳分减去容差，得到最低门槛。本次容差是 0.017。若提分超过容差，规则允许为提分增加一定成本。

`r0B` 的分数从 0.75 升至 1，提升了 0.25。[本次规则](../specification.md#a-round)允许的相对成本增幅是 `0.1 + 44.5 × 0.25 = 11.225`。实际增幅约为 `(180874 − 80068) / 80068 ≈ 1.26`，所以它能进入第二轮。这个上限很宽，选出来的版本完全可能更贵。

**第二轮为什么还要换？** `r1A` 的 0.5 低于门槛 1 − 0.017 = 0.983。`r1B` 与当前版本同分，新增结构奖励也为零。此时选择公式只剩下成本项，必须严格大于零才能获选。

```text
相对成本变化 = (142479 − 180874) / 180874 ≈ −0.2123
成本项       = −15 × (−0.2123) ≈ +3.18
```

把成本权重 `w_c` 从 15 改成 0，其他输入保持原样。用仓库里真实的 `cost_rule` 重算第 113 号事件的 B 方案。权重只在内存里改，原始账本保持不变。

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
<summary>核对你的选择</summary>

权重 15 输出 `True`，选择分约为 +3.1841。权重 0 输出 `False`，因为 0 没有严格超过 0。A 已低于分数门槛，因此第二种情况下会保留 `r0B`。

你刚刚证明了**这一次选择依赖成本奖励**。我们固定了第二轮的起点、草稿和测量结果。改变整场搜索可能产生不同的草稿，现有记录也没有 `r0B` 的这组测试成绩。

</details>

<a id="transfer"></a>

### E · 检验迁移 · 过了训练题，换一种工作呢？

搜索已经看过训练失败，用训练题挑出胜者后再拿训练成绩验证它，会高估我们对新任务的把握。先用 `freeze` 固定版本，再让初始版和冻结版做同一批保留题。评测结果不能再送回提案器。

运行[公开复算脚本](../../examples/results/terminal-bench-v0.7/collect.py)。它先用每轮决策时已有的训练记录重建两次选择，确认冻结版本，再核对四道保留题。这里没有重新请求模型。

```bash
PYTHONPATH=src python3 examples/results/terminal-bench-v0.7/collect.py
```

找到这三行，再看哪两道题多通过了一次。

```text
Selected: seed -> r0B -> r1B
seed: 5/8 (62.5%), 184,650.4 tokens per trial
r1B: 7/8 (87.5%), 160,147.6 tokens per trial
```

票据处理和大规模文本编辑各多通过一次，另两题打平。票据题还有一个细节。第 128 号事件的初始版在第 47 步正常结束，金额错误，得零分。第 145 号事件的冻结版用完 60 步，交付物却通过全部检查。你在 C 节里已经见过这种现象。

**能说稳定提升了吗？** 四道不同的题，各做两次。按题是 2 胜、2 平、0 负。去掉平局，只剩两道有方向的题。假设两题独立、每题胜负等可能，那么两胜或两负的概率合计是 2/4。这样的结果还可能来自波动。一次实验里的 +25 个百分点值得继续验证。

**留一道读数题。** 两道提分的题都用了更多 token，为什么整体测试平均用量反而下降了 13.3%？查 `code-from-image` 括号里的两组总数，再核对[原始解释与成本边界](../../examples/results/terminal-bench-v0.7/README.md#follow-the-decisions)。

<a id="recursion"></a>

### F · 改进器也能改进自己吗？

递归自我改进（RSI）里有一个很容易混淆的问题。v0.7 能改执行任务的 `agent.py`、提示词和配置。下一轮以获选的执行程序为起点，但分析、提案和审查的角色与指令仍然固定。跑了两轮，只能说明有两轮搜索。

若要检验**改进器自改写的额外价值**，可以先读 [v0.6 的对照记录](../../examples/results/terminal-bench-v0.6/)。设计两组等预算实验，一组固定改进器，另一组允许它修改自己的指令。需要检查改写是否真的发生、之后的提案有什么变化，最后再比较冻结版在新任务上的表现。

#### 把这套方法用到自己的模型上

先选一条路线：[用内置任务练习](../../README.zh-CN.md#用内置任务做第一次实验) 或 [用 Terminal-Bench 跑真实搜索](../../README.zh-CN.md#快速开始)。两条路线都会请求模型，请先配置密钥、隔离环境并设定预算。使用已公布的四道题适合学习，独立复验要另选未参与开发的新任务。

第一次跑完，试着只用自己的证据填完这四行。即使最终仍是初始版，也能交出一份有价值的实验记录。

```text
我在训练轨迹 ______ 看见 ______，猜想原因是 ______。
候选在文件 ______ 改了 ______，实际执行时我看到了 ______。
它和上一版的训练成绩为 ______，成本为 ______，所以 ______。
冻结后，共同可判分的任务有 ______ 道，胜 / 平 / 负为 ______，还不能确定 ______。
```

[回到首页](../../README.zh-CN.md) · [按源码读一轮搜索](../../src/nanorsi/evolve.py#L74-L104) · [查选择公式和评测协议](../specification.md#scores-and-honesty)
