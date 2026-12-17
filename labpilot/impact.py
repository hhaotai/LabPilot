"""A conditional stopping rule for the public MMLU choice-collision census."""

from __future__ import annotations

import csv
import io
from fractions import Fraction as Q
from pathlib import Path

from .study import digest, label

TABLE_SHA256 = "3d529d0935bd19f5b920fc707d8f191ac33bc89d0a95e2fb0bfa8e9f64d59c9d"

# The original frozen census pins these two baseline files. They do not certify
# the task data, a proposed patch, runtime flags or the rest of the harness.
BASE = {
    "lm_eval/filters/extraction.py": "eb976bb36d5d3e93faafe6d065678e24b4474e78cd4fce1e730e2b8f49b9fda0",
    "lm_eval/tasks/mmlu/flan_n_shot/generative/_mmlu_flan_generative_template_yaml": "09ca8f0fe2d60969b193d53c1136bc694f8caf8dae572f313daebab096800caa",
}


def census(path: Path) -> tuple[dict, dict]:
    raw = path.read_bytes().decode("utf-8-sig").replace("\r\n", "\n")
    if digest(raw.encode()) != TABLE_SHA256:
        raise ValueError("候选清单与随附 MMLU 调查版本不符，请先核对来源")
    sizes, direction = {}, {}
    for row in csv.DictReader(io.StringIO(raw)):
        name = row["subject"]
        sizes[name] = int(row["questions"])
        for sign, side in ((1, "gain"), (-1, "loss")):
            for value in row[f"possible_{side}_row_ids"].split():
                direction[name, int(value)] = sign
    return sizes, direction


def impact(
    table: Path,
    *,
    tolerance_pp: str,
    weight: str = "micro",
    within_group: bool = False,
    checked: Path | None = None,
    harness: Path | None = None,
) -> dict:
    """Bound the change in A-B, not the error rate or a population parameter."""
    try:
        tolerance = Q(tolerance_pp)
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError("请输入有限的容忍值（百分点）") from exc
    if not 0 <= tolerance <= 200 or weight not in ("micro", "macro"):
        raise ValueError("请提供有效的权重及 0 至 200 之间的容忍值")
    sizes, pending = census(table)
    total = sum(sizes.values())
    base_checks = {}
    if harness:
        for name, expected in BASE.items():
            source = harness / name
            base_checks[name] = (
                source.is_file() and digest(source.read_bytes().replace(b"\r\n", b"\n")) == expected
            )

    def unit(group):
        return Q(100, total if weight == "micro" else len(sizes) * sizes[group])

    # One direction of credit change per affected item yields |Δ(A-B)| ≤ 1.
    # When either binary score can change in either direction the bound is 2.
    width = 1 if within_group else 2
    shift = Q(0)
    checked_n = 0
    if checked:
        with checked.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, strict=True)
            if reader.fieldnames != [
                "subject",
                "row",
                "a_old",
                "a_new",
                "b_old",
                "b_new",
                "reference",
            ]:
                raise ValueError("复核表需要 subject,row,a_old,a_new,b_old,b_new,reference 七列")
            for row in reader:
                if None in row or None in row.values():
                    raise ValueError(f"复核表第 {reader.line_num} 行列数与表头不符")
                label(row["reference"], "reference")
                key = row["subject"], int(row["row"])
                if key not in pending:
                    raise ValueError(f"重复或不在调查清单内的样本 {key}")
                direction = pending.pop(key)
                scores = [row[k] for k in ("a_old", "a_new", "b_old", "b_new")]
                if any(x not in ("0", "1") for x in scores):
                    raise ValueError(f"复核表第 {reader.line_num} 行包含非二元得分")
                old_a, new_a, old_b, new_b = map(int, scores)
                a, b = new_a - old_a, new_b - old_b
                if within_group and min(a * direction, b * direction) < 0:
                    raise ValueError(f"{key} 的得分变化与组内重映射假设冲突。先核对改动影响范围")
                shift += (a - b) * unit(key[0])
                checked_n += 1
    queue = sorted(pending, key=lambda k: (-unit(k[0]), k))
    remaining = sum((width * unit(key[0]) for key in queue), Q(0))
    lo, hi = shift - remaining, shift + remaining
    if abs(shift) + remaining <= tolerance:
        decision = "within_tolerance"
    elif lo > tolerance or hi < -tolerance:
        decision = "outside_tolerance"
    else:
        decision = "inspect_responses"

    # Find the shortest prefix under a stated scenario. The new evidence can
    # change the signed offset in either direction, so this isn't a guarantee.
    residual = remaining
    first_stop = None
    if decision == "inspect_responses":
        for index, key in enumerate(queue, 1):
            residual -= width * unit(key[0])
            if abs(shift) + residual <= tolerance:
                first_stop = index
                break

    return {
        "scope": "mmlu_flan_n_shot_generative / test / frozen census, saved outputs only",
        "questions": total,
        "groups": len(sizes),
        "exposed": len(pending) + checked_n,
        "weight": weight,
        "assumption": "within_original_collision" if within_group else "only_51_can_change",
        "baseline_files_match": base_checks,
        "tolerance_pp": float(tolerance),
        "checked": checked_n,
        "signed_gap_change_from_checked_pp": float(shift),
        "gap_change_bounds_pp": [float(lo), float(hi)],
        "conditional_decision": decision,
        "if_next_gap_changes_are_zero_check_n": first_stop,
        "inspect_next": [
            {"subject": key[0], "row": key[1], "max_abs_pp": float(width * unit(key[0]))}
            for key in queue[: min(8, first_stop or 8)]
        ]
        if decision == "inspect_responses"
        else [],
    }


def render_impact(report: dict) -> str:
    lower, upper = report["gap_change_bounds_pp"]
    decision = report["conditional_decision"]
    limited = report["assumption"] == "within_original_collision"
    lines = [
        f"MMLU  ·  {report['questions']:,} 题，候选 {report['exposed']} 题，已核对 {report['checked']} 题。",
        "前提  题集、模型回答和其他流程不变，仅清单中 51 题可能改分。"
        + ("还要求仅在原先命中的同一碰撞组内重映射。" if limited else ""),
        f"分差变化范围  [{lower:+.4f}, {upper:+.4f}] 个百分点。容忍值 {report['tolerance_pp']:g}。",
    ]
    checks = report["baseline_files_match"]
    if checks:
        lines.append(
            "原版文件核对  "
            + (
                "两个文件均相符，仍需核对数据与执行路径。"
                if all(checks.values())
                else "文件不符或缺失，不能向该环境外推。"
            )
        )
    else:
        lines.append("未核对本地评分器。以下判断仅针对固定调查版本。")
    lines.append(
        {
            "within_tolerance": "在上述假设下可以保证不超限，无需为这个判断继续补查。",
            "outside_tolerance": "在上述假设下，现有证据足以证明超过容忍值。",
            "inspect_responses": "尚不能保证满足要求，也未证明实际超限。先看旧回答，不启动生成。",
        }[decision]
    )
    if report["if_next_gap_changes_are_zero_check_n"]:
        n = report["if_next_gap_changes_are_zero_check_n"]
        lines.append(
            f"若按影响从大到小核对，且接下来每题的分差变化均为零，复核 {n} 题即可把上界压到容忍值内。"
        )
    for item in report["inspect_next"]:
        lines.append(
            f"  {item['subject']}  ·  组内行号 {item['row']}  ·  最多 {item['max_abs_pp']:.5f} 个百分点"
        )
    return "\n".join(lines)
