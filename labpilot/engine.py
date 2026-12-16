"""Shared workflow for the terminal, Codex skills and read-only MCP tools."""

from __future__ import annotations

import csv
from copy import deepcopy
from pathlib import Path

from .analysis import analyze
from .changes import compare
from .evidence import collect, sample_refs
from .memory import details, load_record, paths
from .planning import plan, step
from .study import Study, check_rule, fingerprint, validate


def summarize(record: dict) -> dict:
    evidence = record["evidence"]
    return {
        "record": details(record),
        "study": evidence["spec"],
        "observed": record["assessment"],
        "provenance": sources(evidence),
        "cause": "unestablished",
        "decision": record.get("decision"),
        "against_first": record.get("against_first"),
    }


def sources(evidence: dict) -> dict:
    return {
        "runs": [
            {
                "path": spec["path"],
                "sha256": run["sha256"],
                "count": len(run["items"]),
                "ignored_by_filter": run["ignored_by_filter"],
            }
            for spec, run in zip(evidence["spec"]["runs"], evidence["runs"])
        ],
        "manifest_sha256": fingerprint(evidence["spec"]),
        "watch": evidence["watch"],
    }


def review(
    study: Study,
    *,
    weight: str | None = None,
    margin_pp: float | None = None,
    against: str = "first",
    fresh: bool = False,
    merge_commas: bool = False,
    wiki: Path | None = None,
) -> dict:
    """Re-read the sources. Missing evidence must not erase an old observation."""
    old = None
    if not fresh and (paths(study) or against != "first"):
        old = load_record(study, against)
    if merge_commas:
        if not old:
            raise ValueError("请先用 record 保存原有投票，再重评")
        modified = deepcopy(study.spec)
        modified["measure"]["replay"] = "merge-commas"
        validate(modified)
        study = Study(study.path, modified)
    rule = deepcopy(study.spec["rule"])
    if weight is not None:
        rule["weight"] = weight
    if margin_pp is not None:
        rule["margin_pp"] = margin_pp
    check_rule(rule)
    result = {
        "study": study.spec,
        "requested_rule": rule,
        "baseline": summarize(old) if old else None,
        "changes": None,
        "observed": None,
        "evidence": [],
        "provenance": None,
    }
    try:
        now = collect(study)
        result["provenance"] = sources(now)
        now["spec"] = {**now["spec"], "rule": rule}
        observed = analyze(now)
    except (OSError, TypeError, ValueError, csv.Error) as exc:
        result["blocked"] = str(exc)
        result["plan"] = {
            "transfer": "blocked",
            "reasons": ["当前证据不足以比较，旧记录保留原来的适用范围。"],
            "cause": "unestablished",
            "next": step(
                "restore_records",
                "先恢复并核对两侧原始日志和任务定义。",
                "样本能否唯一配对，目标与指标是否一致？",
                "只在证据可配对时重算，不能把缺项当成答错。",
            ),
            "also_check": [],
        }
        return result
    result["observed"] = observed
    changes = compare(old, now, observed) if old else None
    missing = [w["spec"] for w in now["watch"] if w.get("error")]
    if missing:
        result["blocked"] = "无法读取部分监测材料，请核对 watch 的文件和配置字段"
        result["missing_conditions"] = missing
    result["changes"] = changes
    result["plan"] = plan(observed, changes)
    if wiki:
        if not old:
            raise ValueError("请先用 record 和 aris 保存要核对的研究记录")
        from .aris import feedback

        signals = feedback(wiki, study.name, result["baseline"]["record"]["revision"])
        result["aris"] = signals
        decision = result["plan"]
        decision["reasons"].append(
            f"ARIS 记录为 {signals['status']}，有 {signals['alert_count']} 条需查看的关系。"
            "草稿和支持关系本身不能验证结论。"
        )
        if signals["needs_review"]:
            decision["transfer"] = "review_needed"
            decision["also_check"].insert(0, decision["next"])
            decision["next"] = step(
                "inspect_counterevidence",
                "先核对 ARIS 结论页、原证据和反例，再决定是否引用。",
                "反例否定数值本身，还是只限制外推范围？",
                "核实前保留原观测，暂缓复用有争议的主张。",
            )
    if result.get("blocked"):
        result["plan"]["transfer"] = "blocked"
        result["plan"]["next"] = step(
            "restore_conditions",
            "找回缺失的运行配置或代码文件。",
            "当前条件能否和运行时证据对应？",
            "补齐后再核对适用范围。",
        )
    # Put the most fragile group first, then cite other concrete disagreements.
    groups = sorted(observed["groups"], key=lambda g: (g["n"], g["group"]))
    fragile = next((g for g in groups if g["group"] in observed["leave_one_out_changes"]), None)
    priority = fragile["group"] if fragile else None
    result["evidence"] = sample_refs(now, priority, limit=5)
    if changes and changes["runs"]["examples"]:
        wanted = {it["id"] for it in changes["runs"]["examples"]}
        if wanted:
            clipped = {
                **now,
                "runs": [
                    {**r, "items": {k: v for k, v in r["items"].items() if k in wanted}}
                    for r in now["runs"]
                ],
            }
            result["evidence"] = sample_refs(clipped, limit=5, disagreements_only=False)
    if not result["evidence"]:
        result["evidence"] = sample_refs(now, priority, limit=3, disagreements_only=False)
    return result


def brief(full: dict, limit: int = 6) -> dict:
    """Bound group detail without hiding the number omitted."""
    result = deepcopy(full)
    for side in (result, result.get("baseline")):
        if not side or not side.get("observed"):
            continue
        observed = side["observed"]
        important = set(observed["leave_one_out_changes"])
        rows = sorted(
            observed["groups"], key=lambda g: (g["group"] not in important, g["n"], g["group"])
        )
        observed["groups"] = rows[:limit]
        observed["omitted_groups"] = len(rows[limit:])
        observed["leave_one_out_changes"] = observed["leave_one_out_changes"][:limit]
    return result
