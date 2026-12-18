<p align="center">
  <img src="docs/assets/brand/nanorsi-hero.png" alt="nanoRSI：小内核，让改进有据可查" width="100%">
</p>

<p align="center"><strong>递归自改进领域的 minimind。</strong><br>
模型冻结；围绕它的 harness 可编辑；改进器用执行证据改 harness——<br>
而改进器自己的指令，就在同一个 harness 里，过同一道闸门。</p>

<p align="center">
  <a href="https://github.com/xxwtiancai/nanoRSI/actions/workflows/ci.yml"><img src="https://github.com/xxwtiancai/nanoRSI/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&amp;logoColor=white" alt="Python 3.11+"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/runtime_dependencies-0-f4512c" alt="零第三方运行时依赖"></a>
  <a href="CHANGELOG.md"><img src="https://img.shields.io/badge/version-0.6.0-f4512c" alt="版本 0.6.0"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-171717" alt="Apache-2.0 许可"></a>
</p>

<p align="center">
  <a href="README.md">English</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="#循环">循环</a> ·
  <a href="#真实基准terminal-bench-20">真实基准</a> ·
  <a href="#结果">结果</a> ·
  <a href="#怎样读一次运行">怎样读一次运行</a> ·
  <a href="docs/research/notes/">研究笔记</a>
</p>

---

nanoRSI 至于递归自改进，正如 [minimind](https://github.com/jingyaogong/minimind) 至于大模型训练：
完整流程，一个下午能读完，一台笔记本能跑完，没有任何环节是模拟的。模型始终不变；变的是它
周围的 harness——指令、记忆、技能、循环策略——以及改进 harness 的改进器，而改进器本身就是
harness 的一部分。内核 14 个模块、约 1700 行纯标准库 Python；每一次 rollout、评分、改进器调用
与决策都是哈希链账本里的一条事件。

| 可编辑的 | 编辑如何准入 | 诚实性 |
| --- | --- | --- |
| 指令 · guardrails · memory · tool guidance · skills · scripts · 循环策略 · **改进器自己的指令与经验** | 子代由基准自带测试在验证集上打分，父代同场重测；只有严格更好的子代才保留 | 测试集只在 freeze 后打一次分；种子 harness 与数据划分钉在账本里；`verify` 对任何改写报错 |

## 快速开始

几分钟，任意 OpenAI 兼容端点：

```bash
git clone https://github.com/xxwtiancai/nanoRSI.git && cd nanoRSI
python3 -m venv .venv && source .venv/bin/activate && pip install -e .

nanorsi new ./lab --goal "Make the terminal agent finish every task correctly"
nanorsi configure --workspace ./lab --model 你的模型 --base-url https://api.example.com/v1 \
  --api-key-file ~/.nanorsi/keys/provider.key        # 密钥留在工作区之外
nanorsi doctor --workspace ./lab --check-model

nanorsi evolve --workspace ./lab      # 一代代：证据 → 诊断 → 子代 → 验证 → 留下最好的
nanorsi freeze --workspace ./lab      # 把当前 standing 的 harness 钉为 final
nanorsi eval  --workspace ./lab        # 给 seed 与 final 在测试集上各打一次分
nanorsi report --workspace ./lab && nanorsi verify --workspace ./lab
```

模板自带内置终端 agent 的种子 harness、改进器指令，以及一个 8 任务的 smoke 基准（固定的
train / val / test 划分，程序化检查）。它只为离线跑通整个循环，**不构成任何证据**。跑完看
`reports/report.md`：每一代的失败族、每条假设及其验证结果、循环改了 harness 什么、改进器改写
了自己什么，都在里面。

## 循环

```text
第 g 代
  evidence    父代 harness 在训练集上跑；基准自带测试给每次 rollout 打分。
              它此前在验证集上的 rollout 同样算证据（测试集的永远不算）
  diagnose    改进器把失败归类成「失败族」，每族带引用证据
  self-edit   （递归模式）改进器根据历代记录改写自己的指令
  prescribe   每个失败族出一个子代：一两处 harness 编辑，配一条可证伪的假设
  validate    父代与所有子代在同一会话里于验证集上打分
  select      子代只有严格多于父代的验证通过数才被采纳；否则本代 stall
freeze → 当前 harness 成为 final；seed 与 final 在测试集上各打一次分
```

一个 harness 服务整个任务集，所以被采纳的子代是留给下一代的更好的**系统**，而不是逐任务的
微调。`iterative` 模式跑一模一样的循环，但改进器冻结；两种模式之差，就是“递归”值多少。

## 真实基准：Terminal-Bench 2.0

Terminal-Bench 是业界公开衡量 harness 质量的地方：固定同一个模型，仅靠 harness 工程就能从
52.8% 做到 66.5%。每个任务自带测试，奖励是程序化的——正是 v0.5 缺的那个信号。nanoRSI 通过
两条命令协议接入它，内核不含任何基准代码（[适配器](examples/benchmarks/terminal_bench/)）：

```bash
uv tool install harbor && pip install -e .        # Harbor 运行 Terminal-Bench（Apache-2.0）；需要 Docker
python examples/benchmarks/terminal_bench/prepare.py prepare ./tb-nano --model 你的模型 \
  --base-url https://api.example.com/v1 --api-key-file ~/.nanorsi/keys/provider.key
nanorsi evolve --workspace ./tb-nano && nanorsi freeze --workspace ./tb-nano && nanorsi eval --workspace ./tb-nano

# 换一台机器：先查哪些任务在那台机器上能给自己判分，再为那台机器抽划分
python examples/benchmarks/terminal_bench/health.py --out health.json --config examples/benchmarks/terminal_bench/harbor_config.example.yaml
python examples/benchmarks/terminal_bench/prepare.py draw-splits --health health.json
```

只有自身参考解在运行机器上能通过的任务才进入划分：给不了自己的解判分的任务，也给不了 agent
判分。试点机器上抽出的划分已提交（`splits/nano.json`，8 / 6 / 至多 12 个任务，那里是 8 / 6 / 10）；
train / val / test 是健康任务上带种子的、按类别分层的固定抽取，健康任务里剩下的那些是循环从未
碰过的留出集。`nano` 档在一台笔记本上约两小时跑完一轮；实测成本见[设计说明](docs/design/minimal-rsi-v0.6.md)。

## 结果

Terminal-Bench 上尚无结论：对照实验是下一步，结果会连同账本、预算与被排除的任务一起发布在
[examples/results/](examples/results/)。

目前为止实测到的（一台 MacBook Pro M1，GLM-5.3）：

| 测量 | 数值 |
| --- | --- |
| 官方 Terminus-2 + GLM-5.3，六个短 Terminal-Bench 2.0 任务 | 5 / 6 通过；三路并发全程 16 分钟 |
| 这些任务上的单次 rollout | 4–9 步，约 2 万输入 token（约 80% 命中缓存），约 6 千输出，2–4 分钟 |
| nanoRSI v0.6 在 smoke 基准上，两代，递归模式 | 22 次 rollout，5 次改进器调用，14.2 万输入 / 1.06 万输出 token；演化 209 秒，测试 100 秒 |

早期内核上的研究原样保留在 [examples/results/](examples/results/)——包括说明“模型的观点不能
当选择信号”的那三轮 LAB 实验（[v0.5](examples/results/harness2-lab-nanorsi/README.md)）。

## 怎样读一次运行

- `reports/report.md`——代际表、被采纳的编辑、带自助法置信带的测试结果、预算。它是派生视图，随时
  可重新生成。
- `.nanorsi/ledger.jsonl`——唯一真相。`nanorsi verify` 校验哈希链。
- `.nanorsi/archive/<label>/`——每个子代 harness 在接受验证时的原样。
- `harness/` 是种子，运行期间不变；`harness.final/` 在 freeze 时写出。

stall 是一种结果：没有子代赢过同场重测的父代。平局即拒绝。点名了某个任务、破坏校验或什么都没改
的编辑会连同原因退回模型一次，再次失败才被记录，且永远不会被评测。

## 诚实性规则

作者结果 ≠ 本地复现。负结果与零结果保留。不宣称通用递归自改进已解决、增益有保证、或回报会加速。
验证分数驱动选择，也是改进器唯一能看到的分数。预算、失败调用与未知成本始终可见。agent 循环是
固定代码：改进器改的是文本与策略，模型写的任何东西都不会被循环执行。如果固定代码自己被证明是
问题所在，那就当作发现如实报告、公开修掉，而不是留给改进器用几条指令去糊。

## 许可

Apache-2.0。早期版本借鉴了 Harness²（Apache-2.0）的机制形态；Terminal-Bench 与 Harbor
（Apache-2.0）作为已安装依赖使用。未复制任何上游代码。
