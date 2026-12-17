# 从一个缺失对照到论文初稿

**摘要截短时，重复标题的收益真的更大吗？** 把同一个改动放在两种条件下，结论会比单看其中一组更克制。

[直接读可点击的论文](manuscript/paper.md) · [两页 PDF](manuscript/paper.pdf) · [LaTeX](manuscript/paper.tex) · [BibTeX](manuscript/references.bib) · [评分前的公开约定](https://github.com/hhaotai/LabPilot/commit/6319da574f22b472e6f4a3046aaaaf415773e4c7)

| 每篇文献的摘要 | 标题出现一次 | 标题出现三次 | 新增 / 丢失 | 净变化 |
|---|---:|---:|---:|---:|
| 完整 | 483 | 489 | 23 / 17 | [+6](study/history/000002.json) |
| 前 36 个分词 | 448 | **459** | 36 / 25 | [+11](study/history/000003.json) |
| 两个净变化之差 | | | | **[+5](study/runs/3ae55fd483c05a51/result.json#L11)** |

单看短摘要，重复标题多命中 11 条。要说明摘要长度改变了收益，还需扣除完整摘要下已经多命中的 6 条。**交互差只有 5 条**，低于预先约定的复查门槛。按查询 ID 哈希排序后，前后两半分别是 +6 和 −1 条。未过门槛不能证明两个效应相等。

## LabPilot 做了哪些工作

1. **从材料里找缺口。** 我们核对了 SPECTER 与 BEIR 的原文摘要，给[旧研究](../title-study/README.md)三个已知配置标注相同的样本与评测条件。[五条阅读笔记](notes.jsonl)中只有三个角有记录。`discover` 找到缺少的“短摘要 × 三次标题”，输出[候选问题和最小对照](study/discovery.json)。它没有证明学界无人做过。
2. **先公开约定。** 研究者和宿主将候选问题细化为[三个解释和读数规则](study/plan.json)，在[第四组评分前](PROTOCOL.md)提交。这是同一批已见查询的探索性补测。上一轮有 [Codex 与 Gemini 的独立预测](../title-study/history/000005.json)，这次没有邀请它们重新预测。
3. **分清谁做了什么。** 宿主用[检索脚本](../../scripts/fourth_cell.py)计算新组合，按查询 ID 合并旧表。LabPilot 回读[全部 1,000 条配对](study/cells.csv)，执行[差值脚本](study/effect.py)，保存[输入、脚本、输出与退出状态](study/runs/3ae55fd483c05a51/receipt.json)。收据覆盖差值计算，原始索引重建另外提供脚本和校验值。
4. **让数字回到证据。** [作者段落](study/prose.md)使用实测字段，`paper` 生成摘要、结果表、竞争解释、局限和参考材料。点击正文的数字可以回到相关记录。`paper --check` 复核[段落依赖](manuscript/evidence.json)，发现输入、脚本或正文改变时提示重新审核。

## 在仓库根目录复算

第一条只读。第二条用新目录离线复算，执行上面公开的 Python 差值脚本。两条命令仅需 Python 3.10+，无需 API Key 或训练。

```bash
python -X utf8 -m labpilot paper examples/fourth-cell/study --check examples/fourth-cell/manuscript
python -X utf8 scripts/reproduce_paper.py --out artifacts/fourth
```

第二条命令重新生成选题，保留提议草稿，再应用研究者已公开的编辑。它在新目录建立独立的运行记录，重新计算两行配对和整份交互结果。观测一致才沿用原来的有条件判断和写作段落。已有输出目录会被保留，请另取新名。生成的 `paper.tex` 可用支持 CTeX 和 Fandol 的 XeLaTeX 或 Tectonic 编译。`--check` 复核 Markdown、LaTeX、BibTeX 和证据索引，PDF 需自行重新编译。

想检验旧稿会不会过期，可以在**复算副本**中改动 `artifacts/fourth/study/effect.py` 的一行注释，然后再执行以下命令。LabPilot 会暂停交互判断并列出需复核的段落。两项独立的 CSV 配对仍可用。

```bash
python -X utf8 -m labpilot paper artifacts/fourth/study --check artifacts/fourth/manuscript
python -X utf8 -m labpilot next artifacts/fourth/study
```

## 从固定版本的语料重建

这一步可选。读取 Parquet 另需 DuckDB，检索使用 SQLite FTS5。`--fetch` 仅在本地缺文件时下载指定版本的公开输入。第一条复算旧索引，第二条重建新增索引，均检查与公开逐条结果是否一致。

```bash
python -m pip install duckdb==1.4.4
python -X utf8 scripts/title_study.py --fetch
python -X utf8 scripts/fourth_cell.py --fetch
```

这次补测用 SQLite 3.55.0 和 DuckDB 1.4.4。四列配对表的 SHA-256 为 `a235966e4013c76111e5637453d6ee6d7f53efa756ef04a851bf449ce5b25cda`。当模型、数据或评分规则变化时，应重新设计验证。

[BEIR SCIDOCS 的版本和署名](../title-study/NOTICE.md) · [衍生数据及示例稿件采用 CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) · [代码采用 MIT](../../LICENSE)
