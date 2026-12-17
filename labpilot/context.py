"""Read selected upstream artifacts as leads for experimental design, never as instructions."""

from __future__ import annotations

import csv
import io
import math
from collections import Counter, defaultdict
from pathlib import Path

from .sources import MAX_BYTES
from .study import digest, fingerprint, label, parse_json


def _raw(path: Path) -> bytes:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise ValueError("设计材料需为普通文件，每个不超过 32 MiB")
    with path.open("rb") as f:
        value = f.read(MAX_BYTES + 1)
    if len(value) > MAX_BYTES:
        raise ValueError("单个设计材料超过 32 MiB")
    return value


def _object(x) -> dict:
    if not isinstance(x, dict):
        raise TypeError("上游记录应为对象")
    return x


def _rows(x) -> list:
    if not isinstance(x, list) or not all(isinstance(r, dict) for r in x):
        raise TypeError("上游记录需要对象数组")
    return x


def _number(v) -> bool:
    return type(v) in (float, int) and math.isfinite(v)


def _autoresearch(raw: bytes) -> dict:
    reader = csv.DictReader(
        io.StringIO(raw.decode("utf-8-sig"), newline=""), delimiter="\t", strict=True
    )
    if reader.fieldnames != ["commit", "val_bpb", "memory_gb", "status", "description"]:
        raise ValueError("请使用 autoresearch 的五列 results.tsv")
    attempts, anomalies = Counter(), []
    kept = None
    for row in reader:
        if None in row or None in row.values() or row["status"] not in ("keep", "discard", "crash"):
            raise ValueError(f"请核对 results.tsv 第 {reader.line_num} 行")
        status = row["status"]
        attempts[status] += 1
        if status == "crash":
            continue
        value = float(row["val_bpb"])
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"第 {reader.line_num} 行非崩溃 val_bpb 应为正有限数")
        item = {
            "commit": label(row["commit"], "commit"),
            "val_bpb": value,
            "line": reader.line_num,
            "status": status,
        }
        if kept and (value < kept["val_bpb"]) != (status == "keep"):
            anomalies.append({"previous": kept, "candidate": item})
        if status == "keep":
            kept = item
    if not attempts:
        raise ValueError("尚无实验记录")
    summary = (
        f"保留 {attempts['keep']}，放弃 {attempts['discard']}，崩溃 {attempts['crash']}。"
        f"{len(anomalies)} 条决定与单看 val_bpb 的选择不同。"
    )
    return {
        "kind": "autoresearch",
        "summary": summary,
        "counts": dict(attempts),
        "last_keep": kept,
        "disagreements": anomalies[:5],
        "challenge": "先核查回退、显存和有效训练量。在同一父提交及评估协议下只改一个因素，崩溃占位零分不参与比较。",
    }


def _coral(folder: Path) -> dict:
    if folder.is_symlink() or folder.name != "attempts":
        raise ValueError("请明确指定一个 CORAL 岛的 attempts 目录")
    members = sorted(folder.glob("*.json"))
    if not 1 <= len(members) <= 5000:
        raise ValueError("请选择 1 至 5000 条 CORAL 尝试记录")
    if sum(p.stat().st_size for p in members) > MAX_BYTES:
        raise ValueError("本次读取的 CORAL 记录合计超过 32 MiB")
    evidence, eligible, ignored = {}, {}, Counter()
    for path in members:
        blob = _raw(path)
        row = _object(parse_json(blob.decode("utf-8-sig")))
        key = label(row.get("commit_hash"), "commit_hash")
        if key != path.stem or key in evidence:
            raise ValueError("CORAL 文件名与提交编号不一致或重复")
        evidence[key] = digest(blob)
        meta = _object(row.get("metadata", {}))
        status = label(row.get("status"), "status")
        budget = label(meta.get("budget_class", "real"), "budget_class")
        if meta.get("archived"):
            ignored["archived"] += 1
        elif budget != "real":
            ignored[budget] += 1
        elif status not in ("improved", "baseline", "regressed", "reverted") or not _number(
            row.get("score")
        ):
            ignored[status] += 1
        else:
            parent = row.get("parent_hash")
            if parent is not None:
                label(parent, "parent_hash")
            eligible[key] = {
                "id": key,
                "parent": parent,
                "score": row["score"],
                "agent": label(row.get("agent_id"), "agent_id"),
                "shared": row.get("shared_state_hash"),
                "prior_shared": row.get("parent_shared_state_hash"),
            }
    branches = defaultdict(list)
    for item in eligible.values():
        parent = eligible.get(item["parent"])
        if parent is None:
            continue
        if item["prior_shared"] != parent["shared"]:
            ignored["shared_state_mismatch"] += 1
            continue
        branches[parent["id"]].append(item)
    divergences = []
    for key, children in branches.items():
        parent = eligible[key]
        lo, hi = min(children, key=lambda r: r["score"]), max(children, key=lambda r: r["score"])
        if lo["score"] < parent["score"] < hi["score"]:
            divergences.append(
                {
                    "parent": key,
                    "below": lo["id"],
                    "above": hi["id"],
                    "different_agents": lo["agent"] != hi["agent"],
                }
            )
    return {
        "kind": "coral",
        "sha256": fingerprint(evidence),
        "ignored": dict(ignored),
        "opposite_branches": divergences[:5],
        "summary": f"{len(members)} 份尝试中有 {len(eligible)} 份正式评分。"
        f"{len(divergences)} 个父版本同时存在分数更高和更低的子分支。",
        "challenge": "先查同一父版本的相反结果。核实评分方向、共享状态、修改和运行条件，再判断是否值得合并。不要按 Agent 名次归因。",
    }


def _evo(doc: dict) -> dict:
    results = _rows(doc["results"])
    edges, seen = [], set()
    for i, entry in enumerate(results):
        source = label(entry.get("observation_id"), "observation_id")
        if source in seen:
            raise ValueError("记忆搜索结果有重复的 observation_id")
        seen.add(source)
        for j, related in enumerate(_rows(entry.get("related_observations", []))):
            relation = related.get("relation")
            if relation not in ("contradicts", "supersedes"):
                continue
            edges.append(
                {
                    "from": source,
                    "relation": relation,
                    "to": label(related.get("observation_id"), "observation_id"),
                    "pointer": f"/results/{i}/related_observations/{j}",
                }
            )
    return {
        "kind": "evoscientist",
        "relations": edges[:10],
        "summary": f"检索到 {len(results)} 条经验，包含 {len(edges)} 条矛盾或取代关系。",
        "challenge": "用 read_memory 查看两端原文，找出旧经验失效的条件并留作反例。supersedes 从新指向旧。搜索结果不覆盖所有记忆。",
    }


def _training(doc: dict, metric: str) -> tuple[dict, dict]:
    remote = "rows" in doc
    name = "rows" if remote else "log_history"
    rows = _rows(doc[name])
    # Tracker event IDs need not equal optimizer steps. Never join on _step by default.
    axis = "train/global_step" if remote else "step"
    actual = metric
    if remote and not any(metric in r for r in rows):
        actual = "eval/" + metric[5:] if metric.startswith("eval_") else "train/" + metric
    points, invalid, ambiguous = {}, 0, set()
    for i, row in enumerate(rows):
        if actual not in row or row[actual] is None:
            continue
        step = row.get(axis)
        if not _number(step) or step < 0 or int(step) != step or not _number(row[actual]):
            invalid += 1
            continue
        step = int(step)
        if step in points:
            ambiguous.add(step)
        points[step] = {
            "value": row[actual],
            "pointer": f"/{name}/{i}/" + actual.replace("~", "~0").replace("/", "~1"),
        }
    for step in ambiguous:
        points.pop(step)
    info = {
        "kind": "wandb" if remote else "trainer",
        "metric": actual,
        "axis": axis,
        "rows": len(rows),
        "points": len(points),
        "ambiguous": sorted(ambiguous)[:8],
        "invalid": invalid,
    }
    caveat = ""
    if remote:
        for key in ("sampled", "exact", "truncated", "source_truncated"):
            if key in doc and type(doc[key]) is not bool:
                raise ValueError(f"W&B {key} 应为布尔值")
            info[key] = doc.get(key)
        info["coverage"] = {
            k: v
            for k, v in _object(doc.get("coverage", {})).items()
            if k in ("first_x", "last_x", "requested_min_step", "requested_max_step") and _number(v)
        }
        info["non_finite"] = _object(doc.get("non_finite_counts", {})).get(actual, 0)
        if type(info["non_finite"]) is not int:
            raise ValueError("W&B non_finite_counts 需要整数")
        caveat = (
            "只描述返回窗口。"
            if (
                info["exact"]
                and info["sampled"] is False
                and info["truncated"] is False
                and not info["source_truncated"]
                and not doc.get("source_values_truncated")
                and not info["non_finite"]
            )
            else "采样、截断、异常值或覆盖范围待核实。"
        )
    info["summary"] = (
        f"{actual} 有 {len(points)} 个唯一训练步，{len(ambiguous)} 个重复步，{invalid} 条缺坐标或无效。{caveat}"
    )
    info["challenge"] = (
        "请同时导出目标指标与 train/global_step。不能用 _step 猜测训练步。"
        if remote and not points
        else "先确认是同一运行、同一指标和相同的聚合窗口，再查验证集。曲线本身无法说明训练改动有效。"
    )
    return info, points


def leads(paths: list[Path], metric: str = "loss") -> list[dict]:
    """Compact questions to investigate. Never merge unrelated run histories automatically."""
    label(metric, "metric", 160)
    findings, series = [], {}
    for p in paths:
        name = label(p.name, "filename")
        if p.is_dir():
            result = _coral(p)
        else:
            raw = _raw(p)
            if p.suffix.lower() == ".tsv":
                result = _autoresearch(raw)
            else:
                doc = _object(parse_json(raw.decode("utf-8-sig")))
                if "results" in doc and isinstance(doc["results"], list):
                    result = _evo(doc)
                elif "log_history" in doc or ("rows" in doc and "run_id" in doc):
                    result, points = _training(doc, metric)
                    if result["kind"] in series:
                        raise ValueError("一次研究只选择一份 Trainer 与一份 W&B 导出")
                    series[result["kind"]] = points
                else:
                    raise ValueError(
                        "上下文支持 EvoScientist 搜索、Trainer 状态、W&B 历史、autoresearch TSV 和 CORAL attempts"
                    )
            result["sha256"] = digest(raw)
        findings.append({"source": name, **result})
    if len(series) == 2:
        a, b = series["trainer"], series["wandb"]
        common = sorted(a.keys() & b.keys())
        diff = [i for i in common if a[i]["value"] != b[i]["value"]]
        findings.append(
            {
                "kind": "overlap",
                "source": "Trainer / W&B",
                "common": len(common),
                "trainer_only": sorted(a.keys() - b.keys())[:5],
                "wandb_only": sorted(b.keys() - a.keys())[:5],
                "first_difference": {"step": diff[0], "trainer": a[diff[0]], "wandb": b[diff[0]]}
                if diff
                else None,
                "summary": f"共有 {len(common)} 个训练步，其中 {len(diff)} 处原始读数不同。"
                + (f"先核对第 {diff[0]} 步。" if diff else ""),
                "challenge": "此比较假设你选择了同一运行。先核实身份、精度和记录窗口。缺失不补零，读数不同不等于模型退化。",
            }
        )
    return findings
