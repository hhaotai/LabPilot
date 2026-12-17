"""Read two DebateLedger vLLM logs. Preserve the stored vote and replay Round 3 separately."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .analysis import Counts
from .evidence import Item, pair_items, read_run
from .study import fingerprint, label

STRATA = ("all", "aligned", "different", "unknown")
ENDPOINTS = ("logged", "r3_alpha")
ARMS = ("peer", "self")
LIMIT = (
    "仅描述两份日志的配对结果。起始选项逐槽相同不保证完整初稿、提示词或采样过程相同。"
    "事后分层不能识别同伴信息的因果效应。"
)
NEXT = "若要归因，先验证两臂逐槽复用了同一份初稿和相同预算，再比较只改变消息来源的对照。"


def top_votes(choices: list[str | None]) -> list[str | None]:
    """Ignore empty votes and keep the whole tie set in alphabetical order."""
    counts = Counter(choice for choice in choices if choice)
    top = max(counts.values(), default=0)
    return sorted(choice for choice, n in counts.items() if n == top) or [None]


@dataclass(frozen=True, kw_only=True)
class DebateItem(Item):
    protocol: dict
    initial: list
    votes: list
    gold: str
    logged_vote: str | None
    r3_vote: str | None
    r3_score: int


def _choice(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not re.fullmatch("[A-Z]", value):
        raise ValueError("仅支持 A 到 Z 的单选题，解析失败的选项请保留 null")
    return value


def _slots(states: list, stage: int) -> tuple[list[str], list[str | None]]:
    if not isinstance(states, list) or len(states) != 3:
        raise ValueError("每个阶段应有 3 个槽位")
    ids, choices = [], []
    for row in states:
        if (
            not isinstance(row, dict)
            or type(row.get("round_num")) is not int
            or row["round_num"] != stage
            or "answer" not in row
        ):
            raise ValueError("轨迹轮次或选项不完整")
        ids.append(label(row.get("agent_id"), "agent_id", 64))
        choices.append(_choice(row["answer"]))
    if len(set(ids)) != 3:
        raise ValueError("同一轮的槽位标识重复")
    return ids, choices


def _protocol(row: dict, ids: list) -> dict:
    fields = ("model_name", "benchmark", "enable_thinking", "backend", "vllm_dtype", "pre_reg_sha")
    result = {k: label(row.get(k), k) for k in fields}
    if row["enable_thinking"] not in ("on", "off"):
        raise ValueError("未知的思考模式")
    if type(row.get("vllm_seed")) is not int:
        raise ValueError("缺少明确的 vLLM 种子")
    temps = row.get("temperatures")
    if (
        not isinstance(temps, list)
        or len(temps) != len(ids)
        or any(type(t) not in (float, int) or not math.isfinite(t) or t < 0 for t in temps)
    ):
        raise ValueError("需要逐槽温度")
    return {
        **result,
        "agent_ids": ids,
        "temperatures": temps,
        "vllm_seed": row["vllm_seed"],
        "n_rounds": row["n_rounds"],
    }


def _adapt(row: dict, line: int, measure: dict) -> DebateItem:
    if not isinstance(row, dict) or row.get("self_only") is not measure["self_only"]:
        raise ValueError("请依次提供同伴讨论和自行修订两份日志，并确认 self_only")
    rounds = row.get("round_traces")
    if (
        type(row.get("n_rounds")) is not int
        or row["n_rounds"] != 3
        or not isinstance(rounds, list)
        or len(rounds) != 3
    ):
        raise ValueError("此适配器限定三轮记录，不混用第四轮或缺轮数据")
    ids, initial = _slots(row.get("initial_states"), 0)
    if initial != row.get("initial_answers"):
        raise ValueError("起始答案与初始状态不符")
    for stage, group in enumerate(rounds, 1):
        slots, votes = _slots(group, stage)
        if slots != ids:
            raise ValueError("同一题内槽位顺序发生变化")
    if votes != row.get("final_answers"):
        raise ValueError("末轮与日志最终选项不符")
    gold = _choice(row.get("correct_label"))
    if (
        gold is None
        or "majority_answer" not in row
        or type(row.get("majority_correct")) is not bool
    ):
        raise ValueError("缺少正确选项、日志投票或布尔正误标记")
    stored = _choice(row["majority_answer"])
    if (stored == gold) != row["majority_correct"]:
        raise ValueError("日志投票与正误标记不符")
    # The trace's tie-break need not be the documented alphabetical rule.
    modes = top_votes(votes)
    if stored not in modes:
        raise ValueError("日志投票不在末轮得票最多的候选中")
    return DebateItem(
        id=label(row.get("question_id"), "question_id"),
        group=label(row.get("category"), "category"),
        line=line,
        target=fingerprint(gold),
        score=int(row["majority_correct"]),
        protocol=_protocol(row, ids),
        initial=initial,
        votes=votes,
        gold=gold,
        logged_vote=stored,
        r3_vote=modes[0],
        r3_score=int(modes[0] == gold),
    )


def _stats(count: Counts) -> dict:
    return {
        "n": count.n,
        "peer_correct": count.a,
        "self_correct": count.b,
        "peer_only": count.a_only,
        "self_only": count.b_only,
        "both": count.both,
        "neither": count.neither,
        "gap_pp": float(count.lo) if count.n else None,
    }


def _alignment(a: dict, b: dict) -> str:
    if None in a["initial"] or None in b["initial"]:
        return "unknown"
    return "aligned" if a["initial"] == b["initial"] else "different"


def _witness(key: str, alignment: str, a: dict, b: dict) -> dict:
    keep = ("line", "initial", "votes", "logged_vote", "r3_vote", "score", "r3_score")
    return {
        "id": key,
        "category": a["group"],
        "alignment": alignment,
        "gold": a["gold"],
        **{side: {k: row.get(k) for k in keep} for side, row in zip(ARMS, (a, b))},
    }


def audit(peer: Path, self_only: Path, expected: int | None = None) -> dict:
    """Reject incomplete pairs and protocol drift before computing either contrast."""
    if expected is not None and expected < 1:
        raise ValueError("预期题数应为正数")
    paths = (peer, self_only)
    runs = [
        read_run(path, {"format": "jsonl", "self_only": side == "self"}, adapter=_adapt)
        for path, side in zip(paths, ARMS)
    ]
    protocol = next(iter(runs[0]["items"].values()))["protocol"]
    sources = {}
    for side, path, run in zip(ARMS, paths, runs):
        items = run["items"]
        if expected is not None and len(items) != expected:
            raise ValueError(f"{side} 有 {len(items)} 题，预期 {expected} 题")
        sources[side] = {
            "file": label(path.name, "file"),
            "sha256": run["sha256"],
            "n": len(items),
            "vote_changes": sum(r.get("logged_vote") != r.get("r3_vote") for r in items.values()),
            "score_changes": sum(r["score"] != r["r3_score"] for r in items.values()),
        }
    counts = {name: {k: Counts() for k in STRATA} for name in ENDPOINTS}
    witnesses = []
    for key, _, a, b in pair_items({"runs": runs}):
        if a is None or b is None:
            raise ValueError(f"{key} 未同时出现在两份日志，不能只保留交集")
        for row in (a, b):
            if row["protocol"] != protocol:
                diff = [k for k, v in protocol.items() if row["protocol"][k] != v]
                raise ValueError(f"{key} 的实验设置不一致 {diff}")
        group = _alignment(a, b)
        for name, field in zip(ENDPOINTS, ("score", "r3_score")):
            for part in ("all", group):
                counts[name][part].add({"score": a[field]}, {"score": b[field]})
        if (
            any(r.get("logged_vote") != r.get("r3_vote") for r in (a, b))
            or a["score"] != b["score"]
            or a["r3_score"] != b["r3_score"]
        ):
            witnesses.append(_witness(key, group, a, b))
    return {
        "schema": "labpilot.debate/1",
        "protocol": protocol,
        "expected": expected,
        "sources": sources,
        "question_set_sha256": fingerprint(sorted(runs[0]["items"].keys())),
        "endpoints": {
            name: {k: _stats(count) for k, count in groups.items()}
            for name, groups in counts.items()
        },
        "witnesses": sorted(witnesses, key=lambda w: w["peer"]["line"]),
        "limit": LIMIT,
        "next": NEXT,
    }
