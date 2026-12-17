# 真实研究：首篇论文值得用来扩展下一次检索吗？

[首页](../../README.md) · [事前方案](PROTOCOL.md) · [结构化计划](plan.json) · [逐项统计](result.json) · [数据许可](NOTICE.md)

**结论先行：保留原查询。** 在 BEIR SCIDOCS 的 1,000 条英文标题查询上，从排名第一的论文抽取最多 3 个新词重新检索（Hit@10），虽然比等词数错配对照多命中 **27** 条，但比直接用原查询**少命中 31 条**，且前后两半结果一致。

![SCIDOCS paired retrieval results](../../docs/assets/scidocs.svg)

## 为什么做这个实验

在写 LabPilot 的本地文献检索（[literature.py](../../labpilot/literature.py)）时，我们想决定一件具体的产品事：是否默认启用“读完首篇论文，取 3 个新词再检索一次”？

如果只对比「首篇扩词」和「随机/错配扩词」，容易得出“首篇扩词有效（+27）”的误判；只有同时放回用户原本就在用的「原查询」，才能分清究竟是**首篇带来了新信息**，还是**错配扩词伤害了检索**。

实验的完整规则、停用词表、切分方式与采用门槛在评分前通过 [公开提交](https://github.com/hhaotai/LabPilot/commit/f9a7ae186aad03c1546c29e8bb61cc06331d0aa8) 固化在 [PROTOCOL.md](PROTOCOL.md) 与 [plan.json](plan.json) 中（未经第三方预注册，属于探索性二次分析）。

## 结果与反例

按查询 ID 的 UTF-8 SHA-256 十六进制升序切分为前后各 500 条，共享全部 25,657 篇候选论文（排除查询自身 ID，SQLite FTS5 BM25，Hit@10）。998/1,000 条查询成功追加了 3 个词（前半 498 条，后半 500 条）。

| 批次 | 查询数 | 原查询 | 首篇扩词 | 错配扩词 | 相比原查询（增 / 失） | 相比错配（增 / 失） |
|---|---:|---:|---:|---:|---:|---:|
| 前半 | 500 | **244** | 229 | 222 | **−15**（+20 / −35） | **+7**（+35 / −28） |
| 后半（规则不变） | 500 | **239** | 223 | 203 | **−16**（+17 / −33） | **+20**（+34 / −14） |
| 合计 | 1,000 | **483** | 452 | 425 | **−31**（+37 / −68） | **+27**（+69 / −42） |

### 两种方向的代表查询 ID

- **相比原查询**
  - 前半：首条新增命中 `fe5cc6e84dc223580c0e1729614cfaa8320c5728` · 首条丢失命中 `ca464085b3da330f2ea895543a78c446a3af1bb6`
  - 后半：首条新增命中 `13c47ed140cc36191678a48b3115939cd0aa8314` · 首条丢失命中 `23a7c8d9f142184d28e56b0751e172fef6539275`
- **相比错配扩词**
  - 前半：首条新增命中 `16a8e0646724f730eb52216f9bc1284ddb630fd6` · 首条丢失命中 `2cd7c3ed5a06c461b259694376820dcfcfbe94a9`
  - 后半：首条新增命中 `f754cab548f2c209ea7d932084ef768b92b27614` · 首条丢失命中 `9c7bdd21ccc7a0e395af63cc584dfd780d43e51b`

### 五种事前预期如何缩小到一种

1. `original`（前半 vs 原查询，−15）：`5 → 2`，排除 `repeat`、`fragile`、`length`，剩下 `relative`、`neither`。
2. `placebo`（前半 vs 错配，+7）：`2 → 1`，排除 `neither`，仅剩 `relative`（前半胜过错配但未胜过原查询）。
3. `second`（后半双对照较小值，−16）：`1 → 1`，与 `relative` 保持一致，未达到默认采用门槛。

## 局限与重开条件

- **适用范围**：仅限英文标题检索、SQLite FTS5 BM25、本方案的简单取词规则与 Hit@10。
- **未测内容**：不评估语义检索（如 dense retrieval）、大模型重写查询、经典 RM3/Rocchio 伪相关反馈，也不能判定命中的引用是否支持某条具体主张。
- **重开条件**：如果更换扩词算法、引入阅读量控制或切换检索后端，应在新查询集上重新与同等阅读量的原查询和错配对照比较。

## 从公开语料复算

### 1. 离线回放决策过程（无需下载语料）

```bash
python -X utf8 -m labpilot demo research --save-to artifacts/studies/search
python -X utf8 -m labpilot next artifacts/studies/search
```

### 2. 从 Hugging Face 固定版本重新检索并核对摘要

需要额外安装 `duckdb==1.4.4` 读取 Parquet 文件，以及带 SQLite FTS5 的 Python 3.10+。脚本会校验 [plan.json](plan.json)、[PROTOCOL.md](PROTOCOL.md) 与三个上游公开文件的 SHA-256，并与 [result.json](result.json) 逐项比对。

```bash
python scripts/scidocs.py --fetch --out artifacts/scidocs-repro
```

- 仅查看前半 500 条：加 `--first-only`。
- 公开文件缓存在 `artifacts/public/scidocs-hf/`（已被 `.gitignore` 忽略），原始摘要与完整标注不会打包进仓库。详见 [NOTICE.md](NOTICE.md)。
