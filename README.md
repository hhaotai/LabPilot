# LabPilot

**让 Codex 接手上周的实验，知道今天还能相信哪一句话。**

[English](docs/english.md)　·　[核对自己的论文](docs/desk.md)　·　[接入 Codex / Claude Code](docs/clients.md)　·　[数据与判定方法](docs/methods.md)　·　[复用与架构](docs/architecture.md)

把一条研究判断连回实验日志、结果 JSON 和文稿中的原句。下次打开项目时，Agent 可以查到原来的数字、哪些依据变了，以及哪些结论需要先暂停引用。日常读代码、看差异和改文稿仍由 Codex 或 Claude Code 完成。

## 从一句写错的论文结果开始

> 三个 Agent 的初始选项完全相同，到底有 121 题，还是 124 题？

在 [DebateLedger 的公开轨迹](examples/debate/README.md)中，开启思考时有 **124** 题的三个初始选项逐位一致。其中 101 题两边都对，20 题两边都错。把这两类相加得到 121，恰好漏掉最有研究价值的 3 题。两题只有讨论组答对，一题只有自行修订组答对。

在仓库目录运行以下命令，核对[文稿第 7 行](examples/debate/notes.md#L7)和[复算第 232 行](examples/debate/results.json#L232)。第一条直接查一个数字，第二条按已保存的研究问题复核分母和胜负数。只用 Python 3.10+ 标准库。

```bash
python -m labpilot cite examples/debate/notes.md examples/debate/results.json --number "共有 {number} 题起始选项逐槽相同" --pointer /on/endpoints/r3_alpha/aligned/n
python -m labpilot desk examples/debate/desk.json --only starting-point
```

改动文稿副本中的分母，LabPilot 会显示两处冲突的值和行号，暂缓引用受影响的解读。另一条关于分差方向的判断仍可单独核对。[从四份原始 JSONL 复算，定位得益、损失和破平票的题目](examples/debate/README.md#从公开记录复算)

## 如果数据没变，结论还会变吗？

> 上周 A 比 B 多解决了 7 个问题。现在我们更关注不同仓库的表现，报告里还能写“A 更好”吗？先别重跑。

**可以保留原来的数字。换成仓库等权后，领先方向反了。** 这两条公开提交使用相同版本的 mini-SWE-agent。对同一批 500 个 SWE-bench Verified 实例重新汇总，得到以下结果。

| 要回答的问题 | GPT 5.2 (high) · A | Claude 4.5 Sonnet (high) · B | A − B |
|---|---:|---:|---:|
| 随机取一个任务，解决率是多少？ | 72.80% | 71.40% | **+1.40 个百分点** |
| 先等概率选仓库，再在仓库里随机取一题呢？ | 64.62% | 68.39% | **−3.76 个百分点** |

进一步查下去，12 个仓库里，Django 有 231 题，seaborn 只有 2 题。暂时去掉 seaborn，仓库等权分差又变成 **+0.44**。打开 [A 的第 289 行](examples/verified/a.csv#L289) 和 [B 的第 289 行](examples/verified/b.csv#L289)，就能看到那道只有 B 解决的题。

**下一步是确认结果要代表哪种任务分布。** 正式报告保留全部样本。这个事后挑选的案例用来说明结论对权重的依赖，无法证明哪个模型普遍更强。[来源、许可与复算方法](examples/verified/README.md)

## 一分钟体验

Python 3.10+。克隆后可以离线使用，无需 GPU、账号或模型 API。

```bash
git clone https://github.com/hhaotai/LabPilot.git
cd LabPilot
python -m labpilot demo
```

Windows 也可用 `.\run.ps1 demo`。想把两次会话拆开看，在一个未使用的目录保存演示，然后让另一个会话读取它。

```bash
python -m labpilot demo --save-to artifacts/verified
python -m labpilot recall artifacts/verified/study.json
python -m labpilot review artifacts/verified/study.json --weight macro --brief artifacts/verified/handoff.md
```

在 Codex 中打开本仓库，使用项目自带的 [Skill](.agents/skills/labpilot/SKILL.md)，可以这样和它说。

> $labpilot 接手 artifacts/verified 的研究。按仓库等权，之前的判断还能沿用吗？打开影响最大的两行原始记录。把观测、解释和下一步分开写。

还有三种可以当场演示的研究决策。

| 问题 | 命令 | 证据与行动 |
|---|---|---|
| 原回答不动，为什么分数变了？ | `python -m labpilot demo votes` | 根据 [lm-eval #4678](https://github.com/EleutherAI/lm-evaluation-harness/issues/4678) 构造三题对照。先重现原计票，合并数字的逗号写法后，原本领先的一方变成平局 |
| 评分补丁值得全面复评吗？ | `python -m labpilot mmlu-impact examples/mmlu/mmlu-review.csv --weight macro --within-group --tolerance-pp 0.4` | [公开 MMLU 调查](examples/mmlu/README.md) 的限定情形。若优先检查的三题都没有改变分差，就能在给定假设下停止。尚未取得这些题的模型回答 |
| 一次改了数据和训练配置，需要补哪组实验？ | `python -m labpilot controls examples/controls/ledger.json` | [构造实验表](examples/controls/ledger.json) 中已有一组可复用对照。排除不同种子的记录，列出剩余缺口 |

## 让它接手自己的实验

已有研究项目时，在该项目的 Python 环境中直接安装固定版本即可。安装包不含榜单数据，默认演示采用构造的投票对照。

```bash
python -m pip install "labpilot-research[mcp] @ git+https://github.com/hhaotai/LabPilot.git@v0.2.0"
labpilot install-skill .
labpilot demo
```

**手上已有论文、台账和运行汇总**，用 [desk](docs/desk.md) 绑定原句和字段。在项目外单独保存声明和快照，源项目可以保持只读。Agent 按问题查询，每次重读该问题的证据。

**手上有两份逐项评测**，可以用两份 CSV，都有唯一的 `id`、可选的 `group` 和一个高分更优的 0/1 指标。也可以直接读 lm-eval 的 `samples_*.jsonl`。详见[输入示例](docs/methods.md)。下面以两个各有 500 项的运行文件为例。

```bash
labpilot init runs/a.csv runs/b.csv --metric resolved --expected 500
```

先把 `study.json` 中的问题、对象和适用范围改成研究的真实约定。数据、提示词、训练代码和评分器可以用 `watch` 声明。然后保存初始观测，尝试按组等权复核。

```bash
labpilot record study.json
labpilot review study.json --weight macro --json
```

LabPilot 会比较两次记录，指出受影响的观测、缺失的证据和最值得先做的检查。原始主张默认保留。另存修订需要说明原因。

| 研究工作 | 分工 |
|---|---|
| 理解论文、读 Git 差异、提出假设、写代码 | 继续使用 Codex 或 Claude Code 的原生工具 |
| 保存主张与证据，找出新旧结论分歧 | LabPilot 的本地研究记录、配对分析和可回查的 Markdown 交接单 |
| 让不同助手读取同一份记录 | 可选的只读 stdio MCP 服务，支持项目级配置 |
| 沿用团队已有记录 | 可接 [ARIS Research Wiki](docs/clients.md#aris) 与 [RD-Agent FTTrace](docs/architecture.md#rd-agent) 的验证集信息 |

## 当前边界

研究判断和需要核对的依据由研究者或 Agent 明确写入。程序能发现已声明字段、数字、来源和规则的变化，无法自动发现所有依赖或验证解释是否正确。二元评测、两因素对照和三轮讨论各有适用条件。这里提供可复查的研究案例，尚无原生 Agent 成功率提升的对照结果。

代码按 [MIT](LICENSE) 发布。SWE-bench 示例 CSV 单独遵循 [CC BY-NC 4.0](examples/verified/LICENSE.txt)，不包含在 Python wheel 内。其他来源见 [THIRD_PARTY.md](THIRD_PARTY.md)。
