"""Human-readable, linked research handoff for a local editor or GitHub."""

from __future__ import annotations

import html
import os
import re
from pathlib import Path
from urllib.parse import quote

from .render import STATUS, TRANSFER, WEIGHTS, gap
from .study import Study, local_file


def escape(text: str) -> str:
    return re.sub(r"([\\|*_~\[\]#\x60])", r"\\\1", html.escape(text, quote=False))


def _link(path: Path, target: Path, title: str, line: int | None = None) -> str:
    try:
        relative = Path(os.path.relpath(path, target.parent)).as_posix()
    except ValueError:
        return escape(title)
    fragment = f"#L{line}" if line else ""
    return f"[{escape(title)}]({quote(relative, safe='/.-_')}{fragment})"


def _summary(result: dict) -> str:
    obs, changes = result.get("observed"), result.get("changes")
    if result.get("blocked"):
        return "保留历史记录。当前证据不完整，先补齐缺口。"
    if result["plan"]["transfer"] == "review_needed":
        return "可以描述当前记录。沿用原结论前还有条件需要核对。"
    if changes and changes["rule_changes_old_decision"]:
        if changes["observations_change_new_decision"]:
            return "单改汇总口径会改变原判定，更新观测后判定又变了。请分开报告两项影响。"
        if obs["status"] == "undecided":
            return "新口径下证据不足。旧数字仍可按原口径引用。"
        return (
            f"{WEIGHTS[obs['weight']]}时，分差为 {gap(obs[obs['weight']])} 个百分点，"
            f"{STATUS[obs['status']]}当前门槛。旧数字仍可按原口径引用。"
        )
    if changes and changes["decision_changed"]:
        return "原判定随观测变化。保留历史数字，按当前条件重新表述。"
    if obs["weight_sensitive"]:
        return "结论取决于如何为各组加权。请先确定要代表的目标总体。"
    return "当前记录足以描述所见差异。要解释差异的原因仍需独立对照。"


def write_handoff(study: Study, result: dict, out: Path) -> None:
    """Write once. All links are relative and only point at the declared sources."""
    target = out.parent.resolve() / out.name
    if target.suffix.lower() != ".md":
        raise ValueError("交接单请使用 .md 后缀")
    spec, plan = result["study"], result["plan"]
    refs = result.get("evidence", [])
    head = result["baseline"]
    observed = result["observed"]
    lines = [
        f"# {escape(spec['question'])}",
        "",
        f"**{TRANSFER[plan['transfer']]}**　{_summary(result)}",
        "",
        f"A 为 {escape(spec['runs'][0]['name'])}，B 为 {escape(spec['runs'][1]['name'])}。",
        "",
        "## 判定依据",
        "",
    ]
    if head or observed:
        lines += [
            "| 观测 | 汇总方式 | A − B（百分点） | 严格门槛 | 判定 |",
            "|---|---|---:|---:|---|",
        ]
        for name, obs in (
            (
                "初始对照" if head and not head["record"]["parent"] else "所选对照",
                head["observed"] if head else None,
            ),
            ("本次复核", observed),
        ):
            if obs:
                key = obs["weight"]
                lines.append(
                    f"| {name} | {WEIGHTS[key]} | {gap(obs[key])} | "
                    f"> {obs['margin_pp']:g} | {STATUS[obs['status']]} |"
                )
        lines.append("")
    if head and head["study"]["question"] != spec["question"]:
        lines += [f"原问题为“{escape(head['study']['question'])}”", ""]
    if observed:
        c = observed["counts"]
        lines += [
            (
                f"可见 {c['n']} 项，配对 {observed['paired_n']} 项，分为 {observed['groups_n']} 组。"
                f"仅 A 成功 {c['a_only']} 项，仅 B 成功 {c['b_only']} 项。"
            ),
            "",
        ]
        if observed["coverage"] != "count_matches":
            lines += ["两侧日志是否覆盖全部预期样本尚待核对。", ""]
        if observed["switch_at_macro_share"] is not None:
            lines += [
                (
                    f"从样本等权向组等权线性过渡时，到 "
                    f"**{observed['switch_at_macro_share']:.2%}** 处触及判定门槛。"
                ),
                "",
            ]
        for group in observed["groups"]:
            if group["group"] in observed["leave_one_out_changes"][:3]:
                lines += [
                    (
                        f"暂时去掉 **{escape(group['group'])}** 的 {group['n']} 项后，"
                        f"分差为 **{group['without_gap_pp']:+.4f}** 个百分点，判定改变。"
                        "这项分析只用于识别敏感性，正式结果保留该组。"
                    ),
                    "",
                ]
    if result.get("blocked"):
        lines += [f"**待补证**　{escape(result['blocked'])}", ""]
    for reason in plan["reasons"]:
        if reason.startswith(("汇报规则改变", "ARIS 记录为")):
            continue
        lines += [escape(reason), ""]
    if result.get("aris"):
        signals = result["aris"]
        lines += [
            (
                f"ARIS 结论状态为 {escape(signals['status'])}。"
                f"需复核的关系有 {signals['alert_count']} 条。"
            ),
            "",
        ]
    for change in (result["changes"] or {}).get("watch", [])[:8]:
        item = change["spec"]
        path = item["path"]
        link = _link(local_file(study.root, path), target, path)
        lines += [f"- {item['role']} · {link} · {change['status']}"]
    if refs:
        lines += ["", "## 可回查的原始行", "", "| 样本 | A | B |", "|---|---|---|"]
        for ref in refs[:5]:
            cells = [escape(ref["id"])]
            for side in ("a", "b"):
                row = ref[side]
                if row is None:
                    cells.append("缺失")
                    continue
                path, number = row["path"], row["line"]
                link = _link(
                    local_file(study.root, path), target, f"{path} · 第 {number} 行", number
                )
                score = str(row["logged_score"])
                if row["score"] != row["logged_score"]:
                    score += f" → 重评 {row['score']}"
                cells.append(f"{score}　{link}")
            lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "## 哪些还不能断言", "", escape(spec["scope"]), ""]
    for key, title in (
        ("hypothesis", "待证解释"),
        ("alternative", "备选解释"),
        ("falsifier", "反证条件"),
    ):
        if key in spec:
            lines.append(f"- **{title}**　{escape(spec[key])}")
    lines += [
        "",
        "这些观测不能单独证明因果关系或统计显著性。",
        "",
        "## 下一步",
        "",
        f"**{escape(plan['next']['action'])}**",
        "",
        escape(plan["next"]["observe"]),
        "",
        escape(plan["next"]["decision_rule"]),
        "",
    ]
    for item in plan["also_check"]:
        lines += [f"- {escape(item['action'])}"]
    lines += ["", "---", "", "LabPilot　·　" + _link(study.path, target, "研究声明")]
    if head:
        lines[-1] += f"　·　对照指纹 \x60{head['record']['revision'][:12]}\x60"
    for row in (result["provenance"] or {}).get("runs", []):
        lines += ["", f"{escape(row['path'])}　SHA-256　\x60{row['sha256']}\x60"]
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write("\n".join(lines) + "\n")
