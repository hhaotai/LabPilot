# 从研究问题回到证据

## 1. 数据与主张

首版数值主张为 **A − B 严格大于预先声明的门槛**。分数是高分更优的二元成功率，门槛以百分点计。自由文本研究问题由人和宿主 Agent 确认，程序并不自动判断自然语言和公式是否等价。

最少可用输入为两份 UTF-8 CSV。下面是其中一份的示意。

```csv
id,group,resolved
issue-001,core,1
issue-002,cli,0
```

JSONL 也接受每行一个有同名字段的对象。`group` 缺省为同一组。ID 在各自文件内必须唯一，跨组重号时先加任务前缀。可另提供 `doc_hash`、`target_hash`、`prompt_hash`、`response_hash`。缺少指纹时只能依赖用户给出的稳定 ID，无法判断两次题面或回答是否真的相同。

完整示例见 [study.json](../examples/verified/study.json)。所有输入路径相对该文件。对每一项研究使用稳定、独立的 `id`。

```bash
labpilot record study.json
labpilot review study.json --weight macro --margin-pp 0.5 --brief handoff.md
labpilot inspect study.json --group core --all
labpilot history study.json
labpilot recall study.json --against first --json
```

- `record` 保存声明、逐项 ID 和分数、来源行号、可取得的指纹、判据、建议以及采集时 Git HEAD（若可用）。不把原始回答全文写入快照。Git HEAD 只能帮助定位工作区，不能证明产物由该提交生成。
- `review` 重读当前材料，有记录时默认与最初版本比较。没有记录时只描述当前数据。临时参数不改原声明。`--against latest` 和至少八位的唯一指纹前缀可切换参照。`--fresh` 用于独立阅读当下文件。
- 如需另存一个研究版本，先修订研究声明或数据，复核后运行 `labpilot record study.json --because "说明这次调整及其发生时间"`。旧版本保留。使用 `measure.replay` 的版本也可以另存。`--brief` 仅创建新 Markdown 文件。
- 快照位于研究声明同目录的 `.labpilot/<id>/`。文件名包含内容摘要，记录串联父指纹。它帮助发现意外修改，无法防范有写权限的人重写整条历史。不要把快照当作防篡改的预注册服务。原始日志请另行保全。

## 2. 复用 lm-eval 逐题证据

使用一次评测保存的同任务逐题日志，通常由 `--log_samples` 生成。下列参数只有在真实运行对应此任务、版本、指标和过滤器时才适用。

```bash
labpilot init old/samples.jsonl new/samples.jsonl --format lm-eval --metric exact_match --filter maj@64 --task gsm8k_cot_self_consistency --task-version 2.0
```

每份文件按 `filter` 选行，再用 `doc_id` 配对，要求题目与目标指纹相符。提示词指纹独立比较。`arguments` 和 `resps` 有值时计算规范 JSON 的 SHA-256。每个研究绑定一个任务及版本，二者通常需要从运行配置补充。若日志显式提供了对应字段则核对。缺失时不会从文件名猜测。提示词指纹仅代表上游所记的字符串，不保证输入 token、采样过程或环境相同。

`labpilot review study.json --merge-commas` 仅适用于 GSM8K self-consistency 的 maj@8 或 maj@64。它先用固定的抽取、投票和 exact_match 逻辑重现每条原始获胜值、目标指纹和记录分数。任一项不符就停止。重评仅把去掉数字内逗号的步骤提前到计票前，解析失败票及平票先后顺序保留。这是一个有意限制范围的策略对照，没有替代官方评测。若研究问题涉及格式遵从，先确定新规则是否合适。

## 3. 给变更声明作用范围

在研究目录下，初始化时可直接指定已存在的文件。以下只是格式示意。所有路径都以运行命令的目录为起点，写入声明时会换算成相对路径。

```bash
labpilot init runs/a.csv runs/b.csv --metric resolved --watch scorer=eval/score.py --watch data=splits/validation.ids --hypothesis "新策略减少了无效输出" --alternative "评分器比之前宽松" --falsifier "用原评分规则重评后，差距消失"
```

将以下字段加入研究声明后再保存初始记录。相关文件必须存在。JSON Pointer 用于选取 JSON 中的有效配置。不要仅凭参数默认值推断历史运行的真实分支。

```json
{
  "watch": [
    {"role": "scorer", "path": "eval/score.py"},
    {"role": "input", "path": "run.json", "pointer": "/tokenizer/revision"},
    {"role": "data", "path": "splits/validation.ids"},
    {
      "role": "training",
      "path": "training/normalize_then_sum.py",
      "when": {
        "path": "run.json",
        "pointer": "/reward_aggregation",
        "equals": "normalize_then_sum"
      }
    },
    {"role": "environment", "path": "requirements.lock"}
  ]
}
```

`when` 应只用于整份文件都受该条件约束的情况。不要给一个包含多条路径的完整 trainer 文件套上单分支条件。出现未知依赖时，保守地核查原代码。工具不会自动定位所有调用路径。

| 变化 | 最先核实的证据 | 暂时不能推出 |
|---|---|---|
| 原始数据没变，调整权重或门槛 | 原观测在新规则下的分差 | 模型能力发生变化 |
| 配置文件字节变化，所选字段没变 | 哪些字段在本次范围内 | 整个环境无差异 |
| 声明未启用的分支文件变了 | 当时、当前的有效配置和执行路径 | 所有历史结果都要重跑 |
| 评分代码变了 | 同批回答、标准答案、两版评分差异 | 答案本身变化 |
| 输入、模型或 token 变化 | 两侧的实际输入、参数、生成过程 | 仅重评旧回答可以回答新问题 |
| 训练逻辑变了 | 实际路径、局部中间量与独立对照 | 最终训练效果已经变化 |

## 4. 算法与限制

- 按样本等权时，分差为 `100 × Σ(aᵢ − bᵢ) / N`。按组等权时，先分别计算组内分差，再对各组取算术平均。程序在作决定前使用有理数。显示数字经过舍入。
- 旧观测和当前观测分别按旧、新**汇总规则**计算，形成四个结果。评分器重评改变的是逐项观测。若任务、数据或比较对象也变了，这张表仅描述两批记录，不能分解因果效应。
- 沿两种权重的线性混合，`d(t) = (1−t)d_micro + t d_macro`。判定不同时报告触及门槛的位置。逐组留一用于说明哪个组足以改变判定。单侧分数翻转距离按每次 0/1 变化能改变的分差从大到小累加。两者都是敏感性诊断。
- 某个 ID 只有一侧有记录时，另一侧允许 0 或 1，按可见并集计算分差上下界。已知总量大于并集大小时，不把局部结果用作全量结论。未声明总量时两边都缺失的 ID 不可见。总数相等也不证明样本集合正确。重复 ID、目标冲突、超出预期数量等情况会阻止有效比较。
- `supported` 表示下界严格超过门槛，`not_met` 表示上界不超过门槛，`undecided` 表示仍有缺口。后两者都不能自动改写成“B 更好”。退出码 2 表示输入错误、证据阻断或操作未完成，不代表实验失败。读取 `--json` 中的 `observed.status` 与 `plan.transfer` 分别了解数值判定和适用性。
- 只覆盖当前样本。未估计跨任务抽样误差、跨种子方差或统计显著性。涉及群体推广时可参考 [Adding Error Bars to Evals](https://arxiv.org/abs/2411.00640)，另行制定统计计划。
