# 一条科研结论的生命周期

**研究者交接的是一个尚未完全解决的问题。** 接手者需要厘清当时实际观察到什么，哪种解释还经得起反例，以及今天改变了什么条件。LabPilot 把这三件事保存为能回读的记录。

```mermaid
flowchart TD
    Agent["Codex / Claude Code"] --> Skill["项目级 Skill"]
    Agent --> MCP["只读 MCP"]
    Skill --> CLI["本地 CLI"]
    CLI --> Inquiry["研究问题、竞争解释、预先约定"]
    CLI --> Search["公开元数据 / 本地 BM25"]
    Search --> Notes["核读笔记、固定条件与缺失组合"]
    Notes --> Inquiry
    Inquiry --> Panel["可选的 2 至 8 份独立预测"]
    Inquiry --> Run["授权的本地脚本、输入快照与执行收据"]
    Run --> Compare
    Panel --> Compare["实测对照与分歧"]
    Inquiry --> Compare
    Compare --> Replay["复核证据与只读预演"]
    Replay --> Brief
    Replay --> Draft["有适用边界的论文初稿与段落依据"]
    Draft --> Recheck["原文、观测和执行收据复核"]
    Recheck --> Agent
    MCP --> Replay
    MCP --> Engine["复核引擎"]
    CLI --> Engine
    Paper["论文原句、实验台账、结果 JSON"] --> Desk["字段定位、数字对账、快照比较"]
    Trace["DebateLedger 原始轨迹"] --> Votes["逐题配对、第三轮计票、起始选项分层"]
    Votes --> Rounds["同场逐轮比较、早停回放"]
    Rounds --> Limits["分组反例、缺失界限、迁移复核"]
    Limits --> Desk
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

## 如何把评审和证据分开

一份研究档案有三个相互独立的判断。`plan.json` 为每个机制声明条件预测。`panel` 记录 2–8 位评审分别认为会出现哪些读数。`observe` 根据证据与原规则归类。模型之间的共识无法改变采用门槛。可用[真实共同研究](../examples/title-study/README.md)查看这三者如何发生冲突。

| 组件 | 输入和职责 |
|---|---|
| `design.py` | 比较条件预测的交集与差异，排序已就绪的科学对照 |
| `catalog.py`、`discovery.py` | 显式检索元数据，按来源与位置记录已读发现，在可比笔记里找缺少的条件组合 |
| `execution.py` | 将方案、前置观测、脚本和输入快照绑定到一次运行，核对成功输出与收据 |
| `reviewers.py` | 并行运行明确指定的适配器，逐份核对任务标识，缺失回复保留待收状态 |
| `manuscript.py`、`paper_render.py` | 生成可编辑稿和段落证据索引，回读研究现状并核对文件内容 |
| `panel.py` | 生成最小任务包，按角色与方案版本校验回复，比较评审预测 |
| `inquiry.py` | 在同一条历史链里保存方案、评审内容摘要、揭示记录、观察和结论。重读证据并传播依赖失效 |
| `paired.py` | 按唯一 ID 逐行核对两个二元结果，计算得失与跨过指定边界的最小评分差异 |
| `research_view.py` | 对未测或已测分支做只读预演。替换前置观察时撤回依赖它的结果 |

主持者可通过 CLI 写入档案。MCP 只提供已绑定问题的只读状态、假设预演和写作条件检查。研究目录中的请求与回复是普通文件，适合可信合作者，无法提供操作系统级别的隔离。评审时只传递经检查的请求，回复中的文字一律当作数据处理。

## 证据怎样影响文稿

用[第四组补测](../examples/fourth-cell/README.md)说明。两个配对差来自同一张表中不同的列。交互差依赖两条已确认观测，还依赖一次成功运行的脚本、输入、收据和输出。历史记录保存依赖版本。`next` 先核对直接证据，再沿依赖关系逐项暂停旧判断。`paper --check` 对照旧稿的观测版本和段落依赖，输出需要重审的段落。作者自由文字即使文件未变，也需要人工判断。更多见[执行和写作约定](workflow.md)。

## 一次真实分析经过哪些步骤

以[多轮讨论研究](../examples/rounds/README.md)为例。研究者关心的是提前停止能否在每个组中保住正确数。主分析用于形成问题，另外五组用于检查已固定的规则。两者分别报告。

| 阶段 | 具体工作 | 产物与实现 |
|---|---|---|
| 先写问题 | 指定停止信号、比较基线、何时撤回判断，记录已见数据 | [分析约定](../examples/rounds/protocol.json) · [公开提交](https://github.com/hhaotai/LabPilot/commit/e82c00eea38f5bdd2d6d5ff9ef81a4d8882c97df) |
| 重建证据 | 固定数据修订与文件指纹，重算每个阶段的得票，保留重复运行，与上游两张表核对 | [适配器](../scripts/reproduce_rounds.py) · [核对记录](../examples/rounds/data/receipt.json) |
| 回放决策 | 决策入口只接收第二轮三个选项，评分使用保留的分支结果。控制组始终采用第三轮 | [投票状态与配对计数](../labpilot/rounds.py) |
| 挑战结论 | 检查不同分组、题号等权、共同题集、按题聚类的区间、迁移缺口与反例 | [分析与迁移判定](../labpilot/rounds_study.py) · [报告](../examples/rounds/REPORT.md) |
| 交给下次会话 | 记录问题、分差、证据行和文件指纹。每次按问题复核引用，需要时由 Agent 修改文稿 | [研究记录](../labpilot/desk.py) · [只读 MCP](../labpilot/server.py) |

让研究者能够复核结论的关键在于保留三层信息。**观测**记下这次确实看到了什么。**规则**决定何时停止或如何评分。**解释**限定这批观测能支持什么结论。更换规则后可以复用适用的观测。解释遇到反例时，需要回到原始行与分组范围。

演示里的[练习稿](../examples/rounds/draft.md)预先绑定两项检查。数量检查调用通用的 [cite](../labpilot/cite.py)，模型结论检查找出早停正确数下降的组。真实文稿由宿主 Agent 选择语句与指标，LabPilot 回读这些证据。用户上传自有 CSV 时，需保证第二轮状态没有混入后续信息。

## 复用决策

| 项目 | 用到了什么 | 当前状态 |
|---|---|---|
| [DebateLedger](../examples/rounds/README.md) | 逐轮多智能体记录、初始槽位、字母序破平规则与上游汇总 | 多轮分析重建 11 份日志并核对两张表。[同伴讨论与自修](../examples/debate/README.md)另用四份日志和两种计票方式 |
| [ARIS](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/cc50a8d9471dc39dbda1c6487ffcb65deeda3e96/tools/research_wiki.py#L1586-L1659) | 实验页、结论页、支持关系、撤回和反驳状态 | 通过上游 CLI 导出。读取绑定的结论页和图关系，保留原来源指纹 |
| [EleutherAI lm-eval](https://github.com/EleutherAI/lm-evaluation-harness/blob/9da15d3c8b63e9558c30623c84eded26d27d6fb2/lm_eval/evaluator.py#L636-L667) | 逐题日志、目标与提示词指纹、实际回答、过滤器和指标 | 直接读 JSONL。额外支持限定的 GSM8K 投票重评，使用构造对照演示 |
| [MMLU collision census](https://github.com/elisaul77/lmeval-mcq-collision-census/tree/fdc60cea27d70f09cec93d6aa59d1965bc64d0e8) | 受影响题号、学科规模和旧版文件指纹 | 计算两模型分差上界、先查顺序和有条件的停止点 |
| [RD-Agent](https://github.com/microsoft/RD-Agent/blob/484776c211e4fbbeef03e0ec00d6bbee7362a4f4/rdagent/scenarios/finetune/proposal/trace.py#L49-L80) | FTTrace 中选中的父实验、配置、数据脚本和验证摘要 | 可选的进程内适配器。没有运行完整 FT-Agent、OpenCompass 或训练任务 |
| [TRL](https://github.com/huggingface/trl/pull/8944) | 奖励计算补丁影响特定分支的设计案例与 `trainer_state.json` | 可声明代码和条件；`ask --context` 可读取本地 `log_history` 与 W&B 步数对齐。不自动执行训练 |
| [W&B MCP](https://github.com/wandb/wandb-mcp-server/tree/e841b7e23f7553da26126095418fa35b6a0ac628)、[autoresearch](https://github.com/karpathy/autoresearch/tree/228791fb499afffb54b46200aca536f79142f117) | 历史导出与 `results.tsv` 保留记录 | 通过 [context.py](../labpilot/context.py) 只读解析为设计线索，核查采样/截断/异常决策；不连接云端或启动训练 |
| [EvoScientist](https://github.com/EvoScientist/EvoScientist/tree/e1084efe7263749196559b338649199b6eb7f728)、[CORAL](https://github.com/Human-Agent-Society/CORAL/tree/0123dfb939b35228cf2c1fde224cd0561e727408) | 经验冲突与跨 Agent 并行尝试 | 通过 [context.py](../labpilot/context.py) 只读提取 `contradicts`/`supersedes` 边与同父相反分支；不调度多智能体 |

## LabPilot 自己实现的判断

1. [证据解析](../labpilot/evidence.py) 和 [历史版本](../labpilot/memory.py) 记录配对、缺失、声明条件与来源。保留原始判据，避免后续重新定义成功。
2. [差异分析](../labpilot/changes.py) 将观测和汇总方式分开改变。旧、新材料与旧、新规则组合为四个结果。文件变动、所选字段变动和分支适用性分别报告。
3. [判定和界限](../labpilot/analysis.py) 计算不完整配对的保守区间、线性混合权重临界点、逐组留一和改变判定所需的最少单侧分数翻转次数。[特定评分案例](../labpilot/impact.py) 进一步利用变化方向限制，给出有条件的停止点。
4. [下一步](../labpilot/planning.py) 按已有证据建议补材料、复核评分、比较真实输入或寻找训练中间量。策略是透明规则。最终解释与执行由宿主 Agent 和研究者决定。
5. [研究交接](../labpilot/desk.py) 将一项主张与若干[实际文件中的位置](../labpilot/sources.py)绑定。对比完整文件、选中字段、原文上下文和目录绑定，只有引用受影响的问题才暂停沿用。[讨论日志适配器](../labpilot/debate.py) 复用逐行指纹、配对和四格计数，保留原始投票与另一种评分口径。
6. [开放研究流程](../labpilot/inquiry.py) 与 [预测排序](../labpilot/design.py) 管理竞争假设、二元阈值或三态不确定区间、原子化修订历史与跨研究记忆检索，并通过 [配对读数](../labpilot/paired.py) 附带百分点净差和精确双侧 McNemar p 值。详见 [研究流程](research.md) 与 [设计参考](design.md)。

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
