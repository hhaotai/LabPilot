"""Tie round results to their inputs and turn the findings into a reusable research desk."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .cite import citation
from .desk import Desk
from .rounds import Panel, analyze
from .sources import Reader
from .study import digest, fingerprint, parse_json


@dataclass
class StudyReport:
    panels: dict[str, Panel]
    result: dict
    example: Path | None = None

    @property
    def main(self) -> dict:
        return next(iter(self.result["panels"].values()))


def single(path: Path, expected: int | None) -> StudyReport:
    panel = Panel.read(path)
    report = analyze(panel, expected)
    return StudyReport(
        {"input": panel},
        {
            "schema": "labpilot.rounds-study/1",
            "panels": {"input": report},
            "question": "第二轮三票一致就停止，相对始终取第三轮，哪些组少答对了题？",
        },
    )


def example_root() -> Path:
    root = Path(__file__).resolve().parent
    installed = root / "rounds_example"
    return (
        installed
        if (installed / "protocol.json").is_file()
        else root.parent / "examples" / "rounds"
    )


def _review_example(root: Path, primary: dict) -> dict:
    """Two explicit checks on an illustrative draft. There is no free-text claim parser."""
    desk = citation(
        root / "draft.md",
        root / "data" / "receipt.json",
        "在 GSM8K 上实际分析了 {number} 场讨论",
        "/panels/gsm8k/n",
    )
    checked = desk.capture()
    draft, log = (checked["facts"][k] for k in ("text", "result"))
    sentence = Reader(desk.roots).read(
        {
            "root": "paper",
            "path": "draft.md",
            "label": "分组不退步的说法",
            "quote": "第二轮三票一致就停止，每个模型都没有少答对",
        }
    )
    if any("error" in item for item in (draft, log, sentence)):
        raise ValueError("练习稿或对应字段已变化，无法按示例定位")
    return {
        "count": {
            "line": draft["line"],
            "written": draft["value"],
            "logged": log["value"],
            "receipt_line": log["line"],
            "matches": checked["checks"]["matched"] == 1,
        },
        "no_group_loss": {
            "line": sentence["line"],
            "declines": {
                name: primary["groups"][name]["policy"]["net"]
                for name in primary["lower_scoring_groups"]
            },
        },
    }


def public_study() -> StudyReport:
    """All denominators and claims are recalculated from the shipped panel rows."""
    root = example_root()
    protocol_bytes = (root / "protocol.json").read_bytes()
    plan = parse_json(protocol_bytes.decode())
    receipt_bytes = (root / "data" / "receipt.json").read_bytes()
    receipt = parse_json(receipt_bytes.decode())
    sources = parse_json((root / "sources.json").read_text(encoding="utf-8"))
    if (
        digest(protocol_bytes) != receipt["protocol_sha256"]
        or sources["protocol_sha256"] != receipt["protocol_sha256"]
        or sources["revision"] != plan["revision"]
        or receipt["revision"] != plan["revision"]
        or plan["policy"] != "stop_if_three_valid_unanimous_at_r2"
    ):
        raise ValueError("规则或数据修订与复算记录不符")
    panels, results = {}, {}
    inputs = receipt["panels"]
    sizes = {
        plan["discovery"]["id"]: plan["discovery"]["n"],
        **{t["id"]: len(t["files"]) * t["n_per_file"] for t in plan["transfer"]},
    }
    if tuple(sizes) != ("mmlu-pro", "qwen32", "gsm8k") or sizes.keys() != inputs.keys():
        raise ValueError("数据分组与研究设计不一致")
    for name, expected in sizes.items():
        panel = Panel.read(root / "data" / (name + ".csv"))
        entry = inputs[name]
        if panel.sha256 != entry["csv_sha256"] or expected != entry["expected"]:
            raise ValueError(f"{name} 数据与复算凭据不一致")
        result = analyze(panel, expected)
        if result["coverage"]["questions"] != entry["questions"] or len(panel.rows) != entry["n"]:
            raise ValueError(f"{name} 覆盖数与复算凭据不一致")
        if result["groups"].keys() != entry["groups"].keys():
            raise ValueError(f"{name} 组名与复算凭据不一致")
        for key, g in result["groups"].items():
            ref = entry["groups"][key]
            if g["policy"]["n"] != ref["n"] or ref["file"] not in sources["sha256"]:
                raise ValueError(f"{name} 的 {key} 与上游文件登记不一致")
        panels[name] = panel
        results[name] = result
    # The bundled upstream counts are checked again against the local trajectory calculation.
    primary = results["mmlu-pro"]
    checks = receipt["reconciliation"]
    if checks["feature_rows_matched"] != primary["coverage"]["n"]:
        raise ValueError("主实验场数与特征表记录不符")
    seen = set()
    for row in checks["group_checks"]:
        group = row["group"]
        if group in seen:
            raise ValueError("上游汇总重复列出同一个模型")
        seen.add(group)
        full = primary["groups"][group]["rounds"]["r0_r3"]
        measured = {
            "n_deb": full["n"],
            "n_init_correct": full["before_correct"],
            "n_init_wrong": full["n"] - full["before_correct"],
            "n_cond_coll": full["losses"],
            "n_recover": full["gains"],
        }
        if not (measured == row["computed"] == row["published"]):
            raise ValueError(f"{group} 的初始至第三轮统计与上游表不符")
    if seen != primary["groups"].keys() or len(seen) * 5 != checks["matched_fields"]:
        raise ValueError("上游核对范围不完整")

    main_ids = {r.question for r in panels["mmlu-pro"].rows}
    transfer = []
    for series in plan["transfer"]:
        name = series["id"]
        entry = inputs[name]
        overlap = len(main_ids & {r.question for r in panels[name].rows})
        if overlap != entry["overlap_with_discovery"]:
            raise ValueError("题目重叠数与复算凭据不一致")
        for group, result in results[name]["groups"].items():
            expected = series["n_per_file"]
            p = result["policy"]
            missing = expected - p["n"]
            if missing < 0:
                raise ValueError("分组场数超过计划")
            transfer.append(
                {
                    "panel": name,
                    "group": group,
                    "n": p["n"],
                    "expected": expected,
                    "missing": missing,
                    "net": p["net"],
                    "skipped": p["skipped"],
                    "completion_bounds_pp": [
                        100 * (p["net"] - missing) / expected,
                        100 * (p["net"] + missing) / expected,
                    ],
                    "overlap_with_discovery": overlap,
                    "absent_vs_union": entry["groups"][group]["absent_vs_union"],
                }
            )
    losses = [t["group"] for t in transfer if t["net"] < 0]
    incomplete = any(t["missing"] for t in transfer)
    verdict = "contradicted" if losses else "incomplete" if incomplete else "observed_only"
    result = {
        "schema": "labpilot.rounds-study/1",
        "question": plan["question"],
        "protocol_sha256": digest(protocol_bytes),
        "receipt_sha256": digest(receipt_bytes),
        "example_draft": _review_example(root, primary),
        "upstream": {
            "trace_rows": checks["feature_rows_matched"],
            "matched_cells": checks["matched_fields"],
            "dataset": receipt["dataset"],
            "revision": receipt["revision"],
        },
        "panels": results,
        "transfer": {
            "verdict": verdict,
            "declines": losses,
            "missing": sum(t["missing"] for t in transfer),
            "groups": transfer,
        },
    }
    return StudyReport(panels, result, root)


def main_findings(result: dict) -> tuple[str, str]:
    third = result["rounds"]["r2_r3"]
    policy = result["policy"]
    n = third["n"]
    first = (
        f"第 2 到第 3 轮，{n:,} 场中纠正 {third['gains']:,} 场、改错 {third['losses']:,} 场，"
        f"净变化 {third['net']:+,} 场（{third['gap_pp']:+.2f} 个百分点）。"
    )
    for group in result["reversals"][:2]:
        excluded = result["groups"][group]["without"]
        first += f"排除 {group} 后，剩余 {excluded['n']:,} 场净变化 {excluded['net']:+,} 场。"
    second = (
        f"第二轮三票一致就停，可跳过 {policy['skipped']:,}/{n:,} 次第三轮"
        f"（{policy['skipped_pct']:.2f}%）。比始终取第三轮少改错 {policy['avoided_errors']} 场，"
        f"也少纠正 {policy['missed_corrections']} 场，净变化 {policy['net']:+,} 场。"
    )
    for group in result["lower_scoring_groups"][:2]:
        p = result["groups"][group]["policy"]
        second += f"{group} 避免 {p['avoided_errors']} 场改错，错失 {p['missed_corrections']} 场纠正，少答对 {-p['net']} 场。"
    return first, second


def coverage_note(data: dict) -> str:
    cov = data["coverage"]
    if cov["expected"] is None:
        return "未指定计划场数，结论只覆盖已读记录。"
    if cov["missing"]:
        return f"已读 {cov['n']:,}/{cov['expected']:,} 场，缺 {cov['missing']:,} 场。结论只覆盖已读记录。"
    return ""


def transfer_finding(transfer: dict) -> str:
    if transfer["declines"]:
        return "出现正确数下降的迁移组，撤回全组无损说法。"
    if transfer["missing"]:
        return (
            f"已观测迁移组未见正确数下降。仍缺 {transfer['missing']} 场，不能确认完整计划都无损。"
        )
    return "指定分组的记录中未见正确数下降。仅限这些观测。"


def _write(path: Path, data: dict) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def archive(report: StudyReport, folder: Path) -> None:
    """Generate questions with content checks rather than a disconnected log summary."""
    folder = folder.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    _write(folder / "report.json", report.result)
    roots = {"out": folder}
    sources, claims = {}, []

    def field(key, caption, pointer):
        sources[key] = {"root": "out", "path": "report.json", "label": caption, "pointer": pointer}
        return key

    def binding(key, root, path, caption, pointer):
        roots[root] = path.parent
        sources[key] = {"root": root, "path": path.name, "label": caption, "sha256": True}
        right = field(key + "-reported", caption + "登记值", pointer)
        return {"left": key, "right": right}

    links = {}
    for name, p in report.panels.items():
        links[name] = binding(
            name + "-csv", name, p.path, name + " 数据指纹", f"/panels/{name}/source/sha256"
        )
    common = []
    if report.example:
        common = [
            binding(
                "protocol",
                "design",
                report.example / "protocol.json",
                "规则指纹",
                "/protocol_sha256",
            ),
            binding(
                "receipt",
                "receipts",
                report.example / "data" / "receipt.json",
                "复算凭据指纹",
                "/receipt_sha256",
            ),
        ]

    def claim(key, question, finding, limit, action, refs, checks):
        evidence = refs + [c[k] for c in checks for k in ("left", "right")]
        claims.append(
            {
                "id": key,
                "kind": "replication" if report.example else "observation",
                "question": question,
                "finding": finding,
                "limit": limit,
                "next": action,
                "refs": evidence,
                "checks": checks,
            }
        )

    primary = next(iter(report.panels))
    path = "/panels/" + primary
    first, second = main_findings(report.main)
    check = [links[primary], *common]
    third_refs = [
        field("r3-" + k, title, path + "/rounds/r2_r3/" + k)
        for k, title in (("n", "场次"), ("gains", "纠正"), ("losses", "改错"), ("gap_pp", "分差"))
    ]
    stop_refs = [
        field("policy-" + k, title, path + "/policy/" + k)
        for k, title in (
            ("skipped", "跳过第三轮"),
            ("avoided_errors", "避免改错"),
            ("missed_corrections", "错失纠正"),
            ("net", "净变化"),
        )
    ]
    cov = report.main["coverage"]
    if cov["expected"] is not None:
        coverage = [
            field("expected", "计划场数", path + "/coverage/expected"),
            field("missing-main", "计划缺口", path + "/coverage/missing"),
        ]
        third_refs.extend(coverage)
        stop_refs.extend(coverage)
    stop_refs.append("r3-n")
    examples = report.main["examples"]
    panel = report.panels[primary]
    csv_text = panel.path.read_text(encoding="utf-8-sig")
    csv_lines = csv_text.splitlines()
    for prefix, title, refs, witnesses in (
        (
            "opposite",
            "同题异向",
            third_refs,
            [(str(i), w) for i, w in enumerate(examples["opposite"])],
        ),
        ("policy", "早停", stop_refs, examples["policy"].items()),
    ):
        for name, w in witnesses:
            alias = f"{prefix}-{name}"
            effect = {"avoided_error": "避免改错", "missed_correction": "错失纠正"}.get(name, title)
            caption = f"{effect} · {w['group']} · {w['id']}"[:512]
            quote = csv_lines[w["line"] - 1]
            # A valid CSV row may also occur as part of a longer row. In that case use
            # the report's coordinate and the file hash rather than an ambiguous quote.
            if len(quote) > 600 or csv_text.count(quote) != 1:
                field(alias, caption, f"{path}/examples/{prefix}/{name}/line")
            else:
                sources[alias] = {
                    "root": primary,
                    "path": panel.path.name,
                    "label": caption,
                    "quote": quote,
                }
            refs.append(alias)
    for i, key in enumerate(report.main["reversals"][:2]):
        part = key.replace("~", "~0").replace("/", "~1")
        third_refs.append(
            field(
                f"excluded-{i}",
                "去掉 " + key + " 后的净变化",
                path + "/groups/" + part + "/without/net",
            )
        )
    for i, key in enumerate(report.main["lower_scoring_groups"][:2]):
        part = key.replace("~", "~0").replace("/", "~1")
        stop_refs.append(
            field(f"loss-{i}", key + " 的早停净变化", path + "/groups/" + part + "/policy/net")
        )
    claim(
        "third-round",
        "第三轮到底多答对了几题？",
        first,
        coverage_note(report.main) + "分母是讨论场次。相同题号可能出现在多次运行和多个分组中。",
        "核对分组差异和同题反例，保留全部分组的主结果。",
        third_refs,
        check,
    )
    claim(
        "early-stop",
        "三票一致时停止，每组都能保住正确数吗？",
        second,
        coverage_note(report.main) + "回放只涉及已记录答案，跳过的轮次无法直接换算为延迟或费用。",
        "检查错失的纠正和避免的改错。在独立题目上固定预算、初稿和种子后再评估部署。",
        stop_refs,
        check,
    )
    if report.example:
        t = report.result["transfer"]
        claim(
            "transfer",
            "换模型或换任务后，已有证据够吗？",
            transfer_finding(t),
            "题号重叠只支持观察模型变化。缺失记录不能按零差异填补。",
            "优先核实缺失题的来源，保留所有既定分组，之后再决定是否增补数据。",
            [
                field("missing", "计划缺口", "/transfer/missing"),
                field("verdict", "迁移判定", "/transfer/verdict"),
                field(
                    "overlap",
                    "Qwen3-32B 与主实验重叠题数",
                    "/transfer/groups/0/overlap_with_discovery",
                ),
                *[
                    field(
                        f"missing-{i}",
                        r["group"] + " 相比同任务并集缺少的首个题号",
                        f"/transfer/groups/{i}/absent_vs_union/0",
                    )
                    for i, r in enumerate(t["groups"])
                    if r["absent_vs_union"]
                ],
                *[
                    field(f"transfer-{i}", r["group"] + " 净变化", f"/transfer/groups/{i}/net")
                    for i, r in enumerate(t["groups"])
                ],
            ],
            [*links.values(), *common],
        )

    spec = {
        "id": "rounds-" + fingerprint({k: p.sha256 for k, p in report.panels.items()})[:12],
        "title": report.result["question"],
        "claims": claims,
        "sources": sources,
    }
    _write(folder / "desk.json", spec)
    _write(
        folder / "roots.json", {k: ("." if v == folder else v.as_posix()) for k, v in roots.items()}
    )
    Desk(folder / "desk.json", roots).pin(folder / "baseline.json")
