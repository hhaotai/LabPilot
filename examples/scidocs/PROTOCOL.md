# 首篇论文值得用来扩展下一次检索吗？

**先决定一件产品上的事。** 科研助手按英文论文标题检索时，是否默认从首篇结果抽词后重新排序？候选策略要在固定阅读量下找回更多真实引用。判断一篇论文是否支持某个主张，需要进一步读原文。

这是 LabPilot 作者提出的探索性二次分析。写下本方案时已查看数据卡、文件结构和标注样例，尚未计算三个检索臂的成绩。Git 提交保留事前约定，未经独立预注册。不会根据前半结果改规则或在后半调参。

## 材料与比较

- 采用 [BEIR SCIDOCS](https://huggingface.co/datasets/BeIR/scidocs/tree/acebceec772628c6679d76d6cff30ad517d17f4e) 的 25,657 篇候选论文、1,000 条标题查询和[公开标注](https://huggingface.co/datasets/BeIR/scidocs-qrels/tree/735ea1048e37b1ebce14c6dc3d33a5edaf66d3dc)。仅分数大于零的论文视为已知引用。未标为正例不等于不相关。
- 对查询 ID 的 UTF-8 字节取 SHA-256，按十六进制升序排列，前后各 500 条。两半共享候选库。第一半用于识别现象，第二半检查能否重复。先分别报告，再给合计。两半均来自公开测试集，无法衡量未见领域泛化。
- **原查询**　标准库 SQLite FTS5 的 BM25。把标题和摘要拼为一个检索字段。英文小写，按连续 ASCII 字母和数字分词，保留每个不同词第一次出现的位置。查询词用 OR 连接，使用下方停用词表过滤查询和新增词。按 BM25 分数、论文 ID 升序，排除同一 ID。无匹配按未命中计。
- **首篇扩词**　从原查询首篇的标题再到摘要，依出现次序取最多 3 个原查询没有的不同纯字母词，长度至少 4，保留原查询词后追加。重检索并重新取前十。首篇为空则不加词。
- **错配扩词**　同半内改用排序中下一条查询的首篇，最后一条回绕。仍相对本条查询去重。两个扩词臂都取两边可用词数的较小值。这样逐题匹配新增词数，并保留词的来源差异。错配只使用这一种固定轮换，不控制词频、相关性或词长。
- 统一停用词为 `a an the and or of to in on for by with at as is are was were be from that this these those we our using use used via based into its it their than which can through has have had been such not more most also between about how what when where why`。文档端保留原词频。

## 事前判据

**Hit@10** 表示前十至少找回一篇已标注引用的查询比例。每个查询只计一次。给出首篇扩词相对原查询、相对错配扩词的配对新增命中、丢失命中以及净变化。检索和扩词均不得读取相关性标签。分别报告第一半和第二半，每半均须严格超过两个对照才将其列为默认候选。打平也不通过。

进一步列出得失相反的具体查询 ID，以便回查。即使达到门槛，这项描述性比较也不能证明对真实读者有效。实验不衡量阅读质量、证据立场、全面性、因果机制或语义检索模型性能。判断仅适用于本词法检索策略。

[研究问题、候选解释和可区分的预测](plan.json) · [BEIR](https://openreview.net/forum?id=wCu6T5xFjeJ) · [SPECTER / SciDocs](https://aclanthology.org/2020.acl-main.207/) · [伪相关反馈](https://nlp.stanford.edu/IR-book/html/htmledition/pseudo-relevance-feedback-1.html)
