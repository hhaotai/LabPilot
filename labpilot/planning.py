"""Rules produce a small discriminating observation, never a job submission."""

from __future__ import annotations


def step(kind: str, action: str, observe: str, branch: str) -> dict:
    return {"kind": kind, "action": action, "observe": observe, "decision_rule": branch}


def plan(report: dict, changes: dict | None) -> dict:
    """Reason about applying an observation separately from its numeric truth."""
    transfer = "first_observation" if changes is None else "carry"
    reasons = []
    checks = []
    counts = {}
    roles = set()
    if changes:
        fields = set(changes["spec_fields"])
        counts = changes["runs"]["counts"]
        if "replay" in fields:
            transfer = "recalculate"
            reasons.append("重评改变了合并数字逗号与投票的顺序。解析失败票和平票顺序保持不变。")
        if "rule" in fields:
            transfer = "recalculate"
            reasons.append("汇报规则改变，旧记录已按新规则重算。")
        if changes["rule_changes_old_decision"]:
            reasons.append("即使逐项观测完全固定，仅改变规则也会改变原判定。")
        if (
            "replay" in fields
            and "measure" not in fields
            and changes["observations_change_new_decision"]
            and not changes["runs"]["changed_files"]
        ):
            reasons.append("原始文件未变，只改计票就改变了判定。这不能证明模型的推理能力变化。")
        elif changes["observations_change_new_decision"]:
            reasons.append("在今天的规则下，新旧观测给出了不同判定。")
        if fields & {"question", "hypothesis", "alternative", "falsifier", "scope", "runs.name"}:
            reasons.append("原问题、适用范围或比较对象有变，不能把今天的问题当作最初主张。")
            checks.append(
                step(
                    "check_scope",
                    "并列核对原问题与新问题，标明调整时间和理由。",
                    "两次比较是否仍在回答同一研究问题？",
                    "问题变了就单列新结论，保留原判定。",
                )
            )
        if "measure" in fields:
            reasons.append("指标、任务版本、过滤器或样本总数声明有变。")
            roles.add("data")
        for item in changes["watch"]:
            if item["blocks"]:
                roles.add(item["spec"]["role"])
            else:
                reasons.append(f"{item['spec']['path']} 变化在声明的字段或启用分支之外。")
        if any(c in counts for c in ("added", "removed", "group", "doc", "target")):
            roles.add("data")
        if any(c in counts for c in ("prompt", "request")):
            roles.add("input")
        if "score" in counts:
            if changes["runs"]["fixed_outputs_verified"]:
                reasons.append(
                    "相同的题目、目标、请求与回答指纹下，逐题分数变了。优先定位评分阶段。"
                )
                if not roles:
                    transfer = "recalculate"
            else:
                reasons.append("分数已变，现有材料不足以确认两次输入与回答完全相同。")
                if "response" not in counts:
                    roles.add("scorer")
        if changes["runs"]["changed_files"] and not counts:
            reasons.append("文件字节变了，已解析的题目配对、指纹和分数未变。")

    if report["coverage"] == "short":
        reasons.append("两份日志合起来仍缺少预期样本，分数仅描述可见部分。")
        checks.append(
            step(
                "restore_population",
                "先找回原始样本清单，核对缺失 ID 和分组。",
                "是否存在两次运行共同缺失的评价对象？",
                "找回缺失记录前，不报告全量结论。",
            )
        )
    if "data" in roles:
        checks.append(
            step(
                "align_data",
                "按原始题目 ID 核对样本集合、分组、版本与标准答案。",
                "是重排、重标注，还是新增输入？",
                "仅重排可重对齐，仅标签变化可重评，输入变更需另外比较。",
            )
        )
    if "input" in roles:
        checks.append(
            step(
                "compare_inputs",
                "对变更涉及的题核对格式化文本、特殊 token 与实际 token ID。",
                "模型实际收到的序列与生成参数是否相同？",
                "相同则继续用旧回答检查评分，不同则只对变更输入先做配对生成。",
            )
        )
    if "response" in counts:
        reasons.append("相同 ID 的回答指纹出现变化，不能把分数变化只归给评分器。")
        checks.append(
            step(
                "compare_outputs",
                "先看回答发生变化的 ID，核对模型版本、解码参数与种子。",
                "固定输入后，回答变化是否仍与版本相关？",
                "输入也变了先对齐输入，仅有生成差异时再设计配对对照。",
            )
        )
    if "training" in roles:
        checks.append(
            step(
                "trace_branch",
                "找运行时生效配置、执行分支和原始分组，先复算局部中间量。",
                "变更分支是否执行，且相同输入的中间量是否改变？",
                "未执行不据此重训，确有差异再设计固定其他变量的训练对照。",
            )
        )
    if "environment" in roles:
        checks.append(
            step(
                "trace_environment",
                "核对两次运行实际加载的包、模型修订和运行参数。",
                "依赖变化是否经过本任务执行的代码路径？",
                "若无交集则记录排除依据，否则先用最小输入复现。",
            )
        )
    if "scorer" in roles:
        already_changed = counts.get("score") and changes["runs"]["fixed_outputs_verified"]
        if already_changed:
            checks.append(
                step(
                    "verify_rescore",
                    "核对改变得分的原始行和实际使用的评分器版本。",
                    "新分数能否由同一批原回答和新评分规则复现？",
                    "能复现就按新规则重算并保留旧口径，否则继续追查运行来源。",
                )
            )
        else:
            checks.append(
                step(
                    "rescore_saved",
                    "保留原回答与标准答案，用两版评分器重评同一批输出。",
                    "哪些逐题得分改变，是否足以跨过原门槛？",
                    "能重评就先重算，不重新生成。缺原回答时先找回日志。",
                )
            )
    if report["recover_first"]:
        reasons.append("存在仅一侧有结果的样本，已按未知得分为 0 或 1 计算保守区间。")
        checks.append(
            step(
                "recover_pairs",
                "先找回对分差范围影响最大的缺失记录。",
                "补齐后，分差范围是否仍跨过阈值？",
                "区间已能决定问题时可报告有界结论，仍跨线再补下一项。",
            )
        )

    if checks:
        transfer = "review_needed"
    elif report["weight_sensitive"] or report["leave_one_out_changes"]:
        checks.append(
            step(
                "specify_population",
                "先确认目标总体是按样本还是按组计权，并核对影响最大的组。",
                "实际使用中的任务分布更接近哪种口径？",
                "口径已确定就只在该范围内报告，未知则并列报告两种结果，不删去不利组。",
            )
        )
    elif report["input"]["different_prompt_hash"]:
        checks.append(
            step(
                "separate_mechanisms",
                "归因前先检查两组提示词不同的样本。",
                "同一模型固定后，提示词变化还会影响结果吗？",
                "若要解释模型能力差异，需在相同输入条件下另做对照。",
            )
        )
    else:
        checks.append(
            step(
                "report_scope",
                "保留当前判定和适用范围，不为重复计算启动新任务。",
                "接下来是描述这批结果，还是要解释背后原因？",
                "描述已有结果可以停止，因果主张需要能区分备选解释的独立对照。",
            )
        )
    if not reasons:
        reasons.append("在已声明的条件和可见证据内计算。未声明的条件仍未知。")
    return {
        "transfer": transfer,
        "reasons": reasons,
        "next": checks[0],
        "also_check": checks[1:],
        "cause": "unestablished",
    }
