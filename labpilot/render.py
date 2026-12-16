"""Compact Chinese handoff. Stable machine-readable fields are available as JSON."""

from __future__ import annotations

WEIGHTS = {"micro": "按样本等权", "macro": "按组等权"}
STATUS = {"supported": "达到", "not_met": "未达到", "undecided": "证据不足"}
TRANSFER = {
    "first_observation": "首次观察",
    "carry": "可在原范围沿用",
    "recalculate": "按新条件重算",
    "review_needed": "暂缓外推",
    "blocked": "缺少可比证据",
}


def gap(view: dict) -> str:
    if view["gap_pp"] is not None:
        return f"{view['gap_pp']:+.4f}"
    lo, hi = view["bounds_pp"]
    return f"[{lo:+.4f}, {hi:+.4f}]"


def _headline(observed: dict) -> str:
    rule = observed["weight"]
    return (
        f"{WEIGHTS[rule]}，分差 {gap(observed[rule])} 个百分点，"
        f"{STATUS[observed['status']]}「A − B > {observed['margin_pp']:g}」"
    )


def _facts(observed: dict) -> list[str]:
    c = observed["counts"]
    rows = [
        (
            f"配对 {observed['paired_n']}/{observed['union_n']} 项，{observed['groups_n']} 组。"
            f"仅 A 得分 {c['a_only']}，仅 B 得分 {c['b_only']}，"
            f"同时得分 {c['both']}，同时失分 {c['neither']}。"
        )
    ]
    if observed["coverage"] == "unknown":
        rows.append("未声明预期总量。两侧都缺失的样本不可见。")
    if observed["coverage"] == "short":
        rows.append(f"比预期少 {observed['missing_both_n']} 项。以下只针对可见 ID 的并集。")
    for name, text in WEIGHTS.items():
        view = observed[name]
        scores = ""
        if view["a_pct"] is not None:
            scores = f"A {view['a_pct']:.4f}%   B {view['b_pct']:.4f}%   "
        rows.append(f"  {text}    {scores}分差 {gap(view)} 个百分点")
    if observed["switch_at_macro_share"] is not None:
        rows.append(
            f"从样本等权线性过渡到组等权，到 {observed['switch_at_macro_share']:.2%} 时触及门槛。"
        )
    for name in observed["leave_one_out_changes"][:3]:
        group = next(g for g in observed["groups"] if g["group"] == name)
        rows.append(
            f"逐组留一 · {name} 共 {group['n']} 项。暂去该组时分差 "
            f"{group['without_gap_pp']:+.4f}，判定会变。仅用于敏感性分析。"
        )
    if sensitivity := observed["score_sensitivity"]:
        rows.append(
            f"固定当前权重，最少翻转 {sensitivity['min_score_edits']} 个单侧 0/1 分数可改变判定。"
            "这是敏感性界限，不能据此认定评分有误。"
        )
    if observed["input"]["different_prompt_hash"]:
        rows.append(
            f"两侧有 {observed['input']['different_prompt_hash']} 项提示词指纹不同，归因需额外对照。"
        )
    for item in observed["recover_first"][:2]:
        rows.append(
            f"优先找回 {item['side'].upper()} 的 {item['id']}，"
            f"可将区间宽度缩小 {item['range_reduction_pp']:.4f} 个百分点。"
        )
    return rows


def ref_text(ref: dict) -> str:
    parts = [ref["id"]]
    for side in ("a", "b"):
        row = ref[side]
        source = f"{row['score']} @ {row['path']}:{row['line']}" if row else "缺失"
        if row and row["score"] != row["logged_score"]:
            source = f"原 {row['logged_score']} → 重评 " + source
        parts.append(f"{side.upper()} {source}")
    return "  ·  ".join(parts)


def render(result: dict) -> str:
    spec = result["study"]
    plan = result["plan"]
    lines = [
        f"LabPilot  /  {spec['id']}  ·  {TRANSFER[plan['transfer']]}",
        spec["question"],
        f"A  {spec['runs'][0]['name']}    B  {spec['runs'][1]['name']}",
        "",
    ]
    if base := result.get("baseline"):
        lines.append(f"原记录  {base['record']['revision'][:10]}  ·  {_headline(base['observed'])}")
        if base["study"]["question"] != spec["question"]:
            lines.append(f"原问题  {base['study']['question']}")
    if observed := result["observed"]:
        lines.extend([f"当前观测  {_headline(observed)}", *_facts(observed)])
    if result.get("blocked"):
        lines.append(f"待补证  {result['blocked']}")
    changes = result.get("changes")
    if changes and (changes["spec_fields"] or changes["runs"]["counts"]):
        matrix = changes["matrix"]
        lines.extend(
            [
                "",
                "拆开比较（分差，百分点）      原汇总规则   当前汇总规则",
                f"  原观测                  {gap(matrix['old_old']):>9}   {gap(matrix['old_new']):>9}",
                f"  当前观测                {gap(matrix['new_old']):>9}   {gap(matrix['new_new']):>9}",
            ]
        )
        for e in changes["runs"]["examples"][:3]:
            lines.append(
                f"  {e['side'].upper()} · {e['id']} · {', '.join(e['changed'])} "
                f"· 原行 {e['old_line']} → 当前行 {e['line']}"
            )
    if changes:
        for change in changes["watch"][:6]:
            w = change["spec"]
            lines.append(f"  {w['role']}  {w['path']}{w.get('pointer', '')}  ·  {change['status']}")
    lines.append("")
    lines.extend(plan["reasons"])
    lines.append(f"适用范围  {spec['scope']}")
    if spec.get("hypothesis"):
        lines.append(f"待证解释  {spec['hypothesis']}")
    if spec.get("alternative"):
        lines.append(f"其他解释  {spec['alternative']}")
    if spec.get("falsifier"):
        lines.append(f"反证条件  {spec['falsifier']}")
    lines.append("因果归因尚未确立。以上是对现有记录的描述。")
    if result["evidence"]:
        lines.append("")
        lines.extend("  " + ref_text(e) for e in result["evidence"][:3])
    lines.extend(
        [
            "",
            "下一步  " + plan["next"]["action"],
            "要区分  " + plan["next"]["observe"],
            "如何决定  " + plan["next"]["decision_rule"],
        ]
    )
    lines.extend("还要核对  " + item["action"] for item in plan["also_check"])
    return "\n".join(lines)
