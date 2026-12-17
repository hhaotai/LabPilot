# LabPilot 借鉴了什么，怎样接进现有工作

[首页](../README.md) · [研究流程](research.md) · [软件架构](architecture.md) · [归属与授权](../THIRD_PARTY.md)

**想保留现有工具时，从你已经有的研究材料开始。** 例如把 EvoScientist 提醒的反例写进下一次实验的边界条件，或者把 RD-Agent 找到的已有对照放进研究方案。无需先部署一整套系统。

下面的 `python -m labpilot` 命令都从源码仓库根目录运行。安装包用户可以直接给 Agent 自己的真实路径。[五种最小样例](../examples/bridges/README.md)仅用于演示格式，成绩和情境均为构造。命令不启动训练、不连接云账户。`--context` 只读指定材料，返回设计线索，不会自动把它们登记为实验证据。

## 从设计到实现

| 科研工作 | 上游做法 | LabPilot 在这个环节补什么 |
|---|---|---|
| 找问题 | [ARIS 实验规划](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/cc50a8d9471dc39dbda1c6487ffcb65deeda3e96/skills/experiment-plan/SKILL.md)从主张倒推证据和先后顺序 | 给出会否决主张的竞争预测，检查哪些实验能让人改主意 |
| 准备实验 | [RD-Agent](https://github.com/microsoft/RD-Agent)参考父实验和同级修改 | 查有没有能分开两项修改的已有对照，拒绝拿不同条件补格 |
| 积累经验 | [EvoScientist](https://arxiv.org/abs/2603.08127)从成组经验提出可复用做法 | 保留不适用的范围和重开条件，遇到矛盾时回查来源 |
| 并行探索 | [CORAL](https://arxiv.org/abs/2604.01658)共享尝试、父版本和研究笔记 | 让审阅者先独立找替代解释，再看同一起点上结果相反的分支 |
| 真实材料 | [autoresearch](https://github.com/karpathy/autoresearch)、[TRL](https://github.com/huggingface/trl)、[W&B MCP](https://github.com/wandb/wandb-mcp-server)保存不同粒度的执行证据 | 先核实保留理由、有效步数、采样和缺口，避免据此过度解释 |
| 可复核评测 | [lm-eval](https://github.com/EleutherAI/lm-evaluation-harness)、[BEIR](https://github.com/beir-cellar/beir)提供逐条记录或固定检索任务 | 固定同一批回答或查询，设计会暴露错误决策的对照 |

研究设计还借鉴了 [Platt 的 Strong Inference](https://doi.org/10.1126/science.146.3642.347) 对竞争假设和关键实验的讨论。LabPilot 自行实现[结果分支与排序](../labpilot/design.py)、[来源和修订](../labpilot/inquiry.py)、[逐项配对](../labpilot/paired.py)与[上下文读取](../labpilot/context.py)。排序规则是启发式方法，不能替代研究者对机制、噪声和实验可行性的判断。

## ARIS

**从检索到论文。** 参考 ARIS 的 [novelty-check](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/cc50a8d9471dc39dbda1c6487ffcb65deeda3e96/skills/novelty-check/SKILL.md) 和 [paper-claim-audit](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/cc50a8d9471dc39dbda1c6487ffcb65deeda3e96/skills/paper-claim-audit/SKILL.md)，先寻找足以否定新颖性的近邻工作，再检查主张的依据。LabPilot 自行实现[缺失组合搜索](../labpilot/discovery.py)、[带运行收据的证据](../labpilot/execution.py)及[稿件绑定与复核](../labpilot/manuscript.py)。这些命令只需 Python 标准库。可从[公开草稿](../examples/fourth-cell/manuscript/paper.md)的数字直接回到原始观测。

**直接调用上游工具，另有设计借鉴。** [Research Wiki](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/cc50a8d9471dc39dbda1c6487ffcb65deeda3e96/tools/research_wiki.py#L1586-L1659) 负责团队可读的实验页、结论页和支持关系。LabPilot [导出指定修订并回读相关反证](../labpilot/aris.py)。

```bash
labpilot aris study.json --aris-root /path/to/trusted/ARIS --wiki research-wiki
labpilot review study.json --wiki research-wiki
```

用于已经 `record` 的逐题对比 `study.json`。第一条命令会执行你选定的本地 ARIS 工具。仅使用可信代码。[安装与回读说明](clients.md#aris)。新的开放研究问题用 `plan.json` 保存，不会自动同步到外部 Wiki。

## RD-Agent

**进程内 Python 接口。** 在 [FT-Agent 选择父实验之后](https://github.com/microsoft/RD-Agent/blob/484776c211e4fbbeef03e0ec00d6bbee7362a4f4/rdagent/scenarios/finetune/proposal/proposal.py#L65-L122) 调用 [proposal_context](../labpilot/rdagent.py)，使用 [FTTrace](https://github.com/microsoft/RD-Agent/blob/484776c211e4fbbeef03e0ec00d6bbee7362a4f4/rdagent/scenarios/finetune/proposal/trace.py#L49-L80) 的配置、数据脚本和验证摘要。调用方需提供模型、种子、数据版本和评测协议等真实运行条件。

```bash
python -m labpilot controls examples/controls/ledger.json
```

不用安装 RD-Agent 也能先看同一个规划器。构造样例里，数据和训练配置都变化后得分从 70 到 74，其中「新数据、原配置」已有 75 分。「原数据、新配置」缺少匹配记录。先查这个组合才能比较两种配置下更换数据的效果。[接入代码和边界](architecture.md#rd-agent) · [相关研究 FT-Dojo](https://arxiv.org/abs/2603.01712)。不反序列化外来工作区、不提交训练任务。

## EvoScientist

**读取已有记忆搜索结果。** 用上游 [search_observations](https://github.com/EvoScientist/EvoScientist/blob/e1084efe7263749196559b338649199b6eb7f728/EvoScientist/memory/observations/tools.py#L243-L273) 检索相关做法，将返回的 JSON 对象保存为本地文件。保留 `results[]`、`observation_id` 和 `related_observations`。

```bash
python -m labpilot ask "之前的数据划分还能用吗？" --context examples/bridges/memory.json
```

样例含一条 `contradicts` 和一条 `supersedes`。后者从新观察指向被替代的旧观察。用上游 `read_memory` 回读两端，核对失效条件，把最危险的情形加入下一次研究。检索结果可能不完整，未返回矛盾并不保证没有反例。

借鉴[从重复经验提议更新技能](https://github.com/EvoScientist/EvoScientist/blob/e1084efe7263749196559b338649199b6eb7f728/EvoScientist/memory/agents/autoskills.py#L33-L53)的做法，LabPilot 用 `conclude` 保存经验、限制与重开条件，`ask --memory` 在新问题下检索并重新核查。它不会改写 EvoMemory，也不会自行安装技能。

## CORAL

**读取一个岛的尝试，另可独立审阅设计。** 上游把 [Attempt](https://github.com/Human-Agent-Society/CORAL/blob/0123dfb939b35228cf2c1fde224cd0561e727408/coral/types.py#L151-L214) 写入 [attempts 目录](https://github.com/Human-Agent-Society/CORAL/blob/0123dfb939b35228cf2c1fde224cd0561e727408/coral/hub/attempts.py#L15-L70)。单岛通常位于 `.coral/public/attempts`，多岛指定 `.coral/islands/<id>/attempts`。

```bash
python -m labpilot ask "两个分支值得合并吗？" --context examples/bridges/attempts --json
```

构造样例中，父版本 `a11ce00` 的分数为 0.71。两个子版本分别是 0.67 和 0.75。另一个 0.99 的尝试属于调参，未纳入这次比较。保留正式且有有限分数的 baseline、improved、regressed、reverted 记录。忽略归档、待评分、失败、超时、调参和评分器故障。存在父共享状态时需对应。上下两侧仅指分数大小，指标方向、执行条件和独立性另查。

可以先用 `plan DIR --blind reviewer.md` 生成独立审阅请求。它只导出设计，不含结构化成绩和作者预测。审阅者仍需检查自由文本。LabPilot 不会自动调度 CORAL、合并分支或创建会话。

## 训练与追踪

### autoresearch

```bash
python -m labpilot ask "最好的修改为什么没有留下？" --context examples/bridges/results.tsv
```

读取 [program.md 的五列约定](https://github.com/karpathy/autoresearch/blob/228791fb499afffb54b46200aca536f79142f117/program.md#L61-L84)。样例里，崩溃的零值被排除。第 4 行 val_bpb 比第 2 行更低却被丢弃，先查显存限制和回退情况。比较只按表中顺序与上一次保留项进行，不会假定存在真实 Git 父子关系或执行训练循环。

### TRL 和 W&B MCP

```bash
python -m labpilot ask "两处验证损失能对应上吗？" --context examples/bridges/trainer_state.json --context examples/bridges/history.json --metric eval_loss --json
```

两种文件也能单独传入。[TRL 的 Trainer 状态读取方式](https://github.com/huggingface/trl/blob/004364b442310a72c015c1ed447838b98155737b/tests/invariant/test_invariant.py#L105-L135)使用 `log_history`。[W&B MCP 历史导出](https://github.com/wandb/wandb-mcp-server/blob/e841b7e23f7553da26126095418fa35b6a0ac628/src/wandb_mcp_server/mcp_tools/run_history.py#L595-L655)请保留整个 JSON 对象，包括 `run_id`、`rows` 和覆盖字段。通过你已有的 W&B 客户端一起请求目标指标和 `train/global_step`。

示例中 Trainer 有 100、200、300 三个训练步，W&B 只返回 100 和 300。不能把事件序号 `_step` 当成训练步。第 300 步的两个验证读数分别为 0.52 和 0.53，需核对精度和聚合窗口。重复训练步不强行配对。`eval_loss` 在 W&B 中可对应 `eval/loss`，`loss` 可对应 `train/loss`，优先使用同名键。

此处只对用户指定的、假定来自同一运行的材料做局部比较，无法自动证明运行身份。采样、截断、缺失标志或异常值会限制结论。不会登录 W&B 或运行 TRL。指标曲线无法替代逐样本证据或 GRPO 组内奖励记录。

## 评测与公开数据

- [EleutherAI lm-evaluation-harness](https://github.com/EleutherAI/lm-evaluation-harness/blob/9da15d3c8b63e9558c30623c84eded26d27d6fb2/lm_eval/evaluator.py#L636-L667) 提供逐题回答、指纹和过滤器。支持 samples JSONL 以及限定的 GSM8K 自一致性重评。查看[适用条件](methods.md)。
- [MMLU 选项碰撞调查](https://github.com/elisaul77/lmeval-mcq-collision-census/tree/fdc60cea27d70f09cec93d6aa59d1965bc64d0e8)提供题号和分组规模。[影响上界](../labpilot/impact.py)用于确定优先复核的旧回答，不能写成实测改分。
- [BEIR](https://github.com/beir-cellar/beir) 和 [SciDocs](https://github.com/allenai/scidocs)提供标题、候选文献和引用标注。[LabPilot 的实验](../examples/scidocs/README.md)使用 SQLite FTS5 的 BM25，比较原查询、首篇扩词和等量错配扩词。
- [DebateLedger](../examples/rounds/NOTICE.md) 和 [SWE-bench Verified](../examples/verified/README.md)分别用于讨论轨迹回放和分组权重敏感性分析。许可和再分发范围不同，见[第三方说明](../THIRD_PARTY.md)。

## 想接自己的系统

无需新写客户端。对于已有统计，让宿主把可核对的指标位置写进 `read.path` 和 `read.pointer`。对于主张或边界判断，可以用 `observe` 绑定材料中的唯一原文和解释理由。需要自定义设计线索时，参考[上下文适配器](../labpilot/context.py)中的 `leads`。只提取回答问题必需的字段，把推测和观察分开。不要从未受信任的工作区加载可执行代码或反序列化对象。
