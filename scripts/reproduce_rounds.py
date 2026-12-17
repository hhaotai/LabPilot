"""Rebuild the public panels from parsed answers and reconcile the authors' two tables.

Only the explicit --fetch switch can download missing, digest-pinned open-tier files.
No model, evaluator or upstream script is invoked.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from labpilot.debate import top_votes
from labpilot.rounds import HEADER, ballot_state
from labpilot.study import digest, label, parse_json
from scripts.debateledger import DATASET, REVISION, ROOT, checked_file

EXAMPLE = ROOT / "examples" / "rounds"
FEATURES = "per_debate_r1_features.csv"
TABLE = "conditional_collapse_table.json"
FIELDS = ("n_deb", "n_init_correct", "n_init_wrong", "n_cond_coll", "n_recover")
TRANSFER_LABELS = {
    ("qwen3-32b", "off"): "Qwen3-32B · off",
    ("qwen3-32b", "on"): "Qwen3-32B · on",
    ("llama-4-scout", None): "Llama 4 Scout",
    ("local-qwen3-4b", None): "Qwen3-4B",
    ("mistral-small-4", None): "Mistral Small 4",
}


def read_inputs(fetch: bool) -> tuple[dict, dict, dict]:
    plan_bytes = (EXAMPLE / "protocol.json").read_bytes()
    plan = parse_json(plan_bytes.decode())
    files = parse_json((EXAMPLE / "sources.json").read_text(encoding="utf-8"))
    if (
        plan["revision"] != REVISION
        or files["revision"] != REVISION
        or digest(plan_bytes) != files["protocol_sha256"]
    ):
        raise ValueError("分析规则或数据版本已变化，请与原记录分开保存")
    raw = {}
    for name, sha in files["sha256"].items():
        if Path(name).name != name or name in (".", ".."):
            raise ValueError("来源必须是公开数据文件名")
        path = checked_file("abc_exp/results/" + name, sha, fetch)
        data = path.read_bytes()
        if digest(data) != sha:
            raise ValueError(f"{name} 读取期间被修改")
        raw[name] = data.decode("utf-8-sig")
    return plan, files, raw


def ballots(row: dict, primary: bool) -> list[list[str | None]]:
    """Read endpoints by round number. Do not substitute final_answers for R3."""
    rounds = row["round_traces"]
    if len(rounds) < 3 or row["n_rounds"] != len(rounds):
        raise ValueError("少于三轮或轮数不符")
    if primary:
        if [r["round"] for r in rounds[:3]] != [1, 2, 3]:
            raise ValueError("轮次顺序不符")
        votes = [row["initial_answers"], *[r["answers"] for r in rounds[:3]]]
    else:
        states = [row["initial_states"], *rounds[:3]]
        order = [s["agent_id"] for s in states[0]]
        if len(set(order)) != 3 or any(
            [s["agent_id"] for s in group] != order or any(s["round_num"] != i for s in group)
            for i, group in enumerate(states)
        ):
            raise ValueError("槽位或轮次顺序不符")
        votes = [[s["answer"] for s in group] for group in states]
        if votes[0] != row["initial_answers"]:
            raise ValueError("初始状态与选项不符")
    if any(len(v) != 3 or any(x is not None and not isinstance(x, str) for x in v) for v in votes):
        raise ValueError("选项应为三个已解析字符串或缺失标记")
    return [[s.strip() if s else None for s in v] for v in votes]


def feature_index(text: str) -> Counter:
    """Use a multiset to retain repeats, without relying on table ordering."""
    rows = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    counts = Counter()
    for r in rows:
        scores = tuple(
            int(r[k])
            for k in (
                "init_majority_correct",
                "r1_majority_correct",
                "r2_majority_correct",
                "r3_majority_correct",
            )
        )
        if int(r["init_correct"]) != scores[0] or int(r["final_correct"]) != scores[3]:
            raise ValueError("上游特征表的终点列不一致")
        counts[
            (
                r["model"],
                r["question_id"],
                r["correct_label"],
                *scores,
                int(r["collapsed"]),
                int(r["corrected"]),
            )
        ] += 1
    return counts


def convert(plan: dict, files: dict, raw: dict) -> dict[str, bytes]:
    published = {
        row["source"]: row for row in parse_json(raw[TABLE])["table"] if row["source"] in raw
    }
    features = feature_index(raw[FEATURES])
    observed = Counter()
    references = []
    primary = plan["discovery"]
    panels = {primary["id"]: [f"debate_traces_{group}.jsonl" for group in primary["groups"]]}
    panels.update({d["id"]: d["files"] for d in plan["transfer"]})
    expected = {d["id"]: d["n_per_file"] for d in plan["transfer"]}
    gold = {}
    main_ids = set()
    output = {}
    receipt = {
        "dataset": DATASET,
        "revision": REVISION,
        "protocol_sha256": files["protocol_sha256"],
        "panels": {},
    }
    for panel, names in panels.items():
        is_main = panel == primary["id"]
        benchmark = "gsm8k" if panel == "gsm8k" else "mmlu_pro"
        stream = io.StringIO(newline="")
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(HEADER)
        ids = defaultdict(set)
        groups = {}
        for name in names:
            group = None
            counts = Counter()
            for line, text in enumerate(raw[name].splitlines(), 1):
                if not text.strip():
                    continue
                try:
                    row = parse_json(text)
                    qid = label(row["question_id"], "question_id")
                    answer = label(row["correct_label"], "correct_label").strip()
                    if is_main:
                        model = row["model"]
                        if "debate_traces_" + model.replace("/", "_") + ".jsonl" != name:
                            raise ValueError("模型与文件不匹配")
                        display = published[name]["model"]
                    else:
                        if row["benchmark"] != benchmark or row.get("self_only") is True:
                            raise ValueError("基准或对照类型不符")
                        display = TRANSFER_LABELS[row["model_name"], row.get("enable_thinking")]
                        if (
                            panel == "qwen32"
                            and "think" + row["enable_thinking"].upper() not in name
                        ):
                            raise ValueError("思考模式不符")
                    if group is not None and group != display:
                        raise ValueError("同一文件混入其他模型或模式")
                    group = display
                    if gold.setdefault((benchmark, qid), answer) != answer:
                        raise ValueError("同一基准与题号的正确标签不一致")
                    votes = ballots(row, is_main)
                    # Freeze the policy input before evaluating any score.
                    state = ballot_state(votes[2])
                    winners = [top_votes(v)[0] for v in votes]
                    scores = tuple(int(w == answer) for w in winners)
                    collapsed = int(scores[0] > scores[3])
                    corrected = int(scores[0] < scores[3])
                    if is_main:
                        flags = (
                            row["initial_correct"],
                            row["final_correct"],
                            row["collapsed"],
                            row["corrected"],
                        )
                        if flags != (scores[0], scores[3], collapsed, corrected):
                            raise ValueError("原始轨迹中的正误或转换标签不符")
                        observed[(model, qid, answer, *scores, collapsed, corrected)] += 1
                        main_ids.add(qid)
                    writer.writerow((group, qid, line, *scores, state))
                    ids[group].add(qid)
                    counts.update(
                        {
                            "n_deb": 1,
                            "n_init_correct": scores[0],
                            "n_init_wrong": 1 - scores[0],
                            "n_cond_coll": collapsed,
                            "n_recover": corrected,
                            "empty_init": int(winners[0] is None),
                            "later_round_logged": int(row["n_rounds"] > 3),
                        }
                    )
                except (KeyError, IndexError, TypeError, ValueError) as exc:
                    raise ValueError(f"{name}:{line} · {exc}") from exc
            if not group or group in groups:
                raise ValueError(f"{name} 为空或组名重复")
            wanted = published[name]["n_deb"] if is_main else expected[panel]
            if counts["n_deb"] > wanted:
                raise ValueError(f"{name} 超过计划场数")
            groups[group] = {
                "file": name,
                "n": counts["n_deb"],
                "questions": len(ids[group]),
                "expected": wanted,
                "empty_init": counts["empty_init"],
                "later_round_logged": counts["later_round_logged"],
            }
            if is_main:
                rebuilt = {k: counts[k] for k in FIELDS}
                target = {k: published[name][k] for k in FIELDS}
                if rebuilt != target:
                    raise ValueError(f"{name} 与上游汇总不符 {rebuilt} vs {target}")
                references.append({"group": group, "computed": rebuilt, "published": target})
        all_ids = set.union(*ids.values())
        for name, group_info in groups.items():
            group_info["absent_vs_union"] = sorted(all_ids - ids[name]) if not is_main else None
        body = stream.getvalue().encode("utf-8")
        output[panel + ".csv"] = body
        n = sum(g["n"] for g in groups.values())
        if is_main and n != primary["n"]:
            raise ValueError("主实验覆盖不全")
        receipt["panels"][panel] = {
            "csv_sha256": digest(body),
            "n": n,
            "expected": sum(g["expected"] for g in groups.values()),
            "questions": len(all_ids),
            "overlap_with_discovery": len(main_ids & all_ids) if not is_main else None,
            "groups": groups,
        }
    if observed != features:
        raise ValueError(
            f"特征表未配平，原始独有 {sum((observed - features).values())}，"
            f"上游表独有 {sum((features - observed).values())}"
        )
    receipt["reconciliation"] = {
        "feature_rows_matched": sum(observed.values()),
        "matched_fields": len(references) * len(FIELDS),
        "features": FEATURES,
        "table": TABLE,
        "group_checks": references,
    }
    output["receipt.json"] = (json.dumps(receipt, ensure_ascii=False, indent=2) + "\n").encode()
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="仅在缺少固定版本开放数据时下载")
    parser.add_argument("--out", type=Path, help="可选，保留一份复算结果到新目录")
    args = parser.parse_args()
    outputs = convert(*read_inputs(args.fetch))
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        for name, body in outputs.items():
            with (args.out / name).open("xb") as fp:
                fp.write(body)
    for name, body in outputs.items():
        if (EXAMPLE / "data" / name).read_bytes() != body:
            raise ValueError(f"{name} 与发布版本不一致，未改动仓库数据")
    receipt = json.loads(outputs["receipt.json"])
    checks = receipt["reconciliation"]
    print(f"DebateLedger · Xin Li, Mengbing Liu, Chau Yuen · CC BY 4.0 · {DATASET}")
    print(f"逐场对齐 {checks['feature_rows_matched']} 行，汇总对账 {checks['matched_fields']} 项。")
    for name, info in receipt["panels"].items():
        print(f"{name}  {info['n']}/{info['expected']} 场 · {info['questions']} 个题号")
    print("复算数据与仓库版本一致。覆盖差异见 receipt.json。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, TypeError, ValueError, csv.Error) as exc:
        raise SystemExit(f"DebateLedger · {exc}") from exc
