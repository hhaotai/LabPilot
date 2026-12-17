# 把自己的研究接进 LabPilot

[首页与九阶段能力](../README.md#九个科研阶段能做到哪一步) · [安装](clients.md) · [复算一个真实课题](../examples/fourth-cell/README.md) · [设计参考](design.md)

安装项目级 Skill 后，直接在 Codex 或 Claude Code 里描述课题。宿主负责读原文、查看代码和起草论证。下面的命令供想核对实现的读者使用，正常对话时由宿主代劳。源码用户可以将 `labpilot` 换成 `python -X utf8 -m labpilot`，便携安装见[启动方式](clients.md#下载后就能问)。

> 用 $labpilot 看我们项目里的编程 Agent。想知道长期记忆能否减少重复犯错。先读本地笔记和相关论文，列出最强替代解释和最省事的对照。已有数据优先，先不要训练。
>
> 只跑我刚刚确认过的本地分析。保留失败结果，说明哪些预测遇到了反例。把结论写成能回查数字的初稿。
>
> 评分脚本刚变了。上次的论文还有哪些话可以保留？

以下命令按任务选用。已有对照表时可以直接从[实验分析](#实验分析)开始。需要完整的可执行示例时，在源码仓库根目录运行 `python -X utf8 scripts/reproduce_paper.py --out artifacts/fourth`，只需 Python 标准库。

## 研究选题

把一个方向缩小成“改变什么，相比谁，在什么对象上，差到什么程度会改变决定”。让助手先问最影响设计的问题。缺少数据也能讨论。

```bash
labpilot discover "编程 Agent 的经验复用" --method "检索相关历史" --baseline "不加历史" --control "等长错配历史" --transfer "旧修复已失效的任务" --metric "净多解决的任务数" --margin 2 --pick matched --save-to .labpilot/memory
labpilot plan .labpilot/memory
```

`discover` 根据提供的条件给出直接比较、匹配对照、迁移复查或缺失组合。先列可比条件下的缺失组合，再列匹配、直接与迁移问题。`--pick` 选择要展开的候选。每项都有依据、最小对照和反例。上面的 2 条是示例假设，不能照搬到真实决定。`--margin` 的单位与 `--metric` 一致。草稿按改善量越大越好，损失和耗时类指标需明确符号方向。

`discovery.json` 保存原建议，`plan.json` 留给宿主和研究者据实改写。纯自然语言的细化由宿主负责，CLI 依据明确输入生成设计。对于记忆、辩论、RAG 的典型混杂，也可直接选择[已有研究模板](research.md#从一个想法开始)。

## 文献调研

```bash
labpilot papers "agent memory knowledge update" --source arxiv --limit 5 --save-to candidates.jsonl
labpilot papers --doi 10.18653/v1/2020.acl-main.207 --save-to specter.jsonl
labpilot ask "哪些工作研究了文档级任务？" --library specter.jsonl --query "document representation"
```

`papers` 是显式联网入口，按关键词搜索 Crossref 或 arXiv，或在 Crossref 精确解析 DOI。每次最多 20 条。只保留来源实际给出的元数据。原文必须另行阅读，通常由宿主查阅出版社页面、预印本或用户授权的本地文件。相关工作检索无法保证穷尽。

以下示例只记录 [SPECTER 原文摘要](https://aclanthology.org/2020.acl-main.207/)能直接支持的内容。只有已确认的笔记进入 `prior_work`。未读的命中结果仍是待查线索。

```bash
labpilot note specter.jsonl 10.18653/v1/2020.acl-main.207 --locator "ACL Anthology Abstract" --finding "SciDocs 含七项文档级任务。" --gap "引文检索无法代表所有文档级任务。" --out reviewed.jsonl
labpilot discover "论文检索" --library specter.jsonl --query SPECTER --notes reviewed.jsonl --method "重复标题" --baseline "原索引" --metric "命中数"
```

离线时用 `--library` 搜索本地 JSONL 或顶层 Markdown、TXT。`note` 可绑定命中记录的 ID。核实年份、作者、书名和 DOI，尤其留意预印本与正式版的差异。系统无法替你判断某段原文是否支持自然语言主张。

## 创新点挖掘

同一文章的不同实验可以分别做笔记。每条包含已核对的 `source`、`locator`、`finding`、`gap`。如果要比较设置，给 `note` 加上相同的 `--stratum` 和至少两个 `--factor 名称=取值`。只有样本、模型、任务、指标与协议都可比时才用相同的分组名。CLI 不会自行猜测这些条件。

```bash
labpilot discover "标题与摘要对论文检索的影响" --notes examples/fourth-cell/notes.jsonl --focus 标题出现次数 --metric 命中条数 --margin 10 --pick gap1
```

算法在相同分组、相同字段的配置之间找出只改一个因素的两条边。如果两条边改变不同因素，且补齐的第四组在**整份输入笔记**中不存在，就列为待查对照。它会列出三条已知依据、缺少的因素组合、差值顺序和反证门槛。相关性相近的候选靠前。第四格有数据时不再提议补测。没有足够标注时，保留直接比较等普通建议。最多展开 20 个缺项，当前只处理二因素交互。务必继续查近邻论文、复现仓库与反面证据，避免声称“首次提出”。

[阅读笔记](../examples/fourth-cell/notes.jsonl) · [机器产生的建议](../examples/fourth-cell/study/discovery.json) · [研究者定稿](../examples/fourth-cell/study/plan.json)

## 实验设计

在锁定前把候选假说改成具体机制。确认成对样本、主指标、方向、门槛、可接受的不确定区间、必做对照和停止条件。使用 `read` 绑定实际读数规则。已经有数据时要注明回顾性分析。任何关键改动都保留理由。

```bash
labpilot plan .labpilot/memory --lock
labpilot next .labpilot/memory
labpilot next .labpilot/memory --if baseline=gain
```

`next` 按预测分离程度和先后条件选下一项。`--if` 只做预演，替换已有观察时会暂时撤下其依赖项。`plan --diff` 对比工作草稿和锁定版本。参见[排序规则与读数格式](research.md#怎么选下一项实验)。

## 实验执行

拿到已确认的本地 Python 脚本后，才考虑 `run`。实验设计用 `read.path` 的特殊值 `@run` 表示读数必须来自本研究的一次成功运行。原本声明读取既有文件的实验，仍直接使用 `observe`。下面是[实际方案](../examples/fourth-cell/study/plan.json)中的一条读数约定。

```json
{"path":"@run","pointer":"/delta","low":-10,"high":10,"below":"down","between":"flat","above":"up"}
```

```bash
labpilot run DIR contrast --script effect.py --input cells.csv --timeout 60 --preview
labpilot run DIR contrast --script effect.py --input cells.csv --timeout 60 --observe
```

- `DIR`、`contrast` 和两个文件名按真实项目替换。先查看预览和代码。`--preview` 只核对条件与文件指纹，不会启动脚本。每个 `--input` 对应一个命令行位置参数。示例[分析脚本](../examples/fourth-cell/study/effect.py)读取第一个参数指定的表，把 JSON 写到标准输出。配对规则则输出包含唯一 `id` 和约定两列 0/1 分数的 CSV。日志写标准错误。
- 只接受本次显式指定的可信 `.py`，使用当前解释器的 `-I -B -X utf8` 和独立工作目录。相邻模块不会自动复制。另行安装依赖，或改用宿主原有实验命令，再让 `observe` 读现成制品。收据包含 Python 版本和系统类型，不包含虚拟环境全部依赖。
- 每次创建 `runs/编号/`，含脚本和输入快照、结果、`stderr.txt` 与 `receipt.json`。单文件上限 32 MiB，至多 32 个输入，标准错误上限 1 MiB，默认 60 秒。仅对直接启动的进程施加超时和输出检查。它具有本机权限，可能访问网络与环境变量，**不提供安全沙箱或资源隔离**。
- 只有成功且符合既定规则的读数才能成为观测。未加 `--observe` 时先复核收据，再运行 `labpilot observe DIR contrast --run 编号`。替换旧证据要加 `--because`。失败、超时、结果无效会留下诊断，不能绑定为成功观测。原件位于研究目录内时一并跟踪，目录外只保留本次快照。运行前请检查敏感内容。

## 实验分析

```bash
labpilot pair examples/fourth-cell/study/cells.csv --candidate short_boost --reference short --expected 1000 --margin-pp 1
labpilot next examples/fourth-cell/study --if contrast=up
```

第一条回答短摘要内部哪组多命中，第二条预演交互差越过门槛会推翻什么解释。前者的 p 值不能拿来检验后者。配对工具针对二元结果，其他指标可以用经过审阅的统计脚本输出 JSON，再按 `pointer` 读数。对失衡、多重比较和共享样本，需另行选择合适的分析方法。

## 科研记忆

```bash
labpilot conclude DIR "限定条件下的阶段判断" --limit "不能外推的边界" --reopen "什么证据值得重开"
labpilot ask "重复标题对论文检索有多大帮助？" --memory examples/fourth-cell
labpilot next examples/fourth-cell/study
```

`ask --memory` 在指定目录的直接子研究中按词项找相关记录。它回读证据后再返回适用范围、结论和暂停状态。`next` 根据历史指纹、实际材料和前置版本核查依赖。改动一项读数时，只暂停相关判断和下游实验。原始历史仍保留。旧经验不能自行成为新课题结论。

## 多智能体科研

```bash
labpilot panel DIR --queue host peer skeptic
labpilot panel DIR --collect --wait 90
labpilot panel DIR --json
```

2–8 位评审各有一份最小请求，可以使用研究者授权的现有会话，或通过显式指定的可信本地适配器并行作答。适配器从标准输入读取一份 `request.json`，在标准输出写唯一的 JSON 回复，遵照其中 `reply` 模板。以下命令演示已有适配器的用法，文件由使用者与宿主提供。可以只为部分参与者启动进程。

```bash
labpilot panel DIR --worker host=local_a.py --worker peer=local_b.py --timeout 90
```

适配器按各自的工作目录执行，权限与 `run` 相同。每份有效回复先固定摘要，全员齐备后共同揭示。未完成者可以稍后重试。预测区间交叠时允许未决，`*` 表示弃权。程序逐对计算哪些结果能区分预测，记录谁遭遇反例。研究结论服从观测和预定判据。身份标签与独立性由宿主保障，不会自动登录外部平台。详见[双人协作实录](../examples/title-study/README.md)。

当评审者暂时不可用，可先用 `panel DIR --collect` 固定到达的回复。需要继续实验时，用 `panel DIR --close "评审未到齐，继续既定分析"` 保留结束理由和已固定的摘要。部分预测不会被当作联合意见揭示。此版本不再接受补交。

## 论文写作

```bash
labpilot paper examples/fourth-cell/study --out artifacts/draft --prose examples/fourth-cell/study/prose.md
labpilot paper examples/fourth-cell/study --check artifacts/draft
```

在证据有效、必做对照完成、判断已记录后生成新的目录。默认使用研究问题作标题，也可加 `--title`。宿主可以用 `--prose` 传入[作者段落](../examples/fourth-cell/study/prose.md)，支持 `## 摘要`、`## 动机`、`## 方法`、`## 结果`、`## 讨论`、`## 局限`。每行一段纯文本。作者提供“方法”时会取代默认的逐项操作描述。以下绑定方式由宿主填写即可。

| 文字中引用 | 实际来源 |
|---|---|
| `{{truncated.value}}` | 锁定读数规则下的净差 |
| `{{truncated.gains}}`、`{{truncated.losses}}` | 同一张配对表内的新增与丢失 |
| `{{contrast:/halves/0}}` | 已核验运行的 JSON 输出中另一处补充读数，用于描述，不会改动主判据 |
| `{{ref:1}}` | 锁定方案中的第一条阅读笔记 |

`paper.md` 可从绑定数字回到原证据。`paper.tex` 可用 XeLaTeX 或 Tectonic 编译。`references.bib` 只写入具备题名、作者、年份与原文位置的条目。`evidence.json` 包含依赖的观测、引用、作者文字快照和各文件摘要。

`--check` 不覆盖原稿。它核查当前方案、修订、观察、运行来源和生成文件，输出受影响的实验及段落。手工润色也会触发重新审核。对于手改稿或已有论文，可另用 [`cite` 和 `desk`](desk.md) 对账。人工填写的自由文本、引用含义、机制解释和发表意见都需要作者核准。核对通过不能证明全部语义正确，也不覆盖另行编译的 PDF。

## 权限与数据范围

常规分析默认离线。`papers` 只将显式给出的查询或 DOI 发给相应服务，检索词可能泄露课题。`run`、`panel --worker` 与可选的 `aris` 都会运行本机可信代码。它们不会从论文、回信或方案文本读取可执行命令。只读 MCP 不提供这些入口。保留宿主原生的审批与费用控制。

建议把私人研究放到本地的 `.labpilot/` 并确认已忽略。不要公开原始日志、密钥、适配器私有设置、输入快照和未经检查的稿件。研究历史的 SHA-256 能检测意外改动，无法证明作者身份或阻止有人重写整条历史。
