# 让 Agent 核对一条正在写的科研结论

例如，论文里写了 124 题。实验表有好几个叫 `n` 的字段。上周的结果来自哪一个字段？今天更新了另一行，还能引用这句话吗？

`labpilot desk` 把问题、解释和证据位置放进一份本地声明。它按指定位置回读，不扫描整个磁盘，不导入实验代码。核对结果只表示选中的材料是否匹配。数值一致无法证明实验公正、采样独立或解释正确。

## 只核对一个数字

不需要写声明。用原句中一段唯一的上下文，把要查的数字换成 `{number}`，再指定结果字段。假设在源代码仓库根目录，可以直接查这条公开记录。

```bash
python -m labpilot cite examples/debate/notes.md examples/debate/results.json --number "共有 {number} 题起始选项逐槽相同" --pointer /on/endpoints/r3_alpha/aligned/n
```

默认只读。文稿和日志可以来自不同目录。根据原文的舍入精度设置 `--atol`，默认要求数值相等。加 `--save-to .labpilot/citation` 后，仅在两数相符时创建新目录，保存 `desk.json`、本机 `roots.json`、`baseline.json` 和 `review.md`。保存的判断只涵盖这一处数值核对。进入新目录后可用以下命令复核。

```bash
labpilot desk desk.json --roots roots.json --against baseline.json
```

## 下一次会话

下面用一组构造数据展示保存引用后的行为。在空目录里准备两个 UTF-8 文件。使用便携版 Skill 时，可把下文的 `labpilot` 替换成[对应客户端的 Python 启动命令](clients.md#下载后就能问)。

**paper.tex**

```tex
结果
验证集准确率为 82.5\%。
```

**results.json**

```json
{
  "val": {
    "accuracy": 82.5
  },
  "note": "run A"
}
```

让 Agent 先确认两边的单位都是百分数，再保存匹配的引用。

```bash
labpilot cite paper.tex results.json --number "验证集准确率为 {number}" --pointer /val/accuracy --save-to records
```

另一次会话可以直接问「接着检查 records 里的引用，论文里的数字还对吗？」。对应的只读命令如下。

```bash
labpilot desk records/desk.json --roots records/roots.json --against records/baseline.json
```

| 后来发生了什么 | 结果 | 如何处理 |
|---|---|---|
| 文件没有变化 | `stable` | 原数字和来源都还在 |
| 只把 `note` 改为 `run A reviewed` | `moved` | 提示来源文件有更新。核对备注含义后可保留原引用 |
| 把 `accuracy` 改为 81.3 | `conflict` | 文稿第 2 行仍为 82.5，日志第 3 行为 81.3。旧解读暂停引用，退出码为 2 |

这组演示只绑定了一项指标。若重复实验前样本范围、指标定义或分母也可能改变，请把相关条件加入[声明](#怎么选择证据)。

## 用已有的研究问题接手

在源码目录直接运行。例子中的[文稿](../examples/debate/notes.md)、[汇总](../examples/debate/results.json)和[声明](../examples/debate/desk.json)都已提供。

```bash
python -m labpilot desk examples/debate/desk.json --only starting-point
```

结果包含文稿数字及文件中的位置。选择 `--json` 可获得完整来源、指纹、行号和核对结果。需要看真实原始记录时，按[复算说明](../examples/debate/README.md#从公开记录复算)运行一次下载。

## 在实验目录外接手研究

可以让 Codex 读取原文后代写下面的两个小文件。只把有意义的研究决策纳入交接。数据根目录由使用者控制，默认只绑定声明所在的目录。

```text
workspace/
  paper/notes.md
  logs/results.json
  handoff/
    roots.json
    desk.json
```

下面沿用公开例子的文件内容，将 `notes.md` 放入 `paper/`，`results.json` 放入 `logs/`。创建本机的 `handoff/roots.json`，路径相对于它所在的目录。

```json
{
  "paper": "../paper",
  "logs": "../logs"
}
```

在 `handoff/desk.json` 绑定一条判断。声明里的来源只能引用允许目录以内的相对路径。问题和解释由人或 Agent 给出。

```json
{
  "id": "paper-review",
  "title": "讨论实验交接",
  "sources": {
    "draft": {
      "root": "paper",
      "path": "notes.md",
      "label": "文稿分母",
      "number": "开启思考时，共有 {number} 题起始选项逐槽相同"
    },
    "logged": {
      "root": "logs",
      "path": "results.json",
      "label": "复算分母",
      "pointer": "/on/endpoints/r3_alpha/aligned/n"
    }
  },
  "claims": [{
    "id": "denominator",
    "kind": "replication",
    "question": "可比较的分母是否还与汇总一致？",
    "finding": "保留双方正误不同的题。",
    "limit": "起始选项不能代表完整初稿。",
    "next": "引用原始记录，核对两边的代理槽位。",
    "refs": ["draft", "logged"],
    "checks": [{"left": "draft", "right": "logged"}]
  }]
}
```

在 `handoff/` 中执行以下命令。首先核对原文，再决定是否保存该判断。生成文件使用新名字。

```bash
labpilot desk desk.json --roots roots.json
labpilot desk desk.json --roots roots.json --pin baseline.json --brief review.md
labpilot desk desk.json --roots roots.json --against baseline.json --only denominator
```

假如文件有变化，回到原文核对原因。确有理由接受新口径时，更新声明，生成新的记录并保留原版本。

```bash
labpilot desk desk.json --roots roots.json --against baseline.json --pin revised.json --because "核对新增记录，保留各组完整分母"
```

`--against` 指定历史版本，新记录包含父版本指纹和修订理由。缺失或冲突的依据不能存档。`--pin` 单独使用会开始一份独立快照。只要明确要固定哪个版本，就能从任一会话重新核对它。改变绑定的机器或目录也需要复核。

## 怎么选择证据

每个来源给出 `label`、`path` 和一个选择方式。省略 `--roots` 时根目录名称为 `project`。同一文件可以引用多个不同位置。

| 选择方式 | 用途 | 发生变化时 |
|---|---|---|
| `"pointer": "/runs/0/accuracy"` | 精确定位 JSON 标量，遵循 JSON Pointer 的 `~0` 和 `~1` 转义 | 值变则复核。相同字段只挪行时更新引用位置。拒绝重复键、空值、对象和数组 |
| `"number": "本批包含 {number} 题"` | 在 Markdown、LaTeX 等 UTF-8 文件中提取唯一数字。前后文按字面匹配，支持千分位、负号和小数 | 所在行变化会触发复核，即使数字未变也提示检查上下文。不会自动换算百分比单位 |
| `"quote": "预先指定的主比较"` | 定位唯一文字片段，并记录整行摘要 | 所在行内容变更需复核，消失或重复则材料不全 |
| `"sha256": true` | 用文件指纹与运行清单中登记的指纹核对 | 文件任一字节变化都影响该引用 |
| `"exists": true` | 跟踪已知路径上的文件是否出现，允许初始状态为缺失 | 仅判断存在性。出现后复核内容和来源，仍不能据此报分 |

`checks` 对应的来源必须出现在该问题的 `refs` 中。数值默认相等才通过。文稿按两位小数四舍五入时可按具体情况使用 `{"left":"draft","right":"logged","atol":0.005}`，这里的容差和原值单位相同。未声明单位转换、同名指标语义和采样范围需要人工核对。文本引文用于追踪上下文，不能直接作数字比对。

`kind` 区分数字核对 `reconciliation`、观察关联 `observation`、方案 `plan`、等待材料 `pending`、外部复核 `replication` 和实测记录 `measurement`。例如一项计划或尚未判分的任务即使引用完全稳定，也没有变成实测。终端单列等待中的问题。

## 读懂复核结果

| 状态 | 应该怎么处理 |
|---|---|
| `unbound` | 首次读取，没有历史比较。核对解释后再存档 |
| `stable` | 已选证据和问题与快照一致 |
| `moved` | 来源文件变化，已选字段或行保持原样。检查附近是否有影响含义的更改 |
| `changed` | 字段、原文行、目录、研究主张或引用清单变化。暂缓引用 |
| `conflict` | 两处证据不一致，先回到两个具体位置找原因 |
| `unavailable` | 证据缺失、路径越界、材料不符合格式或定位歧义 |

后三种状态将 `finding` 置空，保留其他独立问题。发现移除的问题也会提示。退出码 2 表示需复核或命令错误，退出码 0 仅表示本次检查没有阻断项。`--only` 只检查所选问题，不能当作全局结论。

## 接到 Codex 和 Claude Code

安装 `labpilot-research[mcp]` 后在交接目录执行。宿主只读，快照由显式 CLI 命令保存。

```bash
labpilot install-skill .
labpilot desk desk.json --roots roots.json --against baseline.json --connect codex
```

Claude Code 用 `labpilot install-skill . --client claude` 和 `--connect claude`。已有配置时加 `--preview` 查看需要并入的片段。使用 `--project` 指定另一个已有目录。新开受信任的项目会话后尝试以下问题。

> 用 $labpilot 接手这项研究。哪一条结果需要改？告诉我原文和实验文件的行号。没有判分的任务只说缺什么。

- `labpilot_questions()` 列出已绑定的问题、依据状态、等待项和核对数。
- `labpilot_claim(claim_id)` 只回读这个问题需要的文件，返回解读、限制、行动建议和引用信息。
- 没有提供任意文件路径、命令执行、写入、训练或下载工具。声明和目录在启动时绑定。修改声明、目录映射或快照后需重启服务并确认绑定版本。更新普通证据文件不需要重启。

引用、摘要、原句片段、数值和路径可能包含未公开材料，接入前检查声明与目录映射。宿主会收到选定内容，遵守团队的模型数据政策。快照指纹能帮助检测意外变动，不提供作者身份验证。单个文件上限为 32 MiB，适合记录与汇总。大型 JSONL 建议先在原地使用对应的流式分析命令生成小型报告。不要将真实交接目录、客户端配置或研究快照提交到公开仓库。
