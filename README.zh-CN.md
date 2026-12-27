<p align="center">
  <img src="docs/assets/brand/nanorsi-hero.png" alt="nanoRSI" width="480">
</p>

<p align="center">
  <a href="README.md">English</a> ·
  <a href="#快速开始">离线入门</a> ·
  <a href="#接入模型">配置模型</a> ·
  <a href="#运行-terminal-bench">跑基准</a> ·
  <a href="#terminal-bench-20-小规模实测">实验结果</a>
</p>

**nanoRSI 是一套可以在笔记本上跑的智能体自我改进实验。** 模型权重保持不变，智能体根据失败记录修改自己的代码、提示词或配置，再用任务自带的测试决定是否保留改动。

## 快速开始

先用[预设回复](src/nanorsi/templates/demo.json)跑一轮。文件操作、判分和选择都在本机执行，无需安装项目、密钥或 Docker。准备 Git、Python 3.11+ 和 Bash，Windows 用户可用 WSL。

```bash
git clone https://github.com/xxwtiancai/nanoRSI.git
cd nanoRSI
python3 --version
python3 demo.py
```

已有代码就从仓库根目录执行最后两行。若版本低于 3.11，后续把 `python3` 换成已安装的新版解释器，如 `python3.11`。

看到下面三行，说明你已完成一轮搜索。

```text
Round 1   A 100.0% · selected r0A
Test      seed   0.0%  (1/1 graded)
Test      r0A    100.0%  (1/1 graded)
```

`seed` 是初始版，`r0A` 是第一轮的候选 A。打开 `nano-demo/reports/report.md` 看报告。这组演示分数只用来解释流程。想再跑一次，用 `python3 demo.py another-demo` 创建新目录。

## 智能体如何改进

**跟着一道词频题，找出智能体说“完成了”却得零分的原因。** 以下命令都在仓库根目录执行，使用上一步的 `nano-demo/`。

### 1. 找到失败原因

```bash
round=nano-demo/.nanorsi/rounds/r0
cat "$round/traces/wordcount.txt"
cat "$round/report.json"
```

任务要求把最常见的三个词写进 `out/top3.txt`。初始版第一步就说 `done`。轨迹里虽然有 `finished True`，但文件没有生成，4 项检查全失败了。分析员把原因记为 `premature_done`，即过早结束。

### 2. 看它改了什么

```bash
cat nano-demo/.nanorsi/rounds/r0/A/diff.patch
```

这次只改了 [policy.toml](src/nanorsi/templates/default/harness/policy.toml) 里的一个开关。

```diff
-verify_before_done = false
+verify_before_done = true
```

### 3. 检查改动有没有生效

```bash
runs=nano-demo/.nanorsi/evals
cat "$runs"/r0A-*/wordcount*/trajectory.md
```

候选 A 第一次说 `done` 时收到了检查提醒。接着它执行命令，写出 `the`、`and`、`dog`，然后再次说 `done`。为什么这一次可以结束？打开 [agent.py](src/nanorsi/templates/default/harness/agent.py)，看看 `_nudge` 函数里的 `loop.verified` 是什么时候变成 `True` 的。

![读取轨迹、修改候选、审查和试跑、选择下一轮起点](docs/assets/brand/search-loop.svg)

这套执行代码、提示词和配置合称 **harness**。nanoRSI 用不超过 2,500 行标准库 Python 实现了 [RRSI](https://github.com/google-research/rrsi) 的核心搜索流程。继续读 [evolve.py](src/nanorsi/evolve.py) 的 `round_` 和 [select.py](src/nanorsi/select.py) 的 `judge`，就能追到一次选择的依据。候选也可能因同分但更省 token 而获选。

## 接入模型

想先核对已发布的数字？直接跳到[实验结果](#terminal-bench-20-小规模实测)，无需密钥。要自己跑实验，请先完成以下两步，再选内置任务或 Terminal-Bench。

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

## 用内置任务做第一次实验

**先用这条路线检查模型能否完成整个流程。** 内置 8 道练习题，不需要 Docker。只想跑真实基准，可以直接跳到[下一节](#运行-terminal-bench)。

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

## Terminal-Bench 2.0 小规模实测

固定 GLM-5.3，在两轮搜索后冻结 `r1B`。4 道未参与搜索的任务，每个版本每题各跑 2 次。

| 指标 | 初始版 | 冻结版 |
| --- | ---: | ---: |
| 通过次数 | 5/8（62.5%） | 7/8（87.5%） |
| 每次测试平均 token | 184,650 | 160,148 |

通过率提高 **25 个百分点**，测试时平均 token 减少 **13.3%**，不含搜索开销。2 道改善，2 道持平。单次小样本尚不能证明稳定增益。

**无需密钥即可复算。** 从仓库根目录运行以下命令，读取公开的脱敏账本。输出应包含 `Verified 149 events` 和逐题成绩。

```bash
PYTHONPATH=src python3 examples/results/terminal-bench-v0.7/collect.py
```

[查看实验记录](examples/results/terminal-bench-v0.7/) · [试用冻结版](examples/benchmarks/terminal_bench/#try-a-frozen-harness) · [v0.6 递归改进对照](examples/results/terminal-bench-v0.6/)

## 常见问题

- **目录已存在**　`demo`、`new` 和 `prepare` 都需要新目录。已配置的实验用 `nanorsi run --workspace ./lab` 续跑，换模型或搜索设置时新建工作区。
- **找不到 nanorsi**　回到仓库根目录执行 `source .venv/bin/activate`，再运行 `nanorsi --version`。
- **接口连不上**　检查模型权限和密钥文件，确认地址没有重复的 `/chat/completions`。用 `nanorsi doctor --workspace ./lab --check-model` 发送真实请求。检查基准工作区时，把 `./lab` 换成 `./tb`。

[内核规范](docs/specification.md) · [研究笔记](docs/research/notes/) · [设计取舍](docs/design/minimal-rsi-v0.7.md) · [贡献指南](CONTRIBUTING.md) · [更新记录](CHANGELOG.md) · [CI](https://github.com/xxwtiancai/nanoRSI/actions/workflows/ci.yml) · [Apache-2.0](LICENSE)

---

感谢 OpenAI 通过 [Codex for Open Source](https://openai.com/form/codex-for-oss/) 计划提供 6 个月的 ChatGPT Pro 会员支持，用于开发和测试 nanoRSI。
