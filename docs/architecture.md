# 一条科研结论的生命周期

**研究者交接的是一个尚未完全解决的问题。** 接手者需要厘清当时实际观察到什么，哪种解释还经得起反例，以及今天改变了什么条件。LabPilot 把这三件事保存为能回读的记录。

```mermaid
flowchart TD
    Agent["Codex / Claude Code"] --> Skill["项目级 Skill"]
    Agent --> MCP["只读 MCP"]
    Skill --> CLI["本地 CLI"]
    MCP --> Engine["复核引擎"]
    CLI --> Engine
    Paper["论文原句、实验台账、结果 JSON"] --> Desk["字段定位、数字对账、快照比较"]
    Trace["DebateLedger 原始轨迹"] --> Votes["逐题配对、第三轮计票、起始选项分层"]
    Votes --> Desk
    Desk --> Brief
    MCP --> Desk
    CLI --> Desk
    Logs["lm-eval / CSV / JSONL"] --> Parse["配对、覆盖率、指纹"]
    Files["代码、数据、运行配置"] --> Parse
    Parse --> Engine
    Engine <--> Memory["本地历史记录"]
    Memory -->|显式导出| ARIS["ARIS Research Wiki"]
    ARIS -->|状态与反证| Engine
    Engine --> Brief["可沿用的观测、疑点、下一步"]
    Ledger["已有验证实验表"] --> Plan["查找可复用对照"]
    FT["RD-Agent FTTrace"] -.->|可选 Python 适配器| Plan
    Plan --> Agent
    Brief --> Agent
```

## 复用决策

| 项目 | 用到了什么 | 当前状态 |
|---|---|---|
| [DebateLedger](../examples/debate/README.md) | 三轮多智能体记录、初始槽位、末轮投票与公布的字母序破平规则 | 直接读取四份开放 JSONL，独立重算两种计票方式，逐题定位起始选项、纠正和回退 |
| [ARIS](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/cc50a8d9471dc39dbda1c6487ffcb65deeda3e96/tools/research_wiki.py#L1586-L1659) | 实验页、结论页、支持关系、撤回和反驳状态 | 通过上游 CLI 导出。读取绑定的结论页和图关系，保留原来源指纹 |
| [EleutherAI lm-eval](https://github.com/EleutherAI/lm-evaluation-harness/blob/9da15d3c8b63e9558c30623c84eded26d27d6fb2/lm_eval/evaluator.py#L636-L667) | 逐题日志、目标与提示词指纹、实际回答、过滤器和指标 | 直接读 JSONL。额外支持限定的 GSM8K 投票重评，使用构造对照演示 |
| [MMLU collision census](https://github.com/elisaul77/lmeval-mcq-collision-census/tree/fdc60cea27d70f09cec93d6aa59d1965bc64d0e8) | 受影响题号、学科规模和旧版文件指纹 | 计算两模型分差上界、先查顺序和有条件的停止点 |
| [RD-Agent](https://github.com/microsoft/RD-Agent/blob/484776c211e4fbbeef03e0ec00d6bbee7362a4f4/rdagent/scenarios/finetune/proposal/trace.py#L49-L80) | FTTrace 中选中的父实验、配置、数据脚本和验证摘要 | 可选的进程内适配器。没有运行完整 FT-Agent、OpenCompass 或训练任务 |
| [TRL](https://github.com/huggingface/trl/pull/8944) | 奖励计算补丁影响特定分支的设计案例 | 可声明代码和条件。没有自动分析 TRL 的训练轨迹 |
| [W&B MCP](https://github.com/wandb/wandb-mcp-server/tree/e841b7e23f7553da26126095418fa35b6a0ac628)、[autoresearch](https://github.com/karpathy/autoresearch/tree/228791fb499afffb54b46200aca536f79142f117) | 可用于找实验和产物、执行受控训练 | 未连接。这些系统的汇总分不足以还原逐条回答 |
| [EvoScientist](https://github.com/EvoScientist/EvoScientist/tree/e1084efe7263749196559b338649199b6eb7f728)、[CORAL](https://github.com/Human-Agent-Society/CORAL/tree/0123dfb939b35228cf2c1fde224cd0561e727408) | 经验更新与跨 Agent 协作 | 研究参考。尚无自动策略学习或多智能体实验调度 |

## LabPilot 自己实现的判断

1. [证据解析](../labpilot/evidence.py) 和 [历史版本](../labpilot/memory.py) 记录配对、缺失、声明条件与来源。保留原始判据，避免后续重新定义成功。
2. [差异分析](../labpilot/changes.py) 将观测和汇总方式分开改变。旧、新材料与旧、新规则组合为四个结果。文件变动、所选字段变动和分支适用性分别报告。
3. [判定和界限](../labpilot/analysis.py) 计算不完整配对的保守区间、线性混合权重临界点、逐组留一和改变判定所需的最少单侧分数翻转次数。[特定评分案例](../labpilot/impact.py) 进一步利用变化方向限制，给出有条件的停止点。
4. [下一步](../labpilot/planning.py) 按已有证据建议补材料、复核评分、比较真实输入或寻找训练中间量。策略是透明规则。最终解释与执行由宿主 Agent 和研究者决定。
5. [研究交接](../labpilot/desk.py) 将一项主张与若干[实际文件中的位置](../labpilot/sources.py)绑定。对比完整文件、选中字段、原文上下文和目录绑定，只有引用受影响的问题才暂停沿用。[讨论日志适配器](../labpilot/debate.py) 复用逐行指纹、配对和四格计数，保留原始投票与另一种评分口径。

## RD-Agent

当验证集上一次修改了两个因素，例如从 `(data₀, config₀)` 到 `(data₁, config₁)`，总成绩上涨不足以说明单独更换数据会提高成绩。给 [controls 规划器](../labpilot/controls.py) 一份已有的 [实验表](../examples/controls/ledger.json)，它会重建下面四个组合。

| | 原配置 | 新配置 |
|---|---:|---:|
| 原数据 | 基线 70 | 缺失 |
| 新数据 | 已有对照 75 | 候选 74 |

在这组构造记录里，原配置下单独换数据增加 5 分。新配置下换数据的效果仍未知。先找回**原数据加新配置**，并核对同一模型、种子、验证协议及其余声明条件。表中已有一条同组合但不同种子的结果，不能直接填入这一格。四格完整时分别报告两个条件下的关注项差异和差上差。同格有重复记录时，不挑最高分。

```bash
labpilot controls examples/controls/ledger.json --json
```

### 在已有 FT-Agent 进程里使用

上游在 [选择父实验](https://github.com/microsoft/RD-Agent/blob/484776c211e4fbbeef03e0ec00d6bbee7362a4f4/rdagent/scenarios/finetune/proposal/proposal.py#L65-L122) 后生成下一轮假设。若希望复核父实验相对某个基线的两项改变，可在提交提案前调用 [proposal_context](../labpilot/rdagent.py)。在可信的同一进程里传入 `trace` 对象。无需反序列化外来的工作区或 pickle 文件。

```python
from labpilot.rdagent import proposal_context

context = proposal_context(
    trace,
    base_idx=baseline_index,
    receipts=conditions_by_trace_index,
    dataset=validation_dataset_key,
    metric=validation_metric_key,
    focus="data_script",
)
```

调用方提供实际的 `conditions_by_trace_index`，键为 Trace 中的整数编号。每个值都应记录 `model`、`seed`、`protocol`、`split`、`dataset_version` 和 `mode`，另加任务所需的其他固定条件。仅使用 `split="validation"`。保留有有效验证分的失败尝试，避免只从胜出实验倒推原因。

适配器调用 `get_sota_experiment`、`exp2idx`、`idx2exp` 和 `get_experiment_info`。从 `benchmark[dataset][metric]` 取验证分，按文件指纹寻找训练配置与数据脚本的交叉组合。输出是提供给规划者的上下文。调用者可向上游提案补充缺失组合和待查条件。这里没有替换父实验、改写上游或提交推理请求。

**适用条件。** FT-Agent 使用 [OpenCompass 验证与测试分离](https://github.com/microsoft/RD-Agent/blob/484776c211e4fbbeef03e0ec00d6bbee7362a4f4/rdagent/scenarios/finetune/train/eval.py#L190-L226)。原[汇总逻辑](https://github.com/microsoft/RD-Agent/blob/484776c211e4fbbeef03e0ec00d6bbee7362a4f4/rdagent/scenarios/finetune/benchmark/benchmark.py#L298-L305) 可能合并不同版本或模式。先核对原始行。脚本相同不能证明处理后的数据相同，配置文件相同也不能证明运行时参数相同。迟疑时保留未知，禁止拿测试分做下一轮选择。

## 如何判断这个项目是否有价值

一个强大的原生助手也能现场写出这些脚本。值得研究的增量是它在数周后还能否稳定恢复原问题，引用准确的原始记录，并选择足以改变决定的下一步。

可在独立留出的真实事件上，对照原生 Agent、加 ARIS、加 ARIS 与 LabPilot 三种配置。固定模型、可见材料、原生工具、预算和时间点。比较错误沿用、无谓重跑、证据命中、合理保留判断和总耗时。要包含无关变更与旧结论仍有效的例子。按事件划分开发与评估集。上述演示已经参与设计，不能作为独立效果证据。

[FT-Dojo](https://arxiv.org/abs/2603.01712) · [EvoScientist](https://arxiv.org/abs/2603.08127) · [CORAL](https://arxiv.org/abs/2604.01658) · [ARIS 用户报告 #522](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/issues/522)
