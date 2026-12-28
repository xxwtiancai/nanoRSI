<p align="center">
  <img src="docs/assets/brand/nanorsi-hero.png" alt="nanoRSI" width="480">
</p>

<p align="center">
  <a href="README.md">English</a> ·
  <a href="#快速开始">重放实验</a> ·
  <a href="#接入模型">配置模型</a> ·
  <a href="#运行-terminal-bench">跑基准</a> ·
  <a href="#terminal-bench-20-小规模实测">实验结果</a>
</p>

**一条能执行的查询，为什么会漏掉符合条件的教授？** 在这次 Terminal-Bench 2.0 实验中，nanoRSI 让 GLM-5.3 从知识图谱查询和日志匹配中找出问题，修改自己的执行代码、提示词和工具。模型权重始终固定。两轮搜索结束后，再用混合票据和百万行 CSV 等未见任务检验改动。

## 快速开始

**先在本机重放这次真实实验。** 只需 Git、Python 3.11+ 和 Bash。命令会用项目的[选择器](src/nanorsi/select.py)重新计算哪一版应该获选，无需安装项目、密钥或 Docker。Windows 用户可用 WSL。

```bash
git clone https://github.com/xxwtiancai/nanoRSI.git
cd nanoRSI
python3 --version
PYTHONPATH=src python3 examples/results/terminal-bench-v0.7/collect.py
```

已有代码就从仓库根目录运行最后两行。若版本过低，把 `python3` 换成 `python3.11` 或更新版本。

先看训练结果。`seed` 是初始版，`r0A` 和 `r0B` 是第一轮的两个候选。两个分数分别对应知识图谱查询和日志匹配，每题各跑两次。最后两列是平均每次消耗的 token 和选择结果。

```text
Agent  Passes   Tokens/run  Decision
seed  1/2 + 2/2     80,068  start
r0A   1/2 + 2/2    114,638  rejected
r0B   2/2 + 2/2    180,874  selected
r1A   0/2 + 2/2    264,557  rejected
r1B   2/2 + 2/2    142,479  selected
Selected: seed -> r0B -> r1B
```

这里重放的是[公开账本](examples/results/terminal-bench-v0.7/ledger.jsonl)里的选择过程。要让自己的模型重新解题、提出改动，跳到[配置模型](#接入模型)和[运行基准](#运行-terminal-bench)。

## 智能体如何改进

### 第一轮 · 大学知识图谱查询

[大学知识图谱任务](https://github.com/harbor-framework/terminal-bench-2/blob/2fd12b88aafdd04a52c298e3940bcb189f9766d6/sparql-university/instruction.md)要求用 SPARQL 找出满足职称、院系、在读人数和地区限制的教授，还要汇总每个人目前任职的所有国家。查询能运行，结果集仍可能出错。

初始版的一次运行读到了被截断的数据，手工核对后就结束了。文件存在，查询也能执行，结果集却漏了一名符合条件的教授。两个候选都增强了截断提示，要求智能体分段重读缺失的数据，并在第一次说 `done` 后再检查一次。

**为什么选 B？** `r0A` 仍然只过 3/4，平均 token 却多了 43%。`r0B` 把查询题从 1/2 提到 2/2，训练合计 4/4，额外开销在本次规则允许的范围内。

### 第二轮 · 日志中最后一个有效日期

[日志匹配题](https://github.com/harbor-framework/terminal-bench-2/blob/2fd12b88aafdd04a52c298e3940bcb189f9766d6/regex-log/instruction.md)要求一行中有合法 IPv4 地址才提取日期，多个日期只取最后一个，还要排除嵌在其他字符串里的伪匹配。两次都答对了，为什么还要改？

`r0B` 有一次在第 19 步单独写了 `done`，解析器把它当成无效回复。`r1B` 增加了末行完成信号的兼容处理，并在压缩历史时保留输出截断提醒。两版训练都过 4/4，`r1B` 平均每次少用 **21.2%** 的 token，因此获选。多项修改同时发生，无法把节省归给某一行代码。

[查看智能体实际改动](examples/benchmarks/terminal_bench/variants/glm53-r1b.patch) · [逐条核对事件与判据](examples/results/terminal-bench-v0.7/#follow-the-decisions)

![读取轨迹、修改候选、审查和试跑、选择下一轮起点](docs/assets/brand/search-loop.svg)

nanoRSI 用不超过 2,500 行标准库 Python 实现 [RRSI](https://github.com/google-research/rrsi) 的核心搜索流程。执行代码、提示词和配置合称 **harness**。从 [evolve.py](src/nanorsi/evolve.py) 的 `round_` 读到 [select.py](src/nanorsi/select.py) 的 `judge`，可以追踪每次选择。

## Terminal-Bench 2.0 小规模实测

### 冻结后 · 换一类工作，还能做得更好吗？

读命令输出的 `Held-out trials` 部分。以下四道题都没有参与搜索，初始版和冻结版各跑两次。

| 任务 | 初始版 | 冻结版 r1B |
| --- | ---: | ---: |
| [识别混合票据并汇总金额](https://github.com/harbor-framework/terminal-bench-2/blob/2fd12b88aafdd04a52c298e3940bcb189f9766d6/financial-document-processor/instruction.md) | 1/2 | **2/2** |
| [用 Vim 宏改写百万行 CSV](https://github.com/harbor-framework/terminal-bench-2/blob/2fd12b88aafdd04a52c298e3940bcb189f9766d6/large-scale-text-editing/instruction.md) | 0/2 | **1/2** |
| 从图片还原代码 | 2/2 | 2/2 |
| 多约束排程 | 2/2 | 2/2 |
| **总计** | **5/8** | **7/8** |

- **票据处理**　要区分 JPG、PDF 中的发票与其他文件，提取金额和增值税并生成汇总表。初始版有一次说任务已完成，却因金额错误只过了 6/7 项检查。冻结版有一次到达 60 步上限，交付物却通过了全部 7 项检查。最终得分看交付物。
- **百万行编辑**　脚本必须遵守 Vim 宏的命令限制，输出还得逐字节一致。冻结版两次都收到了完成前核查提醒，其中一次仍因命令不合规而失败。提醒生效了，正确性仍要靠测试确认。

这次通过率 **62.5% → 87.5%**，提高 **25 个百分点**。每次测试平均消耗 **184,650 → 160,148 token**，下降 **13.3%**，不含搜索开销。只有 4 道不同的测试任务，尚不能证明稳定增益。

**动手核对**　看每题后面括号里的 token 总量。两道提分的任务都用了更多 token。整体用量为何还能下降？对比从图片还原代码那一行。

[完整记录与证据边界](examples/results/terminal-bench-v0.7/) · [试用冻结版](examples/benchmarks/terminal_bench/#try-a-frozen-harness) · [v0.6 递归改进对照](examples/results/terminal-bench-v0.6/)

<details>
<summary>可选练习 · 在本机执行一次不需要密钥的脚本演示</summary>

```bash
python3 demo.py
cat nano-demo/.nanorsi/rounds/r0/A/diff.patch
cat nano-demo/reports/report.md
```

这条命令用[预设回复](src/nanorsi/templates/demo.json)驱动练习任务，实际执行本地命令、判分和筛选。输出目录为 `nano-demo/`。再次运行请换新目录，例如 `python3 demo.py another-demo`。演示与上面的真实基准记录相互独立。

</details>

## 接入模型

想让模型自己提出改动，先完成下面两步，再选[真实基准](#运行-terminal-bench)或[内置练习](#用内置任务做第一次实验)。

> [!WARNING]
> 使用一次性隔离环境和有限额度的密钥。生成的 Python 和 Bash 能以当前用户权限运行。即使任务用 Docker，候选 Python 仍可能在宿主机执行。模型调用可能产生费用。请先读[安全说明](SECURITY.md)。

### 1. 安装命令行工具

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
nanorsi --version
```

最后一行应显示 `nanoRSI 0.7.0`。重新打开终端后，回到仓库根目录，重新激活虚拟环境并设置下面的变量。

### 2. 设置模型、接口和密钥文件

以下以 [Z.ai 通用 API](https://docs.z.ai/api-reference/introduction) 为例。请使用你账号可用的模型和兼容 Chat Completions 的基础地址。程序会自动追加 `/chat/completions`。

将密钥单独存成一行文本，文件放在仓库和实验目录之外。将第三行换成自己的**文件路径**，不要把密钥本身粘进命令。后续命令在同一个 Bash 终端执行。

```bash
MODEL_ID="glm-5.3"
MODEL_BASE_URL="https://api.z.ai/api/paas/v4"
MODEL_KEY_FILE="$HOME/.nanorsi/keys/provider.key"
test -r "$MODEL_KEY_FILE" && test -s "$MODEL_KEY_FILE" && echo "Key file ready"
```

没看到 `Key file ready` 时，请检查路径和权限。这一步只确认文件可读且非空。

## 运行 Terminal-Bench

先完成[模型配置](#接入模型)，再按目标选一条路线。

- **第一次跑基准**　按下方步骤运行默认的 `mini` 任务。
- **复现 GLM-5.3 实测流程**　改用[实测复现命令](examples/results/terminal-bench-v0.7/#repeat-the-protocol)。该实验的测试题与默认 `mini` 不同。
- **从冻结版继续搜索**　在新工作区首次运行前[应用 r1B 补丁](examples/benchmarks/terminal_bench/#try-a-frozen-harness)。

### 1. 检查运行环境

启动 Docker。已安装 `uv` 的用户可用 `uv tool install harbor==0.28.0` 安装本项目实测的 [Harbor](https://github.com/laude-institute/harbor) 版本。

```bash
docker info
harbor --version
```

### 2. 准备默认任务

`mini` 用 2 道训练题、2 道验证题、4 道测试题，搜索 2 轮，每题 2 次。首次准备会下载任务并缓存验证工具。`prepare` 会创建并配置新目录 `tb/`，不用再执行 `new` 或 `configure`。

```bash
python examples/benchmarks/terminal_bench/prepare.py prepare ./tb \
  --model "$MODEL_ID" \
  --base-url "$MODEL_BASE_URL" \
  --api-key-file "$MODEL_KEY_FILE"
nanorsi doctor --workspace ./tb
```

### 3. 运行并对比

确认 `doctor` 显示 `train 2, val 2, test 4`。若所有候选都能评测、最终版本有变化且无需重试，预计执行 36 次任务。启动前请确认费用上限。

```bash
nanorsi run --workspace ./tb
cat tb/reports/report.md
```

在 **Test results** 里先看有效试验数，再比较初始版和冻结版在同一批题上的分数。[基准指南](examples/benchmarks/terminal_bench/)还介绍了预算、参考解检查和网络排障。

## 用内置任务做第一次实验

**先用这条路线检查模型能否完成整个流程。** 内置 8 道练习题，不需要 Docker。若已选择基准路线，可跳过本节。

### 1. 创建并检查工作区

在仓库根目录运行，让 `new` 创建 `lab/`，不用提前建目录。

```bash
nanorsi new ./lab
nanorsi configure --workspace ./lab \
  --model "$MODEL_ID" \
  --base-url "$MODEL_BASE_URL" \
  --api-key-file "$MODEL_KEY_FILE"
nanorsi doctor --workspace ./lab
```

看到 `dry run ok` 和 `train 4, val 2, test 2` 说明本地检查通过。可选的 `nanorsi doctor --workspace ./lab --check-model` 会向接口发送一次连通性检查请求。

### 2. 决定实验规模

首次运行前打开 `lab/nanorsi.toml`。先试一轮时，只把已有的 `rounds = 2` 改成 `rounds = 1`，其余保持默认。

| 设置 | 默认值 | 控制什么 |
| --- | ---: | --- |
| `[evolve] rounds` | 2 | 连续搜索几轮 |
| `[evolve] candidates` | 2 | 每轮提出几个候选 |
| `[evolve] trials` | 1 | 每个版本在每题上运行几次 |
| `[runner] workers` | 2 | 同时执行多少次试验 |
| `[budget] max_rollouts` | 60 | 最多启动多少次任务执行 |
| `[budget] max_calls` | 60 | 最多调用多少次搜索角色，每次可含多次模型请求 |

### 3. 启动搜索，查看结果

**从这里开始会调用模型。**

```bash
nanorsi run --workspace ./lab
cat lab/reports/report.md
```

搜索只用 `train`。选定并冻结版本后，`run` 自动评测 `test`、生成报告和校验账本。`val` 留作可选评测。中断后重复上面的 `run` 命令即可续跑。

- 在 **Selected agent** 看冻结版本。仍为 `seed` 表示没有候选获选。
- 在 **Test results** 比较初始版和冻结版的得分与有效试验数。没有判分的试验不会算成零分。
- 对照 `lab/harness/` 和 `lab/harness.final/` 看最终改动。在 `lab/.nanorsi/rounds/r0/` 查看第一轮的诊断和审查记录。

<details>
<summary>想在冻结前停下来读提案？用这些分步命令替代上面的 run</summary>

在已配置但尚未运行的工作区执行。

```bash
nanorsi evolve --workspace ./lab
```

若返回 `stopped`，先检查预算并续跑 `evolve`。确认搜索完成、读完提案后再冻结。冻结会结束搜索，同一版本在每个保留划分上只能完成一次评测。

```bash
nanorsi freeze --workspace ./lab
nanorsi eval --workspace ./lab --split test
nanorsi report --workspace ./lab
nanorsi verify --workspace ./lab
```

</details>

## 常见问题

- **目录已存在**　`demo`、`new` 和 `prepare` 都需要新目录。已配置的实验用 `nanorsi run --workspace ./lab` 续跑，换模型或搜索设置时新建工作区。
- **找不到 nanorsi**　回到仓库根目录执行 `source .venv/bin/activate`，再运行 `nanorsi --version`。
- **接口连不上**　检查模型权限和密钥文件，确认地址没有重复的 `/chat/completions`。用 `nanorsi doctor --workspace ./lab --check-model` 发送真实请求。检查基准工作区时，把 `./lab` 换成 `./tb`。

[内核规范](docs/specification.md) · [研究笔记](docs/research/notes/) · [设计取舍](docs/design/minimal-rsi-v0.7.md) · [贡献指南](CONTRIBUTING.md) · [更新记录](CHANGELOG.md) · [CI](https://github.com/xxwtiancai/nanoRSI/actions/workflows/ci.yml) · [Apache-2.0](LICENSE)

---

感谢 OpenAI 通过 [Codex for Open Source](https://openai.com/form/codex-for-oss/) 计划提供 6 个月的 ChatGPT Pro 会员支持，用于开发和测试 nanoRSI。
