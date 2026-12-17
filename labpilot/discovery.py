"""Search a reader's evidence for unanswered contrasts. Never infer global novelty."""

from __future__ import annotations

import json
from itertools import combinations
from math import isfinite
from pathlib import Path

from .catalog import check_reference
from .design import validate_plan
from .inquiry import start, write_new
from .literature import reading_list, terms
from .study import fingerprint, label, parse_json


def read_notes(path: Path) -> list[dict]:
    if path.suffix.lower() != ".jsonl" or not path.is_file() or path.is_symlink():
        raise ValueError("阅读笔记请使用普通 JSONL 文件")
    if path.stat().st_size > 4 * 1024 * 1024:
        raise ValueError("阅读笔记超过 4 MiB，请先筛选相关工作")
    notes = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if line.strip():
            note = parse_json(line)
            check_reference(note)
            notes.append(note)
    if not 1 <= len(notes) <= 64:
        raise ValueError("每个方案请选取 1 到 64 条阅读笔记")
    return notes


def append_note(path: Path, note: dict) -> None:
    check_reference(note)
    if path.is_symlink() or path.suffix.lower() != ".jsonl":
        raise ValueError("请给出未重定向的 .jsonl 笔记路径")
    existing = read_notes(path) if path.exists() else []
    if note in existing or len(existing) >= 64:
        raise ValueError("该笔记已经存在，或当前方案的笔记数已达 64 条")
    data = (json.dumps(note, ensure_ascii=False) + "\n").encode("utf-8")
    if existing and not path.read_bytes().endswith(b"\n"):
        data = b"\n" + data
    with path.open("ab") as f:
        f.write(data)


def missing_cells(notes: list[dict]) -> list[dict]:
    """Find L-shaped triples with one-factor edges and an absent fourth corner.

    Stratum and all non-focal factors must be identical. Check all the notes
    before proposing a gap, including records outside the top search hits.
    """
    groups = {}
    for i, note in enumerate(notes, 1):
        if "factors" not in note:
            continue
        key = (note["stratum"], tuple(sorted(note["factors"])))
        cell = tuple(sorted(note["factors"].items()))
        groups.setdefault(key, {}).setdefault(cell, []).append(i)
    gaps = []
    for (stratum, names), observed in groups.items():
        for pivot, refs in observed.items():
            base = dict(pivot)
            neighbors = []
            for cell in observed:
                values = dict(cell)
                diff = [k for k in names if base[k] != values[k]]
                if len(diff) == 1:
                    neighbors.append((diff[0], cell))
            for (a, left), (b, right) in combinations(neighbors, 2):
                if a == b:
                    continue
                target = {**base, a: dict(left)[a], b: dict(right)[b]}
                if tuple(sorted(target.items())) in observed:
                    continue
                gaps.append(
                    {
                        "stratum": stratum,
                        "axes": [a, b],
                        "missing": target,
                        "known": [
                            {"settings": dict(c), "notes": observed[c]}
                            for c in (pivot, left, right)
                        ],
                        "notes": sorted(refs + observed[left] + observed[right]),
                    }
                )
    return gaps


def _settings(d: dict) -> str:
    return "，".join(f"{k}={v}" for k, v in d.items())


def _candidates(topic, method, baseline, metric, margin, control, transfer, notes, focus):
    near = set(terms(topic + " " + method + " " + baseline))
    relevance = [
        len(
            near.intersection(
                terms(" ".join(n.get(k, "") for k in ("title", "finding", "gap", "stratum")))
            )
        )
        for n in notes
    ]
    gaps = missing_cells(notes)
    gaps.sort(key=lambda g: (-sum(relevance[i - 1] for i in g["notes"]), g["notes"]))
    count = 0
    for g in gaps:
        if focus and focus not in g["axes"]:
            continue
        a = focus or g["axes"][0]
        b = next(k for k in g["axes"] if k != a)
        known = g["known"]
        before, after = known[0]["settings"], g["missing"]
        count += 1
        yield {
            "id": f"gap{count}",
            "kind": "interaction",
            "cell": g,
            "focus": a,
            "question": f"在「{g['stratum']}」中，{b} 从 {before[b]} 改为 {after[b]} 后，"
            f"{a} 从 {before[a]} 改为 {after[a]} 对 {metric} 的影响会改变吗？",
            "basis": "同一条件下已有三个组合，所选笔记未覆盖第四个。核实其余条件和样本确实可比。",
            "contrast": f"补测「{_settings(after)}」。在 {b}={after[b]} 时计算 {a} 由 "
            f"{before[a]} 到 {after[a]} 的差，再减去 {b}={before[b]} 下的相同差。",
            "counterexample": f"两次差值相距不超过 {margin:g}，不足以支持实际影响随 {b} 改变。",
        }
        if count == 20:
            break
    if control:
        yield {
            "id": "matched",
            "kind": "matched",
            "question": f"{method} 在 {metric} 上能同时胜过「{baseline}」和「{control}」吗？",
            "basis": "分开检查原有基线和竞争解释，避免仅凭一个较弱的对照采用新方案。",
            "contrast": f"固定相同样本、流程和预算，分别比较「{method}」与两种对照。",
            "counterexample": f"只胜过「{control}」时，对照自身可能有损害。",
        }
    yield {
        "id": "direct",
        "kind": "direct",
        "question": f"研究「{topic}」时，{method} 相比 {baseline} 在 {metric} 上的改善能超过 {margin:g} 吗？",
        "basis": "先检查相对于当前做法的实际增益，再讨论原因。",
        "contrast": f"固定样本、评分器、预算与随机性，配对比较「{method}」和「{baseline}」。",
        "counterexample": f"主指标改善不超过 {margin:g}，或实际测量条件不同。",
    }
    if transfer:
        yield {
            "id": "transfer",
            "kind": "transfer",
            "question": f"将「{topic}」迁移到「{transfer}」，{method} 对 {baseline} 的改善还超过 {margin:g} 吗？",
            "basis": "区分原条件下的收益与跨条件适用性，先排查训练与评估重叠。",
            "contrast": f"只改变为「{transfer}」，固定方法和评分规则，在新样本上重做配对。",
            "counterexample": "原条件通过，新条件未过门槛，收窄适用范围。",
        }


def _draft(topic, candidate, notes, method, baseline, metric, margin, control, scope):
    kind = candidate["kind"]
    hypotheses = {
        "positive": f"改善量严格超过 {margin:g}。",
        "limited": f"改善量处于 [−{margin:g}, +{margin:g}]，不足以区分小变化与无变化。",
        "negative": f"下降量严格超过 {margin:g}。",
    }
    if kind == "interaction":
        hypotheses = {
            "positive": f"第二个条件下的变化量更大，差中之差超过 {margin:g}。",
            "limited": f"两个变化量相差不超过 {margin:g}。",
            "negative": f"第二个条件下的变化量更小，差中之差低于 −{margin:g}。",
        }
    plan = {
        "question": candidate["question"],
        "decision": "按固定门槛决定是否在独立样本中复查，把实际差异与机制解释分开。",
        "scope": scope or (candidate.get("cell", {}).get("stratum") or topic),
        "origin": f"选题建议 {candidate['id']}。{candidate['basis']} 指标为 {metric}。"
        "固定方案前核对样本、度量方向、比较顺序和实际差异门槛。",
        "prior_work": notes,
        "hypotheses": hypotheses,
        "experiments": {
            "contrast": {
                "action": candidate["contrast"]
                + f" 以 {metric} 为单位，报告有符号差值，正值表示增加。",
                "mode": "analyze",
                "required": True,
                "outcomes": {
                    "up": f"大于 {margin:g}",
                    "flat": f"绝对值不超过 {margin:g}",
                    "down": f"小于 −{margin:g}",
                },
                "predicts": {"positive": "up", "limited": "flat", "negative": "down"},
                "read": {
                    "path": "result.json",
                    "pointer": "/delta",
                    "low": -margin,
                    "high": margin,
                    "below": "down",
                    "between": "flat",
                    "above": "up",
                },
            },
        },
    }
    if kind == "matched":
        plan["hypotheses"] = {
            "both": "两项均过门槛，候选方案值得继续复查。",
            "baseline_only": "只胜过原基线，匹配条件可能已足够。",
            "control_only": "只胜过匹配对照，先排查对照自身损害。",
            "neither": "两项均未过门槛。",
        }
        plan["experiments"] = {}
        for key, ref in (("baseline", baseline), ("control", control)):
            plan["experiments"][key] = {
                "action": f"比较同一批样本中「{method}」相对「{ref}」在 {metric} 上的改善量。",
                "mode": "analyze",
                "required": True,
                "outcomes": {"gain": f"改善量超过 {margin:g}", "other": f"改善量不超过 {margin:g}"},
                "predicts": {
                    h: "gain" if h in ("both", key + "_only") else "other"
                    for h in plan["hypotheses"]
                },
                "read": {
                    "path": "result.json",
                    "pointer": "/" + key,
                    "threshold": margin,
                    "above": "gain",
                    "otherwise": "other",
                },
            }
        plan["gate"] = {
            "need": {"baseline": "gain", "control": "gain"},
            "pass": "两个对照均已超过，进入独立样本复查。",
            "fail": "未同时超过两个对照，保留原方案。",
        }
    validate_plan(plan)
    return plan


def discover(
    topic: str,
    *,
    notes=None,
    library=None,
    query=None,
    method="候选方法",
    baseline="当前做法",
    metric="主指标",
    margin=0,
    control=None,
    transfer=None,
    focus=None,
    scope=None,
    pick=None,
    save_to=None,
) -> dict:
    for key, value in (
        ("topic", topic),
        ("method", method),
        ("baseline", baseline),
        ("metric", metric),
        ("control", control),
        ("transfer", transfer),
        ("focus", focus),
    ):
        if value is not None:
            label(value, key, 300)
    if not isfinite(margin) or margin < 0:
        raise ValueError("门槛需要非负有限数值，单位与度量一致")
    if len({method, baseline, control}) != 3:
        raise ValueError("候选方法、基线和匹配对照必须不同")
    reviewed = read_notes(notes) if notes else []
    candidates = list(
        _candidates(topic, method, baseline, metric, margin, control, transfer, reviewed, focus)
    )
    chosen = next((c for c in candidates if c["id"] == pick), None) if pick else candidates[0]
    if not chosen:
        raise ValueError("未发现这个选题。可选 " + ", ".join(c["id"] for c in candidates))
    result = {
        "topic": topic,
        "candidates": candidates,
        "selected": chosen["id"],
        "coverage": "仅对所选笔记检查缺项。新颖性仍需查阅相关论文、代码与未发表结果。",
        "notes": [
            {
                "index": i,
                "source": n["source"],
                "locator": n.get("locator"),
                "finding": n["finding"],
                "gap": n["gap"],
            }
            for i, n in enumerate(reviewed, 1)
        ],
        "notes_sha256": fingerprint(reviewed),
    }
    if library:
        result["leads"] = reading_list(library, query or topic, 8)
    draft = _draft(topic, chosen, reviewed, method, baseline, metric, margin, control, scope)
    result["draft"] = draft
    if save_to:
        start(save_to, draft["question"], draft)
        write_new(save_to / "discovery.json", result)
    return result
