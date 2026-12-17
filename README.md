<div align="center">

[![LabPilot · 从研究问题、竞争解释和对照实验走到可修订的决定](docs/assets/research.svg)](docs/research.md)

### 假如未来每个机器学习研究者都有一个非常强的 Codex，<br>它还缺什么能力，才能成为一个真正优秀的科研助手？

<p><strong>它得知道，什么证据会让我们改变主意。</strong></p>

<p>
  LabPilot 是装进 <strong>Codex / Claude Code</strong> 的轻量级本地科研助手。<br>
  一起查论文、设计对照、核对实验结果。下次打开项目，接着讨论哪条证据改变了决定。
</p>

<p>
  <a href="https://github.com/hhaotai/LabPilot/releases/download/v0.4.0/labpilot-codex-0.4.0.zip"><img src="docs/assets/codex.svg" width="146" alt="下载 Codex 项目级 Skill"></a>&nbsp;&nbsp;
  <a href="https://github.com/hhaotai/LabPilot/releases/download/v0.4.0/labpilot-claude-0.4.0.zip"><img src="docs/assets/claude.svg" width="182" alt="下载 Claude Code 项目级 Skill"></a>
</p>

<p>
  <a href="docs/english.md">English</a> ·
  <a href="#30-秒上手">快速开始</a> ·
  <a href="docs/research.md">从想法到实验</a> ·
  <a href="examples/title-study/README.md">Codex × Gemini 实录</a> ·
  <a href="docs/clients.md">安装与 MCP</a> ·
  <a href="docs/design.md">设计参考</a>
</p>

<p>
  <code>v0.4.0</code> ·
  <code>Python 3.10+</code> ·
  <code>零外部依赖</code> ·
  <code>Codex &amp; Claude Code</code> ·
  <code>本地分析</code> ·
  <code>MIT / CC BY / CC BY-SA</code>
</p>

</div>

---

<table>
<thead>
<tr>
<th width="34%">该先做哪个对照？</th>
<th width="33%">两个助手意见不同怎么办？</th>
<th width="33%">结果变了还算数吗？</th>
</tr>
</thead>
<tbody>
<tr>
<td valign="top">先列出竞争解释。优先挑能区分它们的实验，保留“暂时分不清”的结果。</td>
<td valign="top">把各自的预测先存下来，再找出什么结果会让哪一方改口。两边都错时重开问题。</td>
<td valign="top">回到原始行核对得失。预演评分变化会影响哪些判断，隔天接手时只重查受影响的证据。</td>
</tr>
</tbody>
</table>

<p align="center">
  <a href="docs/research.md#怎么选下一项实验">看预测怎样排序</a> ·
  <a href="docs/research.md#双人评审">一起做独立评审</a> ·
  <a href="docs/clients.md#让两个会话接手同一个研究问题">接入只读 MCP 跨会话接手</a>
</p>

## 30 秒上手

**本地分析无需额外 API Key、MCP 配置或 GPU。** 你继续使用原来的 Codex 或 Claude Code 账户。LabPilot 不改全局设置，不主动上传研究材料。

1. 点击上方按钮下载对应 ZIP，解压到**项目根目录**（Codex 对应 `.agents/skills/labpilot/`，Claude Code 对应 `.claude/skills/labpilot/`）。
2. 新开会话，直接聊自己的问题。Claude Code 把 `$labpilot` 换成 `/labpilot`。

```text
用 $labpilot 和我研究编程 Agent。
长期记忆能让它多解决几道题吗？
先查前人工作，设计一个能推翻直觉的对照。
先不训练。
```

已经有结果了？把下面的文件名和列名换成你自己的。每行需要唯一的 `id` 和两列 0/1 分数。

```text
用 $labpilot 看 scores.csv，比较 new 和 base。
我要求提升超过 1 个百分点。新方法救回了哪些题，又丢了哪些？
至少相差多少个评分才会改变决定？别重跑。
```

<details>
<summary><strong>其他安装方式：<code>uvx</code> 一行装、让 Agent 代装、升级与卸载</strong></summary>

- **用 `uvx` 直接装进当前项目**（已安装新版想升级时，追加 `--upgrade`，仅更新 LabPilot 托管文件，不动你自建的文件）：

  ```bash
  # Codex
  uvx --from git+https://github.com/hhaotai/LabPilot@v0.4.0 \
    labpilot install-skill --portable

  # Claude Code
  uvx --from git+https://github.com/hhaotai/LabPilot@v0.4.0 \
    labpilot install-skill --portable --client claude
  ```

- **让 Agent 代装**、离线命令替代路径以及可选的只读 MCP 配置，见 [安装与接入指南](docs/clients.md#让-agent-代装)。
- **卸载**：直接删除项目内的 `.agents/skills/labpilot`（或 `.claude/skills/labpilot`），已保存的研究记录会完整保留。

</details>

## 两个助手都觉得可能，为什么还要推翻原来的解释？

> 用 $labpilot 和 Gemini 各自预测，先别互看。找出最能区分你们的实验。等结果来了，告诉我谁要改主意。

我们在同一个项目中实际做了一次。Codex 与 Gemini 分别登记预测，再用 1,000 条论文检索查询核对。完整索引命中 **483** 条，重复标题后命中 **489** 条。看似进步，实际新增 23 条、丢失 17 条，净增 6 条，没达到[提前写下的门槛](https://github.com/hhaotai/LabPilot/commit/1ada2d5a7e72aba36742758c22637de8e7fce5f4)。

**如果多命中 11 条呢？** 两位助手都允许这样的结果。但结合截短摘要后少命中的 35 条，原先三种解释就全都说不通了。LabPilot 能在不改原始数据的前提下指出这个矛盾。

[查看双方预测、等长对照和逐条结果](examples/title-study/README.md) · [如何连接两位评审](docs/research.md#双人评审)

一个人也能用。邀请第二位评审时，由你授权的宿主会话传递任务。LabPilot 在本地校验和收取回复，不自动登录或唤起 Gemini。

## 如果是你，会先跑哪组实验？

> **研究者**　加了记忆后成功率高了，我想证明 Agent 学会了复用经验。
>
> **助手**　如果塞进去同样长、来自其他任务的错配记忆，它还会变好吗？

只比较「有记忆」和「没记忆」，分不清**相关经验**和**额外提示**的作用。引入等长错配历史后，可以在动手前把 2 × 2 四种可能全部约定清楚：

| vs.&nbsp;原生基线 | vs.&nbsp;错配历史 | 目前能说什么 | 接着做什么 |
|:---:|:---:|---|---|
| 未超过 | **超过** | 错配内容本身可能干扰了模型 | 保留原生基线，排查错配造成的损失 |
| **超过** | 未超过 | 额外提示长度或格式可能就够了 | 改用等长的通用检查清单做对照 |
| **超过** | **超过** | 值得继续查相关经验的作用 | 换旧经验已失效的任务，查是否坚持旧做法 |
| 未超过 | 未超过 | 当前任务未能利用新增历史 | 停止默认注入，检查检索质量或提示形式 |

> [!TIP]
> 以上是[可直接预演的研究设计](docs/research.md#从一个想法开始)（`--template memory`），尚未测量记忆效果。原生 Codex 也能提出这些对照；**LabPilot 把它们变成一份下次打开项目仍能执行的约定。**

## 我们用它研究了自己该怎么找论文

**读完排名第一的论文，再用里面的词扩展查询，能找回更多引用吗？** 我们在评分前先[公开写下采用条件](https://github.com/hhaotai/LabPilot/commit/f9a7ae186aad03c1546c29e8bb61cc06331d0aa8)，随后在 BEIR SCIDOCS 的 1,000 个英文标题查询、25,657 篇候选论文上跑了 SQLite FTS5 BM25（Hit@10）。

![SCIDOCS paired retrieval results](docs/assets/scidocs.svg)

**只看错配对照，会觉得多命中 27 条（+69 / −42）。回到用户原本就在用的原查询，却少命中 31 条（+37 / −68）**，且前后两半结论一致。因此 LabPilot 的本地文献搜索保留了原查询。

该决定仅限本次英文标题、BM25 与简单取词规则；引用命中不等于论文支持某个观点。详见 [实验设计与反例](examples/scidocs/README.md) · [逐项统计](examples/scidocs/result.json) · [复算脚本](scripts/scidocs.py)。

```text
用 $labpilot 回放内置的论文检索研究。
哪个对照改变了决定？
什么新证据值得重开这个问题？
```

<details>
<summary><strong>查看详细数据表与真实命令行回放输出</strong></summary>

| 命中查询数 | 原查询 | 首篇扩词 | 借另一条查询的首篇扩词 |
|---|---:|---:|---:|
| 前 500 条 | **244** | 229 | 222 |
| 后 500 条（规则不变） | **239** | 223 | 203 |
| 共 1,000 条 | **483** | 452 | 425 |

```bash
git clone --depth 1 --branch v0.4.0 https://github.com/hhaotai/LabPilot.git
cd LabPilot
python -X utf8 -m labpilot demo research --save-to artifacts/studies/search
python -X utf8 -m labpilot next artifacts/studies/search
python -X utf8 -m labpilot ask "论文检索如何改进？" --memory artifacts/studies
```

`demo research` 关键输出片段（全程离线，不下载语料）：

```text
相比错配 +27，相比原查询 -31（新增命中 37，丢失 68）。
研究判断如何变化
  5 → 2  净变化为零或负  (original，-15，result.json#L13)
  2 → 1  首篇扩词严格超过错配  (placebo，+7，result.json#L20)
  1 → 1  至少一个净增小于或等于零  (second，-16，result.json#L49)

保留原查询。首篇扩词没有在两半都胜过两个对照。
```

完整语料复算见 [从公开语料复算](examples/scidocs/README.md#从公开语料复算)。

</details>

## 从你的现状开始

| 手头的难题 | 推荐入口 |
|---|---|
| 已有一张逐题结果表，想知道提升是否值得采用 | [直接核对得失、样本和门槛差距](docs/research.md#先看自己的结果表) |
| 两位评审的预测冲突，想知道什么证据能改变判断 | [独立登记、共同揭示与结果复核](docs/research.md#双人评审) |
| 只有一个想法，实验还没动 | [记忆、多智能体、RAG 三个设计起点，或自拟 `plan.json`](docs/research.md) |
| 想先核对 W&B / TRL / autoresearch / CORAL / EvoScientist 制品 | [`ask --context` 上游材料只读接入](docs/design.md) |
| 数据和训练配置一起改了，分数上涨该归功于谁？ | [2×2 现成对照查找与缺失组合](docs/architecture.md#rd-agent) |
| 8,224 场多智能体讨论，第三轮值得保留吗？ | [提前停止的收益、反例与迁移](examples/rounds/REPORT.md) |
| 同样 500 道 SWE-bench 题，换个汇总方式就换了赢家？ | [按题等权与按仓库等权](examples/verified/README.md) |
| 评分规则变了，哪些旧回答值得先查？ | [复用回答与条件影响上界](docs/methods.md) |
| 论文写完后重跑了实验，哪句话需要改？ | [跨文件数字对账与选择性复核](docs/desk.md) |

## 它做什么，不做什么

| LabPilot 负责 | 始终留给宿主 Agent 与你 |
|---|---|
| 保存竞争解释、预测、门槛与只追加 SHA-256 历史 | 检索与精读论文、提出新机制、编写代码 |
| 比较配对证据（含 `net_pp` 与精确 McNemar p 值）并定位行号 | 决定并执行训练、评测与 GPU / API 消费 |
| 用 `plan --diff` / `next --if` 核对修订并预演分支 | 连接 W&B 云端、调度多 Agent 或发送外部消息 |
| 用 `--upgrade` 安全升级托管文件，默认不覆盖已有文件 | 做出最终的科学因果判断与发表决策 |

> [!NOTE]
> **诚实说明**：目前尚无独立盲测对照证明安装 LabPilot 能提升通用 Agent 的任务成功率。它提供的是一种可追溯、低成本的实验纪律与证据核对层；本地 `history/` 记录哈希链，不构成第三方时间戳认证。

## 参考与接入的开源项目

| 项目 | 借鉴了什么 | 在 LabPilot 里怎么用 |
|---|---|---|
| [ARIS](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep) | 从主张倒推证据，保留研究记忆 | [调用本地 Wiki 工具，回读撤回与反驳](docs/clients.md#aris) |
| [Microsoft RD-Agent](https://github.com/microsoft/RD-Agent) | 从父实验和同级尝试规划下一次修改 | [在 FTTrace 选父后查缺失对照](docs/architecture.md#rd-agent) |
| [EvoScientist](https://github.com/EvoScientist/EvoScientist) | 经验可能冲突或过时 | [读取记忆搜索结果，检查反例与取代关系](docs/design.md#evoscientist) |
| [CORAL](https://github.com/Human-Agent-Society/CORAL) | 不同 Agent 沿共同起点探索 | [从同父分支找相反结果](docs/design.md#coral) |
| [autoresearch](https://github.com/karpathy/autoresearch) · [TRL](https://github.com/huggingface/trl) · [W&B MCP](https://github.com/wandb/wandb-mcp-server) | 保留决定、运行条件和指标覆盖 | [读取本地制品，提出下一次核查](docs/design.md#训练与追踪) |
| [lm-eval](https://github.com/EleutherAI/lm-evaluation-harness) · [BEIR](https://github.com/beir-cellar/beir) | 可回到原始样本的评测 | [复核评分](docs/methods.md) · [连同原查询一起做对照](examples/scidocs/README.md) |

---

<p align="center">
  <a href="docs/design.md">设计参考与固定版本</a> ·
  <a href="docs/architecture.md">架构与能力边界</a> ·
  <a href="docs/clients.md">安装指南</a> ·
  <a href="LICENSE">MIT 代码许可</a> ·
  <a href="THIRD_PARTY.md">数据和第三方许可</a>
</p>
