"""Find existing single-factor controls for a two-factor change in a validation ledger."""

from __future__ import annotations

import math
from decimal import Decimal
from pathlib import Path

from .study import fields, fingerprint, label, parse_json


def _validate(row: dict) -> None:
    fields(row, {"id", "score", "factors", "conditions"}, "run")
    label(row.get("id"), "run.id")
    settings = row.get("factors")
    if not isinstance(settings, dict) or len(settings) < 2:
        raise ValueError("factors 需要至少两个具名变量")
    protocol = row.get("conditions")
    if not isinstance(protocol, dict):
        raise TypeError("请声明 conditions，至少包含 model、seed、protocol、split")
    if not {"model", "seed", "protocol", "split"} <= protocol.keys():
        raise ValueError("conditions 应包含 model、seed、protocol、split")
    for key, value in list(settings.items()) + list(protocol.items()):
        label(key, "condition key")
        if (
            type(value) not in (str, int, bool, float)
            or value == ""
            or (type(value) is float and not math.isfinite(value))
        ):
            raise ValueError(f"条件 {key} 需要已知的有限标量")
    score = row.get("score")
    if type(score) not in (int, float) or not math.isfinite(score):
        raise ValueError("每条运行都需要有限的验证集分数")


def controls(ledger: dict) -> dict:
    """Design a matched 2x2 comparison. An incomplete cell is never imputed."""
    fields(ledger, {"base", "candidate", "focus", "metric", "runs", "question"}, "ledger")
    for field in ("base", "candidate", "focus", "metric", "question"):
        label(ledger.get(field), field)
    runs = ledger.get("runs")
    if not isinstance(runs, list):
        raise TypeError("runs 应为数组")
    by_id = {}
    excluded = []
    for run in runs:
        if not isinstance(run, dict) or not isinstance(run.get("conditions"), dict):
            raise TypeError("运行必须提供条件")
        name = label(run.get("id"), "run.id")
        if name in by_id:
            raise ValueError(f"重复实验 ID {name}")
        by_id[name] = run
        if run["conditions"].get("split") != "validation":
            excluded.append({"id": name, "reason": "non_validation"})
            continue
        _validate(run)
    if any(key not in by_id for key in (ledger["base"], ledger["candidate"])):
        raise ValueError("找不到 base 或 candidate")
    base, candidate = by_id[ledger["base"]], by_id[ledger["candidate"]]
    reference = base["conditions"]
    if (
        reference.get("split") != "validation"
        or candidate["conditions"].get("split") != "validation"
    ):
        raise ValueError("实验规划只能使用明确声明的 validation 记录")
    if fingerprint(reference) != fingerprint(candidate["conditions"]):
        raise ValueError("基线和候选的固定条件不同，先对齐模型、种子和验证协议")
    before, after = base["factors"], candidate["factors"]
    if before.keys() != after.keys():
        raise ValueError("基线与候选的变量字段不同")
    changed = {k for k in before if fingerprint(before[k]) != fingerprint(after[k])}
    focus = ledger["focus"]
    if len(changed) != 2 or focus not in changed:
        raise ValueError("这个规划器只处理恰好两项改变，focus 必须是其中之一")
    other = (changed - {focus}).pop()
    configs = {
        "base": before,
        "focus_only": {**before, focus: after[focus]},
        "other_only": {**before, other: after[other]},
        "candidate": after,
    }
    keys = {fingerprint(config): slot for slot, config in configs.items()}
    cells = {slot: [] for slot in configs}
    for name, record in by_id.items():
        protocol = record["conditions"]
        if protocol.get("split") != "validation":
            continue
        if fingerprint(protocol) != fingerprint(reference):
            excluded.append({"id": name, "reason": "different_conditions"})
            continue
        slot = keys.get(fingerprint(record["factors"]))
        if not slot:
            excluded.append({"id": name, "reason": "different_factors"})
            continue
        cells[slot].append({"id": name, "score": record["score"]})

    # Preserve duplicates. Selecting the highest observed score would bias the comparison.
    ambiguous = [slot for slot in cells if len(cells[slot]) > 1]
    missing = [slot for slot in cells if not cells[slot]]

    def delta(end, start):
        if len(cells[end]) != 1 or len(cells[start]) != 1:
            return None
        return Decimal(str(cells[end][0]["score"])) - Decimal(str(cells[start][0]["score"]))

    a = delta("focus_only", "base")
    b = delta("candidate", "other_only")
    d = delta("candidate", "base")
    interaction = b - a if a is not None and b is not None else None
    if ambiguous:
        action = {
            "kind": "resolve_replicates",
            "cells": ambiguous,
            "action": "同一条件有多个记录，先核对重复试次与预定汇总方法，不能挑最高分。",
        }
    elif missing:
        first = missing[0]
        action = {
            "kind": "propose_control",
            "cell": first,
            "factors": configs[first],
            "conditions": reference,
            "action": f"先查缺失的 {first} 对照。需要时只补这个组合，固定其余条件。",
            "contrast": ["focus_only", "base"]
            if first == "focus_only"
            else ["candidate", "other_only"],
        }
    else:
        action = {
            "kind": "reuse_controls",
            "action": "四个组合都已存在，复用原始记录，先核对运行时配置与样本。",
        }
    return {
        "question": ledger["question"],
        "metric": ledger["metric"],
        "focus": focus,
        "other": other,
        "cells": cells,
        "excluded": excluded,
        "missing": missing,
        "contrasts": {
            "joint": float(d) if d is not None else None,
            "focus_at_original_other": float(a) if a is not None else None,
            "focus_at_changed_other": float(b) if b is not None else None,
            "interaction": float(interaction) if interaction is not None else None,
        },
        "next": action,
        "cause": "unestablished",
        "limits": "仅描述声明条件相同的验证记录。对照差异依赖其他条件，未核验真实执行路径及跨种子稳定性。",
    }


def read_ledger(path: Path) -> dict:
    return controls(parse_json(path.read_text(encoding="utf-8-sig")))


def render_controls(result: dict) -> str:
    rows = [result["question"], f"关注项  {result['focus']}   另一变化  {result['other']}"]
    for key, values in result["cells"].items():
        summary = "，".join(f"{v['id']} ({v['score']})" for v in values) or "缺少匹配对照"
        rows.append(f"  {key:12}  {summary}")
    for field, text in (
        ("joint", "同时改变"),
        ("focus_at_original_other", "在原条件下仅改关注项"),
        ("focus_at_changed_other", "在新条件下仅改关注项"),
        ("interaction", "两项交互差"),
    ):
        delta = result["contrasts"][field]
        rows.append(f"{text}  " + ("未知" if delta is None else f"{delta:+g} {result['metric']}"))
    rows.extend(f"排除  {c['id']}  {c['reason']}" for c in result["excluded"][:6])
    rows.extend(["下一步  " + result["next"]["action"], result["limits"]])
    return "\n".join(rows)
