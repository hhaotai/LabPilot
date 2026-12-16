# 讨论能提高准确率吗？

在同一批 200 道 MMLU-Pro 题上，三个 Qwen3-8B 代理经过三轮同伴讨论或自行修订。以下数字按第三轮投票另行复算，平票取字母序最小的选项。

关闭思考时，讨论减自修为 +4.00 个百分点。开启思考时，讨论减自修为 −4.50 个百分点。

开启思考时，共有 124 题起始选项逐槽相同。其中仅讨论答对 2 题，仅自修答对 1 题。另有 101 题两边都对，20 题两边都错。只数后两类会漏掉有分歧的题。

公开轨迹没有完整初稿。已有记录不足以把差异归因于同伴消息。

基于 Xin Li、Mengbing Liu、Chau Yuen 的 [DebateLedger 开放记录](https://huggingface.co/datasets/XINLI1997/DebateLedger/tree/6ec187b1f2cddfd6e129b444a2e6ea9c17385f4f) 的独立配对与复算。[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)　·　[方法和出处](README.md)
