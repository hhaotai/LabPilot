[![LabPilot · 同一道题，第三轮让 Qwen3-4B 从错变对，也让 Phi-4-mini 从对变错。查看逐题记录。](docs/assets/labpilot.svg)](examples/rounds/REPORT.md#证据回查)

<p align="center">
  <strong>实验重跑了，论文里哪句话需要改？</strong><br>
  用 Codex 或 Claude Code 核对数字、追查反例。
</p>

<p align="center">
  <a href="https://github.com/hhaotai/LabPilot/releases/download/v0.3.0/labpilot-codex-0.3.0.zip"><img src="docs/assets/codex.svg" width="142" alt="下载 Codex 项目级 Skill"></a>&nbsp;
  <a href="https://github.com/hhaotai/LabPilot/releases/download/v0.3.0/labpilot-claude-0.3.0.zip"><img src="docs/assets/claude.svg" width="178" alt="下载 Claude Code 项目级 Skill"></a>
</p>

<p align="center">
  <a href="docs/english.md">English</a> ·
  <a href="docs/clients.md">安装指南</a> ·
  <a href="examples/rounds/REPORT.md">研究报告</a> ·
  <a href="examples/rounds/README.md">复算</a> ·
  <a href="docs/architecture.md">架构</a>
</p>

**把 ZIP 解压到项目根目录，新开会话。** 只需 Python 3.10+。分析样例无需额外 API Key 或 MCP 配置。[让 Agent 代装](docs/clients.md#让-agent-代装)

```text
用 $labpilot 复核内置练习稿。
哪两句需要改？给出证据行号和改写建议。
```

Claude Code 用 `/labpilot` 开头。有自己的数据？试试「用 `results.json` 核对 `paper.tex` 里报告的准确率。列出两边的分母和行号，先别重跑。」

## 两句实验结论，哪里写错了？

这份[练习稿](examples/rounds/draft.md)由 LabPilot 编写。下面是依据 [DebateLedger](https://huggingface.co/datasets/XINLI1997/DebateLedger) 公开记录给出的改写建议。

```diff
- 我们在 GSM8K 上实际分析了 900 场讨论。
+ 计划 900 场，实际分析 899 场。

- 第二轮三票一致就停止，每个模型都没有少答对。
+ 主实验多答对 9 场，Qwen3-4B 少答对 4 场。
```

**第一句查分母。** [结果文件第 98 行](examples/rounds/data/receipt.json#L98)记录 899 场。Qwen3-4B 的日志比同任务另外两组少了 `gsm8k_494`，缺失原因未知。

**第二句找反例。** 同样是 Qwen3-4B，第二轮都是三票一致。提前停止会让它[错失一次纠正](examples/rounds/data/mmlu-pro.csv#L4611)，也能让它[避免一次改错](examples/rounds/data/mmlu-pro.csv#L4706)。在这个模型的全部记录里，前者 8 场，后者 4 场。

Agent 负责读文稿、选择要核对的字段和提出改写。LabPilot 重算结果、返回行号。练习稿预先指定了两处检查，覆盖范围仅限这两句。

### 下周打开项目，还能用上周的结论吗？

保存一次引用后，不用再把研究背景讲一遍。比如[这个两次会话的例子](docs/desk.md#下一次会话)，更新日志备注时，原数字仍可引用。准确率从 82.5% 变成 81.3% 时，LabPilot 暂停引用旧结论，指出文稿第 2 行和结果第 3 行的冲突。

## 多跑一轮，真的更准吗？

封面展示同一道 MMLU-Pro 题。第三轮让 [Qwen3-4B](examples/rounds/data/mmlu-pro.csv#L6524) 从错变对，却让 [Phi-4-mini](examples/rounds/data/mmlu-pro.csv#L4365) 把正确答案改错了。

[![六模型的 6,925 场主实验。第一轮净增 415 场，第二轮净增 126 场，第三轮净增 22 场。](docs/assets/rounds.svg)](examples/rounds/REPORT.md)

第三轮纠正 153 场，改错 131 场，整体正确率提高 **0.32 个百分点**。按题号聚类的近似 95% 区间为 −0.15 到 +0.79 个百分点。Qwen3-4B 单独净增 32 场，其余五个模型合计净减 10 场。

### 第二轮全票一致，可以提前停止吗？

> 三票完整且一致时保留第二轮答案，其他情况继续到第三轮。只看当前投票，决定时不读取正确答案。

先回放六个模型的主实验，再按[已记录的规则](examples/rounds/protocol.json)检查另外五组日志。三行数据都与始终采用第三轮答案比较。

| 数据 | 已读场次 | 可跳过的第三轮 | 避免改错 | 错失纠正 | 净变化 |
|---|---:|---:|---:|---:|---:|
| MMLU-Pro · 六模型 | 6,925 | **4,831** | 21 | 12 | **+9** |
| MMLU-Pro · Qwen3-32B 两种模式 | 400 | 323 | 0 | 0 | 0 |
| GSM8K · 三个模型 | 899 / 900 | 882 | 0 | 0 | 0 |

**暂不建议给所有模型统一启用。** 主实验里可跳过 69.76% 的第三轮，分组效果却有差异。Qwen3-32B 的 200 道题与主实验重叠，GSM8K 还缺一场。离线回放无法测出真实延迟或费用降幅。

[完整报告与逐题记录](examples/rounds/REPORT.md) · [6,925 条逐场记录与 30 个汇总字段的复算凭据](examples/rounds/data/receipt.json) · [数据与许可](examples/rounds/NOTICE.md)

## 不装 Skill 也能跑

```bash
git clone --depth 1 --branch v0.3.0 https://github.com/hhaotai/LabPilot.git
cd LabPilot
python -X utf8 -m labpilot demo rounds
```

这条命令从三份 CSV 重新计算 **8,224 场**讨论的结果。Python 标准库即可，Windows 也可以用 `.\run.ps1 demo rounds`。

<details>
<summary><strong>从作者发布的逐轮投票重新计算</strong></summary>

```bash
python scripts/reproduce_rounds.py --fetch
python scripts/render_rounds.py --check
```

第一条命令下载缺少的 13 份开放文件，验证 SHA-256，重建数据并与作者发布的两张表核对。第二条确认图表和报告仍与计算结果一致。已有缓存时可省略 `--fetch`。[方法、分母与缺失处理](examples/rounds/README.md)

</details>

<details>
<summary><strong>保存这次分析，让下一次会话接着查</strong></summary>

```bash
python -m labpilot demo rounds --save-to artifacts/rounds
python -m labpilot desk artifacts/rounds/desk.json --roots artifacts/rounds/roots.json --against artifacts/rounds/baseline.json --only early-stop
```

打开 `review.md` 查看证据。`third-round`、`early-stop`、`transfer` 分别对应逐轮收益、早停反例和迁移边界。每个问题只重读自己的引用。已有目录会保留，请为下一次分析另选目录名。

</details>

## 带到你的研究里

| 你手上的材料 | 可以直接问 Agent | 用法 |
|---|---|---|
| 论文与实验日志 | 上周引用的数字，今天还对吗？ | [文稿对账与跨文件引用](docs/desk.md) |
| 多轮投票记录 | 跳过一轮，会漏掉哪些纠正？ | [多轮 CSV 格式](examples/rounds/README.md#使用自己的记录) |
| 两份逐题评测 | 从任务等权换成仓库等权，谁领先？ | [SWE-bench Verified · 500 题](examples/verified/README.md) |
| lm-eval 回答和计票规则 | 只改评分，能否复用已有回答？ | [日志与评分复核](docs/methods.md) |
| 多个验证实验 | 数据和训练配置同时变了，还缺哪个对照？ | [RD-Agent 与实验规划](docs/architecture.md#rd-agent) |

LabPilot 只核对明确绑定的证据。冲突出现时，受影响的判断会暂停引用。宿主 Agent 保留原生工具和审批流程。尚未测量 LabPilot 对通用 Agent 任务成功率的影响。

[Skill 与只读 MCP](docs/clients.md) · [研究记忆与 ARIS](docs/clients.md#aris) · [MIT 代码许可](LICENSE) · [第三方许可](THIRD_PARTY.md)
