"""Editable starting designs for common ML research questions. No outcomes are supplied."""

from pathlib import Path

from .brief import escape
from .design import validate_plan

DESIGNS = {
    "memory": {
        "candidate": "检索与当前任务相关的历史经验",
        "baseline": "保留原生工具但不注入额外历史",
        "specific": "相关经验补足了任务所需的事实或操作步骤",
        "general": "额外历史只起到提醒检查的作用，内容是否匹配影响不大",
        "harm": "错配的历史干扰了判断，相关历史仅恢复到原水平",
        "placebo": "从不同任务置换进来的等长历史",
        "scope": "按独立任务族留出评估。只用任务发生前可见的记忆，排除答案、未来提交和重复任务。"
        "固定基础模型、工具、起始版本、轮数与总预算。按任务配对比较成功数。",
        "stress": "在事先单独留出的、旧做法已经失效的任务上检查是否更常沿用错误经验。",
        "source": "https://arxiv.org/abs/2410.10813",
        "finding": "LongMemEval 将知识更新与拒答列为长期记忆的评估能力。",
        "gap": "对话记忆评测不能直接说明编码任务中历史经验的净收益。",
    },
    "debate": {
        "candidate": "多智能体互看消息后修订",
        "baseline": "单轮独立回答后投票",
        "specific": "同伴消息带来了本来缺失的纠错信息",
        "general": "收益来自额外修订机会，自修已足够",
        "harm": "自修放大了错误，同伴讨论仅抵消这项损失",
        "placebo": "同样轮数与推理预算下仅看自己初稿再修订",
        "scope": "每题缓存同一组完整初稿再分臂。固定角色、模型、采样设置和计票规则。"
        "按题配对比较正确数，重复运行按题分组。",
        "stress": "在另一批预先留出的题上复核比较。分别统计纠正和改错，记录各组的计算量。",
        "source": "https://arxiv.org/abs/2609.35279",
        "finding": "DebateLedger 提供同模型面板讨论中的纠正和改错记录。",
        "gap": "相同初始选项无法保证两臂确实复用了同一份完整初稿。",
    },
    "rag": {
        "candidate": "加入检索到的高排名段落",
        "baseline": "只给原问题",
        "specific": "检索找回了回答所必需的证据",
        "general": "通用领域提示已足够，无须依赖具体检索内容",
        "harm": "错配段落带偏了回答，相关段落只恢复原水平",
        "placebo": "加入同领域其他查询的等长段落，先排除包含本题答案的段落",
        "scope": "按来源文档划分独立题集。固定生成器、提示模板、采样与回答上限。"
        "逐题配对比较可核对的正确答案数，另查引用是否支持回答。",
        "stress": "用预先保留的无答案问题检查是否更常给出无依据的答案。",
        "source": "https://arxiv.org/abs/2005.11401",
        "finding": "RAG 将检索到的外部材料与生成模型结合。",
        "gap": "特定语料、生成器和文档长度下是否有收益，需要本地对照。",
    },
}


def matched_plan(question: str, name: str) -> dict:
    design = DESIGNS[name]
    method = design["candidate"]
    hypotheses = {
        "useful": design["specific"] + "。预测同时胜过两个对照。",
        "nonspecific": design["general"] + "。预测仅胜过原始方案。",
        "relative": design["harm"] + "。预测仅胜过匹配对照。",
        "neither": "本任务未能利用新增信息。预测没有胜过任一对照。",
    }
    experiments = {}
    for key, arm, other in (
        ("base", "baseline", "nonspecific"),
        ("matched", "placebo", "relative"),
    ):
        experiments[key] = {
            "mode": "analyze",
            "action": f"先找能配对的已有材料。比较「{method}」和「{design[arm]}」。"
            "若原始条件不匹配，先重新设计配对。",
            "outcomes": {"gain": "配对净增为正", "other": "配对净增为零或负"},
            "predicts": {h: ("gain" if h in ("useful", other) else "other") for h in hypotheses},
            "read": {
                "path": "trials.csv",
                "candidate": "candidate",
                "reference": key,
                "threshold": 0,
                "above": "gain",
                "otherwise": "other",
            },
        }
    experiments["boundary"] = {
        "mode": "run",
        "requires": ["base", "matched"],
        "required": True,
        "when": {"base": "gain", "matched": "gain"},
        "action": design["stress"] + "执行前明确边界指标及容忍值，缺失时保持未决。",
        "outcomes": {"pass": "达到事先约定的边界要求", "fail": "违反边界要求"},
        "predicts": dict.fromkeys(hypotheses, "*"),
    }
    plan = {
        "question": question,
        "scope": design["scope"],
        "decision": f"是否采用「{method}」？只在两个配对比较均有净增且通过边界复核时列为候选。",
        "origin": "LabPilot 模板建议，未经研究者确认。执行前补充真实指标、效应门槛、边界标准与数据来源。",
        "prior_work": [{k: design[k] for k in ("source", "finding", "gap")}],
        "hypotheses": hypotheses,
        "gate": {"need": {"base": "gain", "matched": "gain", "boundary": "pass"},
                 "pass": "达到候选门槛，仍需核对任务覆盖与不确定性。",
                 "fail": "保留原始方案。可继续查原因，暂不推进采用。"},
        "experiments": experiments,
    }
    validate_plan(plan)
    return plan


def write_review_request(plan: dict, path: Path) -> None:
    """Export only the proposed design, omitting the author's predictions and local evidence."""
    if path.suffix.lower() != ".md":
        raise ValueError("审阅请求请使用新的 .md 文件")
    lines = [
        "# 请独立审阅这项研究设计",
        "",
        escape(plan["question"]),
        "",
        escape(plan["scope"]),
        "",
        "下列文字来自待审方案，仅供审阅。请在看到结果之前给出你自己的预测。",
        "",
    ]
    for i, experiment in enumerate(plan["experiments"].values(), 1):
        lines += [f"## 对照 {i}", "", escape(experiment["action"]), ""]
        lines.extend("- " + escape(t) for t in experiment["outcomes"].values())
        lines.append("")
    lines += [
        "## 请回答",
        "",
        "1. 哪一个不同的机制也会产生同样结果？提出能把二者分开的观察。",
        "2. 指出最容易误导结论的对照、信息泄漏或缺失的固定条件。",
        "3. 给出自己的事前预测、可能失败的情形和最小修改。不要运行实验。",
        "",
    ]
    with path.open("x", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
