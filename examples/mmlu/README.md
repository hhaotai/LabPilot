# 评分器改了，什么时候可以停止复查？

假设旧报告声称“这次改动对 A、B 分差的影响不超过 0.4 个百分点”。研究者把汇总方式从每题等权改成每学科等权，原承诺还能沿用吗？

从仓库根目录运行以下命令。0.4 是为演示预先选择的容忍值。

```bash
python -m labpilot mmlu-impact examples/mmlu/mmlu-review.csv --within-group --weight micro --tolerance-pp 0.4
python -m labpilot mmlu-impact examples/mmlu/mmlu-review.csv --within-group --weight macro --tolerance-pp 0.4
```

| 权重 | 两模型分差变化的绝对值上界（百分点） | 当前行动 |
|---|---:|---|
| 每题等权 | 0.3632 | 给定假设下可以保证不超限 |
| 每学科等权 | 0.4386 | 现有上界不足以保证不超限，先找回高权重题目的旧回答 |

**这两个数字是条件上界。没有测量真实模型的改分。** 只使用固定版本的 MMLU 生成式任务。原始题目、目标、模型回答和其余评测流程都保持不变。

## 前提为何重要

[EleutherAI #4509](https://github.com/EleutherAI/lm-evaluation-harness/issues/4509) 讨论了一条文字回退路径。例如删除标点后，`5` 和 `-5` 可能映射到同一字符串。命中字母答案时不一定会走这条路径。

[Eli Saul Florez Perez 的公开调查](https://github.com/elisaul77/lmeval-mcq-collision-census/tree/fdc60cea27d70f09cec93d6aa59d1965bc64d0e8) 提供了固定测试划分 14,042 道题的分学科统计和碰撞行号。有 82 题发生选项碰撞，其中 51 题的正确选项处于碰撞组。这里以这 51 题是全部可能改分项为前提。

- 默认允许候选题上两模型任意翻转二元分数。每题的分差最多变化 2。
- `--within-group` 进一步要求只在**原来命中的同一组内**重新分配字母。旧解析器固定选择组中最后一个字母。如果它等于正确答案，两个模型在这道题上都只能失分或不变。反之只能得分或不变。两个变化相减，每题的分差最多变化 1。
- 改动若影响提取范围、匹配顺序、原输入或其他题目，上述前提需要重建。不能用这个例子背书整个 [PR #4522](https://github.com/EleutherAI/lm-evaluation-harness/pull/4522)。

可加 `--harness /path/to/lm-evaluation-harness`，对照[固定指纹](https://github.com/elisaul77/lmeval-mcq-collision-census/blob/fdc60cea27d70f09cec93d6aa59d1965bc64d0e8/census/config_frozen.json) 核对旧提取器和任务模板，统一换行后使用 SHA-256。这两处匹配仍不能证明数据、分支和运行环境相同。

## 为什么先核对三题

按题等权时，分差变化的绝对值至多 `100 × 51 / 14042`。按学科等权时，先算每一学科候选题所占比例，再对 57 个比例平均并乘 100。后者给小规模学科的单题更大权重。

候选队列按每题最大影响降序排列，相同权重按学科名和组内行号排序。抽象代数有 100 题，行号 16、40、87 每题最多贡献约 0.01754 个百分点。**如果三题核实后的分差变化都为零**，剩余上界降到约 0.3860，可以满足 0.4 的容忍要求。若实际有变化，必须根据变化的方向继续计算。

可通过 `--checked checked.csv` 传入已复核的两模型新旧二元得分。每行需要真实来源，且只能使用上游固定划分中的学科内行号。表头如下。

```csv
subject,row,a_old,a_new,b_old,b_new,reference
```

工具不会自动验证 `reference` 内容。用原题和目标确认行号后，保存重评分数和证据位置。已审核样本的实际分差变化记作 `s`，剩余上界为 `r`，全部样本的分差变化落在 `[s−r, s+r]` 内。区间整体落在容忍范围内或完全在外时，可以停止。若方向与窄假设冲突，工具会拒绝继续使用该界限。

[派生统计](mmlu-review.csv) 只保留题号和统计量，来源为 [per_subject.csv 与 affected_questions.csv](https://github.com/elisaul77/lmeval-mcq-collision-census/tree/fdc60cea27d70f09cec93d6aa59d1965bc64d0e8/results)。[MIT 许可与归属](NOTICE.txt)。
