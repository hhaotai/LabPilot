# 三个 Agent 讨论之后，多答对了几题？

**先读分差，再检查两组是从什么答案出发的。** 我们选取 [DebateLedger 开放数据](https://huggingface.co/datasets/XINLI1997/DebateLedger/tree/6ec187b1f2cddfd6e129b444a2e6ea9c17385f4f) 的四份 Qwen3-8B 日志做独立二次分析。两个推理模式使用同一批 200 道 MMLU-Pro 题，三名代理各自讨论或自行修订三轮。

[研究短稿](notes.md)　·　[逐项汇总与来源指纹](results.json)　·　[文稿和数据的关联](desk.json)　·　[实现](../../labpilot/debate.py)

## 同一批回答的两种计票方式

| 思考 | 日志原分，讨论 / 自修 | 原分差 | 第三轮字母序破平，讨论 / 自修 | 复算分差 | 复算后仅讨论对 / 仅自修对 |
|---|---:|---:|---:|---:|---:|
| 关闭 | 134 / 127 | +3.50 | 134 / 126 | +4.00 | 14 / 6 |
| 开启 | 131 / 139 | −4.00 | 131 / 140 | −4.50 | 7 / 16 |

每个正确题数的分母均为 200，分差为讨论减自修，单位为百分点。原始字段 `majority_answer` 与 `majority_correct` 彼此一致。按[发布说明](https://huggingface.co/datasets/XINLI1997/DebateLedger/blob/6ec187b1f2cddfd6e129b444a2e6ea9c17385f4f/README_REPRO.md)取第三轮选项，忽略空票，最高票并列时取字母序最小的候选。14 条自修记录的最终选项会发生变化，其中 4 条改变正误。

例如 [关闭思考自修第 10 行](https://huggingface.co/datasets/XINLI1997/DebateLedger/blob/6ec187b1f2cddfd6e129b444a2e6ea9c17385f4f/abc_exp/results/debate_traces_vllm_q8b_thinkOFF_self_r3_mt8192_n200.jsonl#L10) 的三票为 F、J、C，正确答案是 F。日志选 F，字母序选 C。反方向的例子在[第 21 行](https://huggingface.co/datasets/XINLI1997/DebateLedger/blob/6ec187b1f2cddfd6e129b444a2e6ea9c17385f4f/abc_exp/results/debate_traces_vllm_q8b_thinkOFF_self_r3_mt8192_n200.jsonl#L21)，G、D、E 中按字母序选 D，恰好答对。其余改分在[第 62 行](https://huggingface.co/datasets/XINLI1997/DebateLedger/blob/6ec187b1f2cddfd6e129b444a2e6ea9c17385f4f/abc_exp/results/debate_traces_vllm_q8b_thinkOFF_self_r3_mt8192_n200.jsonl#L62)和[开启思考自修第 110 行](https://huggingface.co/datasets/XINLI1997/DebateLedger/blob/6ec187b1f2cddfd6e129b444a2e6ea9c17385f4f/abc_exp/results/debate_traces_vllm_q8b_thinkON_self_r3_mt8192_n200.jsonl#L110)。

[上游复算脚本](https://github.com/LiXin97/DebateLedger/blob/fbbee2d0e8e6765fff19522a907d1c1685ef174a/abc_exp/r3_unified/recode_r3.py)列出另一些需要从第四轮回退的文件。这四份日志均只有三轮，未列在该脚本内。这里独立应用其计票约定，保留原分。本文没有声称复现上游论文的总体结论。

## 相同的初始选项可以说明什么？

| 思考 | 逐槽相同 | 明确不同 | 有空选项 | 相同子集内两边都对 / 都错 | 仅讨论答对 / 仅自修答对 |
|---|---:|---:|---:|---:|---:|
| 关闭 | 107 | 92 | 1 | 84 / 23 | 0 / 0 |
| 开启 | 124 | 76 | 0 | 101 / 20 | 2 / 1 |

两种计票规则在起始选项相同的子集上给出相同的正误。这一层里，关闭思考时没有一道题的正误发生分歧。开启思考时有三道。下表保留全部三道，能同时看到收益和损失。

| 题号 | 三个初始选项 | 讨论第三轮 | 自修第三轮 | 正解 |
|---|---|---|---|---|
| mmlu_pro_909 | I I B | [B B B](https://huggingface.co/datasets/XINLI1997/DebateLedger/blob/6ec187b1f2cddfd6e129b444a2e6ea9c17385f4f/abc_exp/results/debate_traces_vllm_q8b_thinkON_peer_r3_mt8192_n200.jsonl#L49) | [I I B](https://huggingface.co/datasets/XINLI1997/DebateLedger/blob/6ec187b1f2cddfd6e129b444a2e6ea9c17385f4f/abc_exp/results/debate_traces_vllm_q8b_thinkON_self_r3_mt8192_n200.jsonl#L49) | B |
| mmlu_pro_5956 | F F H | [H H H](https://huggingface.co/datasets/XINLI1997/DebateLedger/blob/6ec187b1f2cddfd6e129b444a2e6ea9c17385f4f/abc_exp/results/debate_traces_vllm_q8b_thinkON_peer_r3_mt8192_n200.jsonl#L126) | [F F H](https://huggingface.co/datasets/XINLI1997/DebateLedger/blob/6ec187b1f2cddfd6e129b444a2e6ea9c17385f4f/abc_exp/results/debate_traces_vllm_q8b_thinkON_self_r3_mt8192_n200.jsonl#L126) | F |
| mmlu_pro_1682 | J J E | [E E E](https://huggingface.co/datasets/XINLI1997/DebateLedger/blob/6ec187b1f2cddfd6e129b444a2e6ea9c17385f4f/abc_exp/results/debate_traces_vllm_q8b_thinkON_peer_r3_mt8192_n200.jsonl#L181) | [J J E](https://huggingface.co/datasets/XINLI1997/DebateLedger/blob/6ec187b1f2cddfd6e129b444a2e6ea9c17385f4f/abc_exp/results/debate_traces_vllm_q8b_thinkON_self_r3_mt8192_n200.jsonl#L181) | E |

公开数据隐藏了完整模型文字。即使三个字母完全一致，也无法判定初稿、提示或实际计算量一致。事后筛选会改变样本构成。要研究同伴消息的作用，值得先核对两臂是否复用了同一份逐槽初稿、角色顺序、预算和相应阶段的种子。仅有运行级种子无法保证这一点。

## 在自己的会话中复核

在仓库根目录运行。第一条命令只使用仓库内的短稿和已发布的汇总。第二条用新文件保存问题、引用指纹和交接单。

```bash
python -m labpilot desk examples/debate/desk.json
python -m labpilot desk examples/debate/desk.json --pin baseline.json --brief handoff.md
```

在文稿副本中把 124 误录为 121 会漏掉全部三道分歧题。可以复制 `examples/debate` 后，在副本里先存档，再改数字并用 `--against baseline.json` 复核。程序会返回冲突的数值和行号，保留独立的分差问题。直接询问 Agent 也行。

> 用 $labpilot 核对这份短稿。为什么分母不能用 121？找出讨论纠正和带偏答案的各一题。引用原始行，说明还缺什么才能归因。

## 从公开记录复算

```bash
python scripts/debateledger.py --fetch
```

脚本只下载四份缺少的开放数据文件，校验每个 SHA-256，使用本地缓存后可以省略 `--fetch`。生成 `artifacts/debateledger-review/off.md`、`on.md`、逐项 JSON 和一份与本目录 `results.json` 比较的汇总。默认保留已有输出，新的复算可以传入 `--out artifacts/another-review`。无训练、生成或外部评分调用。

也可以对兼容格式的本地文件运行以下命令，预期题数未知时省略 `--expected`。

```bash
labpilot debate peer.jsonl self.jsonl --expected 200 --out audit.json --brief audit.md
```

适配器限定三个槽位、三轮、单字母选项的 vLLM 记录，先读 `self_only=false`，再读 `true`。按题号匹配，检查类别、正确选项、代理顺序、温度、轮次、模型、基准、思考模式、后端、dtype、种子和预登记标识。重复、缺题、记录不一致或协议不匹配时停止。未声明预期题数时，无法发现两边同时缺少的题。空初始选项独立统计，不算匹配。所有输出都是描述统计。

## 归属

Xin Li、Mengbing Liu、Chau Yuen，[Measuring Collapse and Correction in Homogeneous-Panel LLM Debate](https://arxiv.org/abs/2609.35279)。[数据版本](https://huggingface.co/datasets/XINLI1997/DebateLedger/blob/6ec187b1f2cddfd6e129b444a2e6ea9c17385f4f/README.md)和本目录的衍生汇总、说明遵循 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。LabPilot 进行了选取、配对、分层和计票复算。未附带题目正文、原始 JSONL 或模型推理文本。
