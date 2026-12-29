<p align="center">
  <img src="docs/assets/brand/nanorsi-hero.png" alt="nanoRSI" width="420">
</p>

<p align="center">
  <strong>固定模型权重，让智能体从失败记录中改写自己的执行程序。</strong>
</p>

<p align="center">
  简体中文 · <a href="README.md">English</a>　｜　<a href="#快速开始">快速开始</a> · <a href="#源码与数据">源码与数据</a> · <a href="#搜索算法">搜索算法</a> · <a href="#terminal-bench-20-小规模实测">实验结果</a> · <a href="docs/tutorial/README.zh-CN.md">从零实现</a>
</p>

**nanoRSI** 让你在一台笔记本上研究智能体的递归自我改进（RSI）。给它一个终端智能体、几道带测试的任务和一个模型接口。它会分析失败、提出代码修改、实测候选，最终交付一个可以直接检查的 `harness.final/` 目录。

这里的 **harness** 是模型周围的执行程序，包括 Python 循环、提示词、策略、技能和工具脚本。v0.7 用不超过 2,500 行标准库 Python 实现 [RRSI](https://github.com/google-research/rrsi) 的核心搜索流程。同一个模型承担执行和搜索，任务自带的测试给分。每轮获选的执行程序成为下一轮的起点，搜索角色和指令保持固定。

**一次公开实验**　GLM-5.3 在两道 Terminal-Bench 2.0 训练题上搜索两轮。换到四道未参与搜索的题，每题各试两次，初始版通过 **5/8**，冻结版 `r1B` 通过 **7/8**。两题改善，两题持平。样本不足以确认稳定增益。

![GLM-5.3 的两轮搜索。实线连接获选版本，虚线指向未获选版本。左侧标出训练通过次数与每次平均 token，右侧为冻结后的独立测试阶段。](docs/assets/brand/pilot.svg)

左侧是训练通过次数和每次平均 token，蓝线连接两次获选的版本。右侧是冻结后才测的四道题。

[查看原始改动](examples/benchmarks/terminal_bench/variants/glm53-r1b.patch) · [核对 149 条公开事件](examples/results/terminal-bench-v0.7/ledger.jsonl) · [查看完整实验条件](examples/results/terminal-bench-v0.7/README.md) · [历次实验](examples/results/README.md)

## 快速开始

准备 Git、Python 3.11+ 和 Bash。在 Windows 上可用 WSL。

```bash
git clone https://github.com/xxwtiancai/nanoRSI.git
cd nanoRSI
python3 --version
```

### 复算已发布的实验，取出获选版本

```bash
python3 replay.py --export ./r1B
```

这条命令从训练记录重新计算两轮选择，核对冻结后的测试成绩，再把[获选补丁](examples/benchmarks/terminal_bench/variants/glm53-r1b.patch)应用到初始程序的临时副本。初始版和冻结版的文件摘要都必须和账本相符。无需安装、密钥或 Docker，也不会执行导出的候选代码。只看结果可运行 `python3 replay.py`。

```text
Selected: seed -> r0B -> r1B
seed: 5/8 (62.5%), 184,650.4 tokens per trial
r1B: 7/8 (87.5%), 160,147.6 tokens per trial
```

打开 `r1B/agent.py` 看它怎样处理截断输出，打开 `r1B/skills/self-verify/SKILL.md` 看它怎样要求自己检查交付物。导出目录必须是新目录。要把它当作下一次搜索的起点，见[使用冻结版](examples/benchmarks/terminal_bench/README.md#try-a-frozen-harness)。复现上面的实验时应从原始种子出发。

<a id="接入模型"></a>

### 接入模型，运行自己的搜索

> [!WARNING]
> 请在一次性隔离环境中运行，限制密钥额度。候选可以改写 Python，即使用 Docker 执行基准任务，候选 Python 也可能在宿主机运行。真实请求会发送任务和轨迹，可能产生费用。请先读[安全说明](SECURITY.md)。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
nanorsi --version
```

选择账号能访问的模型和兼容 Chat Completions 的接口。下方用 [Z.ai 通用 API](https://docs.z.ai/api-reference/introduction) 举例。将密钥单独存为一行文本，放在仓库及实验目录之外。第三行填文件路径，终端中不要直接写密钥。

```bash
MODEL_ID="glm-5.3"
MODEL_BASE_URL="https://api.z.ai/api/paas/v4"
MODEL_KEY_FILE="$HOME/.nanorsi/keys/provider.key"
test -r "$MODEL_KEY_FILE" && test -s "$MODEL_KEY_FILE" && echo "Key file ready"
```

看到 `Key file ready` 后，留在同一终端，选择下面一种规模。程序会自动追加 `/chat/completions`。

| 目标 | 训练 / 验证 / 测试 / 额外保留 | 搜索轮数 | 适用条件 |
| --- | --- | ---: | --- |
| [内置文件任务](#用内置任务做第一次实验) | 4 / 2 / 2 / 0 | 2 | 本地 Bash，无需 Docker |
| [公开实验的划分](#运行-terminal-bench) | 2 / 2 / 4 / 0 | 2 | Terminal-Bench 2.0，固定实验配置 |
| [默认 mini](examples/benchmarks/terminal_bench/README.md#first-run) | 2 / 2 / 4 / 0 | 2 | 题数相同，验证题和测试题与公开实验不同 |
| [完整 nano 配置](examples/benchmarks/terminal_bench/README.md#choose-the-size-before-you-start) | 8 / 6 / 10 / 20 | 6 | 更大的搜索预算，额外保留集按需评测 |

### 用内置任务做第一次实验

下面的 `run` 会调用模型。它会创建新目录、测量初始版、搜索、冻结并测试。默认最多预留 60 次任务执行和 60 次搜索角色调用。每次都可能包含多次模型请求。

```bash
nanorsi run --workspace ./lab \
  --model "$MODEL_ID" --base-url "$MODEL_BASE_URL" \
  --api-key-file "$MODEL_KEY_FILE"
cat lab/reports/report.md
```

若中断，直接执行 `nanorsi run --workspace ./lab`，不要再传创建参数。先看 `Rounds` 判断候选是否获选，再对照 `lab/harness/` 和 `lab/harness.final/`。如果最终仍是初始版，就没有新版本可以比较。

### 运行 Terminal-Bench

需要运行中的 Docker 和 Harbor，公开实验使用 Harbor 0.28.0。首次准备会下载任务和工具。以下用 `--profile nano` 读取自定义划分，显式参数设定实际规模。

```bash
docker info
harbor --version
python examples/benchmarks/terminal_bench/prepare.py prepare ./tb \
  --profile nano --split-file examples/results/terminal-bench-v0.7/split.json \
  --model "$MODEL_ID" --base-url "$MODEL_BASE_URL" \
  --api-key-file "$MODEL_KEY_FILE" \
  --rounds 2 --candidates 2 --trials 2 --workers 3 --delta 0.017 \
  --max-rollouts 48 --max-calls 62 --runner-timeout-s 4200
nanorsi doctor --workspace ./tb
```

检查输出里的 `dry run ok` 和 `train 2, val 2, test 4`。默认 `doctor` 不调用模型。加 `--check-model` 会发送一次真实请求。下面正式启动搜索。

```bash
nanorsi run --workspace ./tb
nanorsi verify --workspace ./tb
cat tb/reports/report.md
```

[环境准备与网络排障](examples/benchmarks/terminal_bench/README.md) · [参考解健康检查与自选划分](examples/benchmarks/terminal_bench/README.md#optional-machine-specific-split)

## 源码与数据

从 [`evolve.py` 的 `round_`](src/nanorsi/evolve.py#L74-L98) 开始，沿着一次修改读完整个系统。下表左边是仓库里的实现，右边是跑完后可以查到的证据。

| 环节 | 读哪段代码 | 看工作区里的什么 |
| --- | --- | --- |
| 执行任务 | [执行循环](src/nanorsi/templates/default/harness/agent.py) · [运行器](src/nanorsi/runner.py) | `harness/` 及试验目录里的 `trajectory.md` |
| 组织数据 | [内置任务](src/nanorsi/templates/default/tasks/manifest.json) · [基准适配器](examples/benchmarks/terminal_bench/prepare.py) | `tasks/manifest.json` |
| 分析和修改 | [分析](src/nanorsi/analyze.py) · [提案](src/nanorsi/propose.py) · [审查](src/nanorsi/critic.py) | `.nanorsi/rounds/r0/` 下的分析、草稿、裁决和补丁 |
| 判分与选优 | [评测](src/nanorsi/evaluate.py) · [选择](src/nanorsi/select.py) | `.nanorsi/ledger.jsonl` 中的 `scored`、`edit` 和 `round` |
| 冻结与比较 | [冻结](src/nanorsi/evolve.py#L208-L228) · [报告](src/nanorsi/report.py) | `harness.final/`、`reports/report.md` 和 `report.json` |

Terminal-Bench 把[共享的执行循环](src/nanorsi/templates/default/harness/agent.py)与[基准专用提示和配置](examples/benchmarks/terminal_bench/harness/)组装成种子。负责分析、提案和审查的[搜索指令](examples/benchmarks/terminal_bench/search/)单独存放，执行器不能把它们作为候选改动提交。

### 数据从哪里来

[内置任务](src/nanorsi/templates/default/tasks/)把题目、输入和检查程序放在一起。例如[词频任务](src/nanorsi/templates/default/tasks/wordcount/)给定一份 `notes.txt`，要求把出现次数最多的三个词写进 `out/top3.txt`。[检查器](src/nanorsi/templates/default/tasks/wordcount/check.py)分别核对文件、行数、排序与格式。一次执行拿到的分数是通过的检查数除以总检查数。

[Terminal-Bench](examples/benchmarks/terminal_bench/README.md) 则由 Harbor 启动容器，用基准自带的测试判分。这次实验每次执行只取 0 或 1。训练题可以重复执行，验证、测试及额外保留题在冻结后才开放。验证器没能运行和交付物确实错误需要分开记录，前者不能直接当成零分。

**接入自己的任务。** 一道任务需要唯一的 `task_id`、固定的 `split` 和可执行的任务说明。可以给本地目录准备输入文件，再用独立程序检查输出。接入其他沙箱时，按[运行器与判分器协议](docs/specification.md#rollout-and-evaluator-protocols)传递任务和结果。已有实验把任务和初始版固定在账本里，换题时请新建工作区。

[源码阅读路线](src/README.md) · [示例与适配器](examples/README.md) · [内核规范](docs/specification.md) · [设计取舍](docs/design/minimal-rsi-v0.7.md)

## 搜索算法

**一次任务内**，模型根据工具输出决定下一步。**跨任务时**，搜索程序把训练轨迹当作证据，生成可以留在下一轮的改动。初始版和候选都在同一训练划分上接受任务测试，保留题不参与选择。

下面沿着两轮搜索，看看为什么同一个选择器会先接受更高的成本，再奖励节省。

### 第一轮，为什么接受更贵的版本？

[大学知识图谱查询](https://github.com/harbor-framework/terminal-bench-2/blob/2fd12b88aafdd04a52c298e3940bcb189f9766d6/sparql-university/instruction.md)里，初始版的查询可以运行，却漏了一名符合条件的教授。它看到的长输出被截断，后来又依赖手工核对。

`r0B` 会标出哪些内容没显示，要求分段重读，打开完成前核查，并加入自查技能。训练通过数从 3/4 到 4/4，每次平均 token 从 80,068 升到 180,874。这个分数变化超过了选择容差，额外成本在本次规则允许的范围内。

### 第二轮，为什么满分还要换？

[日志匹配任务](https://github.com/harbor-framework/terminal-bench-2/blob/2fd12b88aafdd04a52c298e3940bcb189f9766d6/regex-log/instruction.md)的一次执行中，模型在第 19 步单独写了 `done`，解析器没认出来。`r1B` 兼容了这种结束信号，也让截断提示在历史压缩后留下来。两版都过了 4/4，后者每次平均 142,479 token，比 `r0B` 少 **21.2%**。多项改动一起发生，单项贡献未知。

[实际选择器](src/nanorsi/select.py#L44-L76)先检查候选分数是否达到历史最佳分减去容差。超过容差的提分要满足成本上限，容差内还会权衡成本与结构新颖性。没有合格候选就保留原版。这里的 `0.017` 是搜索参数，不代表统计显著性。

### 改一处选择规则会怎样？

把第二轮的账本数字代入[成本规则](src/nanorsi/select.py#L44-L53)。当两版同分、候选没有新增结构时，这个配置下的判据只剩一项。下面从仓库根目录运行，不调用模型。

```bash
PYTHONPATH=src python3 - <<'PY'
from nanorsi.config import EvolveConfig
from nanorsi.select import cost_rule

change = (142478.75 - 180874) / 180874
for weight in (15, 0):
    ok, reason = cost_rule(0, change, 0, 0.017, EvolveConfig(w_c=weight))
    print(weight, ok, reason)
PY
```

原权重为 15，选择分约为 +3.18，B 入围。权重改成 0，选择分也变为 0，没能严格超过门槛。A 只有 2/4，因此这一轮会留下 `r0B`。这能解释一次决策，不能据此推断 `r0B` 在测试集上的成绩。

## Terminal-Bench 2.0 小规模实测

冻结后，初始版与 `r1B` 在相同的四道测试题上各执行两次，16 次均拿到判分。每格列出通过次数和两次执行合计的 token。

| 测试任务 | 初始版 | 冻结版 r1B |
| --- | ---: | ---: |
| 从图片还原代码 | 2/2 · 582,781 | 2/2 · 133,505 |
| 多约束排程 | 2/2 · 43,679 | 2/2 · 51,840 |
| [识别票据并汇总金额](https://github.com/harbor-framework/terminal-bench-2/blob/2fd12b88aafdd04a52c298e3940bcb189f9766d6/financial-document-processor/instruction.md) | 1/2 · 602,790 | **2/2** · 688,635 |
| [用 Vim 宏改写百万行 CSV](https://github.com/harbor-framework/terminal-bench-2/blob/2fd12b88aafdd04a52c298e3940bcb189f9766d6/large-scale-text-editing/instruction.md) | 0/2 · 247,953 | **1/2** · 407,201 |
| **合计** | **5/8** · **1,477,203** | **7/8** · **1,281,181** |

两道多通过一次的题都花了更多 token。总体测试均耗下降 **13.3%**，主要来自图片还原代码一题。票据题中，初始版曾在第 47 步正常结束却填错金额，冻结版曾用完 60 步却通过全部检查。任务测试看的是真正交出的文件。

**完整开销。** Apple M1 Pro，32 GiB，GLM-5.3，关闭 thinking，温度 0，3 并发。从搜索到最终校验耗时 93 分 19 秒，不含下载和参考解检查。启动了 39 次任务执行和 23 次搜索角色调用。账本记下约 675 万 token，训练中断前有 81 个回复缺少用量，实际总量未知。测试均耗不包含搜索成本。

**能说明什么？** 这次观察到两次额外通过。四道题、一次搜索、固定评测顺序，仍然不足以说明收益可重复。验证下一次改进要使用未参与开发的新题。v0.7 固定改进器的角色与指令。[v0.6 的递归对照](examples/results/terminal-bench-v0.6/README.md)另行研究了改进器自改写，两组唯一的采纳都早于首次自改，无法把增益归给递归机制。

[运行代码 f4082c0](https://github.com/xxwtiancai/nanoRSI/commit/f4082c061cd8408f7f1e0c1e8cb6282f299a92ae) · [数据划分](examples/results/terminal-bench-v0.7/split.json) · [证据与排除项](examples/results/terminal-bench-v0.7/README.md) · [复算源码](examples/results/terminal-bench-v0.7/collect.py)

## 复现与扩展

- **分步运行。** 已准备好工作区时，可用 `nanorsi evolve`、`freeze`、`eval`、`report`、`verify` 分步操作，每条都加 `--workspace ./tb`。搜索因预算耗尽而暂停时，先恢复搜索再冻结。冻结后每个版本在每个保留划分上只完成一次评测。
- **检查环境。** `python3 demo.py` 用预设回复运行一轮本地搜索，在 `nano-demo/` 生成实际文件和报告。重复时给它新的目录名。
- **自己实现。** [十课代码与互动实验](docs/tutorial/README.zh-CN.md)使用独立的练习程序。在本地用浏览器打开 `docs/index.html`，点击「教程」。练习成绩与上表的真实实验分开。
- **继续研究。** [研究笔记](docs/research/notes/README.md)按改进对象整理文献和复现边界。项目内的实测见[实验索引](examples/results/README.md)。

[文档](docs/README.md) · [项目宗章](docs/PROJECT_CHARTER.md) · [贡献与测试](CONTRIBUTING.md) · [变更记录](CHANGELOG.md) · [CI](https://github.com/xxwtiancai/nanoRSI/actions/workflows/ci.yml) · [Apache-2.0](LICENSE)

感谢 OpenAI 通过 [Codex for Open Source](https://openai.com/form/codex-for-oss/) 计划提供 6 个月的 ChatGPT Pro 会员支持，用于开发和测试 nanoRSI。
