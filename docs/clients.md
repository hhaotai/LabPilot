# 把 LabPilot 装到研究项目里

先用项目级 Skill。它包含可读的 Python 代码、练习稿和公开样例。需要 Python 3.10+，离线复核无需模型密钥或 GPU。你使用的 Codex 或 Claude Code 仍按自己的账户和配置运行。

## 下载后就能问

| 客户端 | 下载 | 解压到项目根目录后应看到 | 在新会话输入 |
|---|---|---|---|
| Codex | [Codex ZIP](https://github.com/hhaotai/LabPilot/releases/download/v0.5.0/labpilot-codex-0.5.0.zip) | `.agents/skills/labpilot/SKILL.md` | `用 $labpilot 帮我判断检索带来的提升是否只因为输入变长。先别训练。` |
| Claude Code | [Claude Code ZIP](https://github.com/hhaotai/LabPilot/releases/download/v0.5.0/labpilot-claude-0.5.0.zip) | `.claude/skills/labpilot/SKILL.md` | `/labpilot 我加了长期记忆，先帮我设计一个能推翻直觉的对照。` |

如果解压工具多套了一层文件夹，把里面的隐藏目录移到项目根目录。已有同名 Skill 时先比较版本，保留自己的改动。只在信任的项目使用。解压不会注册全局服务、修改现有 MCP 配置或启动训练。移除时只需删除自己安装的 `skills/labpilot` 子目录，已保存的研究资料独立保留。

没有看到技能？从项目根目录运行对应命令。Windows 可以把 `python` 换成实际的解释器路径。

```bash
python -I -X utf8 .agents/skills/labpilot/scripts/run.py --help
```

Claude Code 把路径开头的 `.agents` 换成 `.claude`。以下示例里的 `labpilot` 均可用上面的 Python 启动方式替代。只读 MCP 需要额外安装依赖。

需要一个离线例子时，把 `--help` 换成 `demo paper --save-to artifacts/example`。打开 `artifacts/example/manuscript/paper.md` 可直接查看数字、逐项证据和运行收据。这个入口只回读归档，不执行实验代码。`demo panel` 回看两位评审的实际合作，`demo rounds` 核对[多轮讨论练习稿](../examples/rounds/draft.md)。

## 让 Agent 代装

把下面这段话发给已打开项目的 Codex 或 Claude Code。

```text
请在当前项目安装 https://github.com/hhaotai/LabPilot 的 v0.5.0 项目级 Skill。
选用与你匹配的发布包，保留已有文件，不改全局设置。
用包内脚本查看可用命令，确认安装成功。接下来直接讨论我的课题，先不要运行实验。
```

已有 [uv](https://docs.astral.sh/uv/) 和 Git 时，也能从研究项目根目录选择一条命令。首次安装需要联网，后续分析可以离线。命令默认保留内容不同的同名文件；升级已有 Skill 时追加 `--upgrade`（仅更新 LabPilot 托管文件，不改动你自建的文件）。

**Codex**

```bash
uvx --from git+https://github.com/hhaotai/LabPilot@v0.5.0 labpilot install-skill --portable
```

**Claude Code**

```bash
uvx --from git+https://github.com/hhaotai/LabPilot@v0.5.0 labpilot install-skill --portable --client claude
```

## 换成自己的数据

把文件名换成你的实际路径。在第一次核对中，Agent 用自己的工具确定指标、单位、分母和实验条件，LabPilot 复核指定位置。需要下一次继续时再保存引用。

> 用 $labpilot 看一下 paper.tex 里这条准确率能否从 results.json 得到。列出原句、字段、行号和分母。先不要改文稿或重跑。

> 用 $labpilot 对比 A.csv 和 B.csv。哪些题只在一边答对？按任务组等权后结论会变吗？先确认两份结果能按题号配对。

> 用 $labpilot 复核上次保存的结论。哪些引用还可以用？哪一处日志的变化会改变决定？

[单个文稿数字](desk.md#只核对一个数字) · [三轮日志格式](../examples/rounds/README.md#使用自己的记录) · [评分与配对条件](methods.md)

## 让两个会话接手同一个研究问题

如果你正在使用 [研究流程](research.md)（`ask` / `plan` / `next` / `observe` / `conclude`），并且希望另一个 Codex 或 Claude Code 会话以**只读方式**随时查看当前研究状态、预演不同结果，可为已锁定方案的研究目录生成 MCP 配置：

```bash
python -m pip install "labpilot-research[mcp] @ git+https://github.com/hhaotai/LabPilot.git@v0.5.0"
labpilot demo research --save-to artifacts/studies/search
labpilot next artifacts/studies/search --connect codex --project .
```

Claude Code 将 `--connect codex` 改为 `--connect claude`；如果项目根目录已有 `.codex/config.toml` 或 `.mcp.json`，追加 `--preview` 查看待合并片段，LabPilot 不会覆盖已有配置。

该服务注册名为 `labpilot_inquiry`。三个只读工具都绑定到启动时的方案，不接受任意路径，也不执行写入。

| 工具 | 返回 |
|---|---|
| `labpilot_inquiry` | 重新核对已绑定证据，返回问题、竞争解释、评审预测和分歧、门槛状态、最近 8 条记录与下一步建议 |
| `labpilot_what_if(experiment, outcome)` | 预演已就绪实验或替换一项实测结果，列出需撤回的后续观察。配对表还会计算最少相差多少个评分。全程不写回 |
| `labpilot_paper_status` | 复核必做实验、门槛、结论与已读引用，列出生成初稿前缺少的条件 |

联网检索、运行脚本、启动适配器和生成论文均使用宿主授权的本地命令。查看[从选题到初稿的操作和边界](workflow.md)。

独立评审阶段只给对方[对应的任务包](research.md#双人评审)。本服务会显示原方案及其预测，适合主持者接手和结果复核。

如果该目录之后通过 `plan --lock --because` 修订了方案版本，服务会提示重新连接，避免旧会话误读已变更的方案。

## 需要跨会话查询时接入 MCP

在已激活的虚拟环境里安装可选的 MCP 支持。以下示例用一个新目录承载跨文件研究交接快照（`desk`），不修改项目根目录的客户端设置。

```bash
python -m pip install "labpilot-research[mcp] @ git+https://github.com/hhaotai/LabPilot.git@v0.5.0"
labpilot demo rounds --save-to artifacts/rounds
labpilot install-skill artifacts/rounds
labpilot desk artifacts/rounds/desk.json --roots artifacts/rounds/roots.json --against artifacts/rounds/baseline.json --connect codex
```

Claude Code 在第三行末尾加 `--client claude`，第四行末尾换为 `--connect claude`。在受信任的客户端中打开 `artifacts/rounds`。先调用 `labpilot_questions`，再用 `labpilot_claim` 查询选定的问题。

| 问题 ID | 研究者想知道什么 | 复核时看什么 |
|---|---|---|
| `third-round` | 第三轮是否值得？ | 相邻轮次、留一组后方向、同题相反结果 |
| `early-stop` | 第二轮三票相同就停，会损失什么？ | 分组变化、避免改错和错失纠正的具体行 |
| `transfer` | 换模型或任务，还能沿用判断吗？ | 同题重叠、覆盖缺口与缺失题号 |

每次查询都重读绑定证据。若某项引用发生冲突，先查原始记录再改写。演示数据和真实资料应分开绑定。`roots.json` 和连接配置含机器路径，保留在本地。客户端能看到返回的证据，请按项目的数据共享规则选取引用。

## 其他工作流

| 场景 | 入口 | 写入的位置 |
|---|---|---|
| 想先看看结果 | 在源码目录运行 `python -m labpilot demo` | 默认使用临时目录，指定 `--save-to` 后保留文件 |
| 希望 Codex 知道何时调用 | 直接在 Codex 中打开仓库，或给自己的项目安装 Skill | 项目内 `.agents/skills/labpilot/` |
| 希望 Claude Code 也使用同一流程 | `install-skill --client claude` | 项目内 `.claude/skills/labpilot/` |
| 希望两个客户端能随时只读查询同一实验 | 给每个客户端绑定同一份 `study.json` | Codex 用 `.codex/config.toml`，Claude Code 用 `.mcp.json` |
| 希望从论文里的数字查到多份已有项目材料 | 在独立目录使用[研究交接声明](desk.md)与 `labpilot desk desk.json --connect codex` | 默认仅写入声明所在目录的客户端配置。研究项目可保持只读 |

Skill 提供研究流程。MCP 提供结构化工具。二者可以单独使用。所有写入研究记录、导出 Wiki 的操作都由明确的 CLI 命令完成。没有常驻 HTTP 服务。

## 绑定自己的两份逐题评测

在本仓库创建或激活 Python 3.10+ 虚拟环境。只用 CLI 和 Skill 时，安装 `python -m pip install -e .` 即可。需要 MCP 时用以下命令。

```bash
python -m pip install -e ".[mcp]"
labpilot install-skill /path/to/research-project
cd /path/to/research-project
labpilot init runs/a.csv runs/b.csv --metric resolved --expected 500
```

检查生成的 `study.json`。填入实际比较对象、研究问题、适用范围与[要核对的依赖](methods.md)。`500` 是示例值，未知时省略 `--expected`。命令假设两份文件中的分数列名为 `resolved`。

```bash
labpilot record study.json
labpilot connect study.json
```

Claude Code 使用相同研究目录，执行 `labpilot install-skill . --client claude` 和 `labpilot connect study.json --client claude`。确保宿主能访问安装了 LabPilot 的解释器。对于安装后仍未刷新技能目录的客户端，新开项目会话。

`connect` 仅生成本机项目配置，包含绝对路径。已有不同配置时它将保留旧文件，可用 `--preview` 取得待合并片段。注意自己的仓库忽略规则，避免提交本机路径。Codex 只会在已信任的项目中读取项目级配置。没有变更全局设置或审批策略。

如果只想体验本仓库的演示，依次运行以下命令。`demo` 已经包含初始记录。

```bash
python -m labpilot demo --save-to artifacts/verified
python -m labpilot connect artifacts/verified/study.json
```

在新会话中提出真实问题。

> 用 $labpilot 接手这份研究，先复述当时问题和门槛，再告诉我按仓库等权时结论会怎样。打开关键样本的原始行。先不要重跑。

> 验证集上数据和训练配置同时变了。检查已有实验表，哪个对照已经跑过？如果要补一次，固定什么？

## MCP 接口

`labpilot desk desk.json --roots roots.json --against baseline.json --mcp` 提供跨文件研究交接。只绑定一份研究声明和允许的目录。先用 `labpilot_questions` 查找问题，然后通过 `labpilot_claim` 只复核其中一项。可与单次评测服务并用，两者使用不同的服务名。[绑定与权限](desk.md#接到-codex-和-claude-code)

`labpilot mcp study.json` 启动标准输入输出服务器。客户端负责启动和关闭进程。`--wiki` 绑定一份已有 Wiki，`--ledger` 可额外绑定一张**与当前问题相关**的验证实验表。两者也可以传给 `connect`。

| 工具 | 返回 |
|---|---|
| `labpilot_history` | 研究 ID、最初版本及最近修订 |
| `labpilot_recall` | 历史问题、判据、证据指纹和观测摘要，不要求当前评测日志存在 |
| `labpilot_review` | 重读日志，比较变化，按需覆盖权重、门槛，或使用限定的投票重评 |
| `labpilot_inspect` | 最多 20 条已记录的样本分数、ID、文件和行号。临时重评结果见 review |
| `labpilot_controls` | 仅在绑定 ledger 时提供，返回可复用验证对照与缺失组合 |

参数中没有路径选择器或执行命令的工具。研究声明只能引用同目录及其子目录下的文件。启动前检查研究目录和声明是否可信。MCP 会把问题、假设、样本 ID、分数、相对路径和摘要交给所连接的客户端。客户端的隐私策略仍然适用。不要在这些字段中放密钥或敏感信息。

## ARIS

用已有的 [ARIS](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/tree/cc50a8d9471dc39dbda1c6487ffcb65deeda3e96) 保存团队可读的实验页、草稿结论和图关系。只指定你信任的本地代码与 Wiki 目录。**导出会执行该目录中的 `tools/research_wiki.py`**，不通过 MCP 暴露该操作。

```bash
labpilot aris study.json --aris-root /path/to/ARIS --wiki research-wiki
labpilot review study.json --wiki research-wiki
```

导出按研究 ID 和修订指纹命名，默认使用首次记录。要选择其他版本，加 `--against latest` 或唯一指纹前缀。旧 Wiki 节点保留，每次只为选中的修订导出。

- 实验页保存问题、判据结果、备选解释和反证条件。ARIS 的 verdict 描述这条数值判据是否达到。
- 草稿结论页仅表述有范围限制的观测，绑定两个输入文件的 SHA-256。实验页通过 `supports` 边指向它。
- `review --wiki` 回读匹配完整指纹的结论页和证据图。如结论撤回、被反驳、支持边缺失或出现争议，优先查明冲突。已有观测保持原样。不会从自由文本自动裁决科学争议。

本地 `.labpilot` 记录是回放所需的机器可读依据。只有 ARIS 的摘要页，无法重建逐条原始观测。

## 继续使用原生工具

临时任务、非二元指标或没有合适日志时，直接让客户端读源码、分析图表或编写脚本。Skill 不接管终端、模型路由、审批和训练命令。

[OpenAI Skills 文档](https://learn.chatgpt.com/docs/build-skills) · [OpenAI MCP 文档](https://learn.chatgpt.com/docs/extend/mcp) · [Claude Code Skills](https://code.claude.com/docs/en/skills) · [Claude Code MCP](https://code.claude.com/docs/en/mcp)
