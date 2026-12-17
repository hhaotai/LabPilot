# 摘要长度会改变重复标题的检索收益吗？

> **研究初稿**　正文中的实验读数可在文末逐项复核。

## 摘要

在论文索引中重复标题可以改变标题词的频率。摘要变短时，这个做法还有多大用处？我们在 BEIR SCIDOCS 已有的三组配对记录上补测第四组。标题出现三次相对一次，完整摘要下多命中 [6](../study/history/000002.json) 条，摘要只保留前 36 词时多命中 [11](../study/history/000003.json) 条。两者相差 [5](../study/runs/3ae55fd483c05a51/result.json#L11) 条，落在预设的探索性容忍区间内。单看短摘要上的改善，会高估这一结果对后续研究的意义。

## 研究问题与已有工作

把摘要截到前 36 词后，重复标题对论文检索的作用会改变吗？

研究者可能希望同时压缩索引、保留关键检索词。若重复标题能补回截短摘要所损失的检索线索，它在短摘要上的增益应更大。另一种可能是摘要变短后标题词已经占据较大比重，继续重复的边际价值反而下降。要分开两种预测，需要比较同一改动在不同摘要长度下的净变化。

Cohan 等提出 SciDocs，覆盖引用预测、文档分类和推荐等七项文档级任务。 \[1\] 这里只研究其中的引文检索设置，不能推断其他任务的表现。

Thakur 等在 BEIR 的 18 个数据集上比较检索系统，报告 BM25 是稳健的基线。 \[2\] 这一汇总结果无法直接回答单个语料上标题重复与摘要长度如何共同影响排名。

## 实验设计

在 BEIR SCIDOCS 的 25,657 篇候选论文中检索 1,000 个英文标题。沿用 SQLite FTS5 BM25 和原分词。每个查询以 OR 匹配，排除自身，按文档 ID 打破同分。前十包含任一正标注即为命中。按查询 ID 配对，正值表示命中数增加。

这是一项探索性补测。已知完整摘要下重复标题净增 6 条，单次标题下截短摘要净减 35 条。LabPilot 从三组已知配置中找到缺失组合，评分前固定交互差、方向和门槛。没有引入新测试集。

旧表已提供单次标题配完整摘要 [\[3\]](https://github.com/hhaotai/LabPilot/blob/95f973ff4ed8542884113e7e4827ace80b665c0b/examples/title-study/paired.csv)、三次标题配完整摘要 [\[4\]](https://github.com/hhaotai/LabPilot/blob/95f973ff4ed8542884113e7e4827ace80b665c0b/examples/title-study/paired.csv)、单次标题配短摘要 [\[5\]](https://github.com/hhaotai/LabPilot/blob/95f973ff4ed8542884113e7e4827ace80b665c0b/examples/title-study/paired.csv)。新增索引将同一标题连续放置三次，再接摘要开头至多 36 个分词。先检索全部查询，再连接相关性标签。

在完整摘要（full）与短摘要（truncated）两种条件下，分别将三次标题作为候选，一次标题作为参照。用短摘要的净变化减去完整摘要的净变化，得到交互差 D（contrast）。

仅当重复标题带来的净变化在两种摘要范围之间相差超过 10 条，才优先在独立语料复查交互。这里的门槛表示实际差异。

## 实验结果

| 比较 | 样本量 | 候选 | 参照 | 新增 | 丢失 | 净差 | 百分点 | p 值 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| full | [1000](../study/history/000002.json) | [489](../study/history/000002.json) | [483](../study/history/000002.json) | [23](../study/cells.csv#L28) | [17](../study/cells.csv#L37) | [+6](../study/history/000002.json) | [+0.60](../study/history/000002.json) | [0.4296](../study/history/000002.json) |
| truncated | [1000](../study/history/000003.json) | [459](../study/history/000003.json) | [448](../study/history/000003.json) | [36](../study/cells.csv#L19) | [25](../study/cells.csv#L3) | [+11](../study/history/000003.json) | [+1.10](../study/history/000003.json) | [0.2](../study/history/000003.json) |

候选与参照列为同一批样本中得分为 1 的数量。p 值来自各行的双侧精确 McNemar 检验，未作多重比较校正。它们依赖配对单位之间的独立性，不检验行间的差异。

contrast　记录值为 5，对应预定结果「绝对值不超过 10」。

短摘要条件下，命中数由 [448](../study/history/000003.json) 上升到 [459](../study/history/000003.json)。其中 [36](../study/cells.csv#L19) 个查询从未命中变成命中，另有 [25](../study/cells.csv#L3) 个查询丢失命中。按查询 ID 的 SHA-256 排序后，前后两半的 D 分别为 [6](../study/runs/3ae55fd483c05a51/result.json#L13) 和 [-1](../study/runs/3ae55fd483c05a51/result.json#L14) 条，方向并不一致。

## 竞争解释与反证

若截短摘要后重复标题能补偿缺失的主题信息，短摘要上的净增应比完整摘要多超过 10 条。这一预测与 contrast 的读数冲突。

若重复标题的实际作用对摘要范围不太敏感，两组净变化相差至多 10 条。目前与观察相容。

若摘要变短后标题原本就占更大比重，继续重复可能挤压摘要线索，净变化应比完整摘要少超过 10 条。这一预测与 contrast 的读数冲突。

## 讨论与局限

同一份表回答了两个不同的问题。短摘要上多命中 [11](../study/history/000003.json) 条，说明这组查询中存在局部改善。扣掉完整摘要上已有的 [6](../study/history/000002.json) 条净增，才得到需要判断的 [5](../study/runs/3ae55fd483c05a51/result.json#L11) 条交互差。即使重复标题，短摘要的命中总数仍低于原始索引的 [483](../study/history/000002.json) 条。仅凭这一组比较，没有理由截掉摘要以换取标题权重。

旧研究已使用这批查询。结果受英语分词、引文标注和单列 BM25 限制。未越过门槛无法证明两个效应等价。

两个分半共享候选语料，不能视作独立复现。重复文本会同时改变词频和长度归一化，现有结果不能分离两者的贡献。

## 结论

重复标题在短摘要下看似更有用，但两种摘要条件下的净增只相差 5 条，未越过 10 条的复查门槛。现阶段保留一次标题和完整摘要。

在预先留出的独立语料上，若同口径交互差的绝对值超过 1 个百分点，再复核标题权重与摘要长度。

## 参考文献与数据来源

**[1]** Arman Cohan, Sergey Feldman, Iz Beltagy, Doug Downey et al. (2020). [SPECTER: Document-level Representation Learning using Citation-informed Transformers](https://aclanthology.org/2020.acl-main.207/) · ACL Anthology，Abstract，介绍 SciDocs 的句子

**[2]** Nandan Thakur, Nils Reimers, Andreas Rücklé, Abhishek Srivastava et al. (2021). [BEIR: A Heterogenous Benchmark for Zero-shot Evaluation of Information Retrieval Models](https://arxiv.org/abs/2104.08663v4) · arXiv v4，Abstract，数据集范围和 BM25 结论

**[3]** [paired.csv 的 original 列，全部 1000 条查询](https://github.com/hhaotai/LabPilot/blob/95f973ff4ed8542884113e7e4827ace80b665c0b/examples/title-study/paired.csv)

**[4]** [paired.csv 的 boost 列，全部 1000 条查询](https://github.com/hhaotai/LabPilot/blob/95f973ff4ed8542884113e7e4827ace80b665c0b/examples/title-study/paired.csv)

**[5]** [paired.csv 的 short 列，全部 1000 条查询](https://github.com/hhaotai/LabPilot/blob/95f973ff4ed8542884113e7e4827ace80b665c0b/examples/title-study/paired.csv)

## 复核原始证据

[研究方案](../study/plan.json) · [段落与证据索引](evidence.json) · [LaTeX 源稿](paper.tex) · [BibTeX](references.bib)

- **full**　[完整配对表](../study/cells.csv) · [新增样本](../study/cells.csv#L28) · [丢失样本](../study/cells.csv#L37)
- **truncated**　[完整配对表](../study/cells.csv) · [新增样本](../study/cells.csv#L19) · [丢失样本](../study/cells.csv#L3)
- **contrast**　[/delta](../study/runs/3ae55fd483c05a51/result.json#L11) · [执行收据](../study/runs/3ae55fd483c05a51/receipt.json)

该初稿依据固定版本生成。表格与绑定字段可复算，文字解释和引文含义须由作者核准。
