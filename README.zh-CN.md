<p align="center">
  <img src="docs/assets/brand/nanorsi-hero.png" alt="nanoRSI：小内核，让改进有据可查" width="100%">
</p>

<p align="center"><strong>固定模型，让智能体试着改进自己的代码。</strong></p>

<p align="center">
  <a href="https://github.com/xxwtiancai/nanoRSI/actions/workflows/ci.yml"><img src="https://github.com/xxwtiancai/nanoRSI/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&amp;logoColor=white" alt="Python 3.11+"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/runtime_dependencies-0-f4512c" alt="零第三方运行时依赖"></a>
  <a href="CHANGELOG.md"><img src="https://img.shields.io/badge/version-0.7.0-f4512c" alt="版本 0.7.0"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-171717" alt="Apache-2.0 许可"></a>
</p>

<p align="center">
  <a href="README.md">English</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="#接入模型">接入模型</a> ·
  <a href="examples/benchmarks/terminal_bench/">Terminal-Bench</a> ·
  <a href="docs/research/notes/">论文笔记</a>
</p>

## Terminal-Bench 2.0 小规模实测

固定 **GLM-5.3** 的权重，nanoRSI 经过两轮搜索，冻结了选出的智能体。我们用 4 道未参与搜索的任务做对照，初始版和冻结版每题各跑 2 次。

| 未见任务表现 | 初始版 | 冻结版（`r1B`） | 变化 |
| --- | ---: | ---: | ---: |
| 通过次数 | 5/8（62.5%） | 7/8（87.5%） | **+25 个百分点** |
| 每次试验平均消耗的 token | 184,650 | 160,148 | **−13.3%** |

4 道题中，2 道改善，2 道持平。单次小样本结果尚不能证明在整个基准上有稳定提升。表中的 token 只统计测试阶段，不含搜索开销。

[查看逐题结果与复核方法](examples/results/terminal-bench-v0.7/) · [试用冻结版智能体](examples/benchmarks/terminal_bench/#try-a-frozen-harness)

## 快速开始

在仓库根目录，用 **Python 3.11+** 和 Bash 跑一轮。无需安装、密钥或 Docker。Windows 用户可用 WSL。

```bash
python demo.py
```

第一次，智能体没写文件就结束了。改了[一个设置](src/nanorsi/templates/default/harness/policy.toml)后，它会在结束前收到检查提醒，补齐漏掉的文件。

```diff
-verify_before_done = false
+verify_before_done = true
```

打开 **`nano-demo/reports/report.md`** 看选中了哪个版本。演示用[预设回复](src/nanorsi/templates/demo.json)代替模型，文件操作、评分和筛选都在本机执行。演示分数只用来解释流程。

<details>
<summary>还没下载代码？或想再跑一次？</summary>

```bash
git clone https://github.com/xxwtiancai/nanoRSI.git
cd nanoRSI
python demo.py
```

已有目录会保留。换个新目录运行 `python demo.py another-demo`。如果系统的 Python 版本太旧，请改用 `python3.11 demo.py` 或更新版本。

</details>

## 智能体如何改进

![从执行记录分析失败，修改候选版本，检查并测试，选出下一轮的起点](docs/assets/brand/search-loop.svg)

nanoRSI 用不超过 2,500 行标准库 Python 实现了 [Google RRSI](https://github.com/google-research/rrsi) 的核心搜索流程。模型权重保持不变。搜索可以修改 [智能体的 Python 循环](src/nanorsi/templates/default/harness/agent.py)、提示词、工具和配置。

1. **读执行记录**，找出多次失败的共同原因，也记录哪些做法有效。
2. **改一个副本**，标明想解决什么问题。越到后期，每个候选能同时做的改动越少。
3. **检查再运行**，筛查针对题目的特例和越界修改，试跑通过后再用任务自带的测试评分。
4. **决定去留**，结合历史最高分、评测波动和 token 成本选出下一轮的起点。没有合适的候选就保留原版。

## 接入模型

> **请在隔离环境中运行。** 模型生成的 Python 和 Bash 可以使用当前用户权限。即便任务使用 Docker，候选 Python 仍可能在宿主机执行。在线调用可能产生费用。[安全说明](SECURITY.md)

在虚拟环境中安装项目。将下面的模型名、兼容 Chat Completions 的地址和密钥文件路径换成自己的。密钥文件只放一行密钥，保存在仓库和工作区之外。

```bash
python -m pip install -e .
nanorsi run --workspace ./lab \
  --model YOUR_MODEL \
  --base-url https://example.com/v1 \
  --api-key-file \
    ~/.nanorsi/keys/provider.key
```

`run` 会自动搜索、冻结选中版本、在测试集上评测、生成报告并校验账本。中断后执行 `nanorsi run --workspace ./lab` 续跑。用 `nanorsi doctor --workspace ./lab` 检查配置。

| 想知道什么 | 在工作区里看哪里 |
| --- | --- |
| 哪个版本获选，花了多少 token？ | `reports/report.md` |
| 代码到底改了什么？ | `diff -ru harness harness.final` |
| 为什么采纳或拒绝这次修改？ | `.nanorsi/rounds/r0/` 和 `reports/report.json` |

## 继续探索

- **读代码**　从 [一轮搜索](src/nanorsi/evolve.py) 读到 [选择规则](src/nanorsi/select.py)。[内核规范](docs/specification.md) 列出了实现和原论文的区别。
- **跑基准**　按 [Terminal-Bench 2.0 指南](examples/benchmarks/terminal_bench/) 准备环境。内置的 8 个练习任务只用于学习和检查安装。
- **对比实验**　[v0.7 小规模实测](examples/results/terminal-bench-v0.7/) 检验了智能体自身的改动。[v0.6 的对照实验](examples/results/terminal-bench-v0.6/) 单独研究了改进器改写自身指令能否带来额外收益，这个问题仍待验证。
- **参与项目**　[研究笔记](docs/research/notes/) · [设计取舍](docs/design/minimal-rsi-v0.7.md) · [贡献指南](CONTRIBUTING.md) · [更新记录](CHANGELOG.md)

---

<p align="center">
  <strong>感谢 OpenAI 赞助 6 个月的 ChatGPT Pro 会员</strong><br>
  这份支持来自 <a href="https://openai.com/form/codex-for-oss/">Codex for Open Source</a> 计划。我们将使用 Codex 开发和测试 nanoRSI。
</p>
