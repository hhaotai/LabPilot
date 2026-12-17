"""Paired round contrasts and a prefix-only stopping policy on logged trajectories."""

from __future__ import annotations

import csv
import io
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import fsum, sqrt
from pathlib import Path
from statistics import NormalDist

from .analysis import Counts
from .study import digest, label

HEADER = ("group", "id", "trial", "r0", "r1", "r2", "r3", "r2_state")
STATES = ("unanimous", "split", "tie", "incomplete")
STEPS = ((0, 1), (1, 2), (2, 3), (0, 3))


def ballot_state(answers: list[str | None]) -> str:
    """Compute the decision feature without receiving a gold label or future observations."""
    if len(answers) != 3:
        raise ValueError("第二轮需要三个槽位")
    if any(not x for x in answers):
        return "incomplete"
    return {1: "unanimous", 2: "split", 3: "tie"}[len(set(answers))]


@dataclass(frozen=True)
class Trace:
    group: str
    question: str
    trial: str
    scores: tuple[int, ...]
    state: str
    line: int

    @property
    def stop(self) -> bool:
        return self.state == "unanimous"

    def witness(self) -> dict:
        return {
            "group": self.group,
            "id": self.question,
            "trial": self.trial,
            "scores": list(self.scores),
            "r2_state": self.state,
            "line": self.line,
        }


@dataclass(frozen=True)
class Panel:
    path: Path
    sha256: str
    rows: list[Trace]

    @classmethod
    def read(cls, path: Path) -> Panel:
        raw = path.read_bytes()
        table = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        if tuple(table.fieldnames or ()) != HEADER:
            raise ValueError("列名和顺序应为 " + ",".join(HEADER))
        rows, keys = [], set()
        for record in table:
            line = table.line_num
            if None in record or None in record.values():
                raise ValueError(f"第 {line} 行列数不一致")
            key = tuple(label(record[name], name, 256) for name in HEADER[:3])
            if key in keys:
                raise ValueError(f"第 {line} 行的 (group, id, trial) 重复，请核对运行标识")
            keys.add(key)
            scores = [record[name] for name in HEADER[3:7]]
            if any(s not in ("0", "1") for s in scores) or record["r2_state"] not in STATES:
                raise ValueError(f"第 {line} 行分数或第二轮状态无效，不能忽略未完成记录")
            rows.append(Trace(*key, tuple(map(int, scores)), record["r2_state"], line))
        if not rows:
            raise ValueError("输入没有轨迹")
        return cls(path.resolve(strict=True), digest(raw), rows)


def _interval(clusters: dict[str, list[int]], n: int, net: int) -> dict:
    """Delete an entire question, including all models and repeats, then re-form the ratio."""
    g = len(clusters)
    out = {
        "clusters": g,
        "method": "delete_one_question_normal",
        "se_pp": None,
        "ci95_pp": None,
        "reason": None,
    }
    if g < 2:
        out["reason"] = "one_cluster"
        return out
    if all(delta * n == net * size for size, delta in clusters.values()):
        out["reason"] = "no_cluster_variation"
        return out
    loo = [100 * (net - delta) / (n - size) for size, delta in clusters.values()]
    center = fsum(loo) / g
    se = sqrt((g - 1) / g * fsum((x - center) ** 2 for x in loo))
    half = NormalDist().inv_cdf(0.975) * se
    out.update(se_pp=se, ci95_pp=[100 * net / n - half, 100 * net / n + half])
    return out


def _contrast(rows: list[Trace], before: int, after: int, *, policy=False, infer=False) -> dict:
    """Compare later minus earlier. In policy mode compare the selected prefix minus R3."""
    count = Counts()
    clusters = defaultdict(lambda: [0, 0])
    for row in rows:
        a, b = row.scores[after], row.scores[before]
        if policy:
            a, b = (b if row.stop else a), a
        count.add({"score": a}, {"score": b})
        cluster = clusters[row.question]
        cluster[0] += 1
        cluster[1] += a - b
    out = {
        "n": count.n,
        "before_correct": count.b,
        "after_correct": count.a,
        "gains": count.a_only,
        "losses": count.b_only,
        "both": count.both,
        "neither": count.neither,
        "net": count.a - count.b,
        "gap_pp": float(count.lo),
    }
    if policy:
        skips = sum(r.stop for r in rows)
        out.update(
            skipped=skips,
            skipped_pct=100 * skips / count.n,
            avoided_errors=count.a_only,
            missed_corrections=count.b_only,
        )
    if infer:
        out["by_question_pp"] = (
            100 * fsum(delta / size for size, delta in clusters.values()) / len(clusters)
        )
        out["uncertainty"] = _interval(clusters, count.n, count.a - count.b)
    return out


def _audit(rows: list[Trace], *, infer: bool) -> dict:
    return {
        "rounds": {f"r{a}_r{b}": _contrast(rows, a, b, infer=infer) for a, b in STEPS},
        "policy": _contrast(rows, 2, 3, policy=True, infer=infer),
    }


def _matched_random(details: dict) -> dict:
    """Randomly stop k of n trials per group. Its expected outcome needs no simulation."""
    avoided = missed = 0.0
    for group in details.values():
        r = group["rounds"]["r2_r3"]
        fraction = group["policy"]["skipped"] / r["n"]
        avoided += fraction * r["losses"]
        missed += fraction * r["gains"]
    return {
        "avoided_errors": avoided,
        "missed_corrections": missed,
        "expected_net": avoided - missed,
    }


def _counterexamples(rows: list[Trace], declines: list[str]) -> dict:
    """Prefer policy witnesses from the same declining group, in deterministic order."""
    changes = defaultdict(dict)
    policy = {}
    within = defaultdict(dict)
    for row in rows:
        delta = row.scores[3] - row.scores[2]
        if delta:
            changes[row.question].setdefault(delta, row)
            if row.stop:
                key = "missed_correction" if delta == 1 else "avoided_error"
                policy.setdefault(key, row)
                within[row.group].setdefault(key, row)
    both = [q for q, dirs in changes.items() if len(dirs) == 2]
    pair = []
    if both:
        first = changes[min(both)]
        pair = [first[d].witness() for d in (1, -1)]
    focus = next((g for g in declines if len(within[g]) == 2), None)
    if focus is not None:
        policy = within[focus]
    return {
        "opposite_question_count": len(both),
        "opposite": pair,
        "policy": {key: row.witness() for key, row in policy.items()},
        "policy_focus_group": focus,
    }


def analyze(panel: Panel, expected: int | None = None) -> dict:
    """Retain all runs. Keep the denominators for model, question and trajectory distinct."""
    rows = panel.rows
    if expected is not None and (type(expected) is not int or expected < len(rows)):
        raise ValueError("预期轨迹数应为正整数，且不少于已读取的轨迹数")
    groups = defaultdict(list)
    questions = Counter()
    pairs = Counter()
    states = defaultdict(list)
    for r in rows:
        groups[r.group].append(r)
        questions[r.question] += 1
        pairs[r.group, r.question] += 1
        states[r.state].append(r)
    overall = _audit(rows, infer=True)
    third = overall["rounds"]["r2_r3"]
    details = {}
    shared = set(questions)
    for name, members in sorted(groups.items()):
        result = _audit(members, infer=False)
        questions_here = {r.question for r in members}
        shared.intersection_update(questions_here)
        result["n_questions"] = len(questions_here)
        group_end = result["rounds"]["r2_r3"]
        n, net = len(rows) - len(members), third["net"] - group_end["net"]
        result["without"] = (
            {"n": n, "net": net, "gap_pp": 100 * net / n, "reverses": net * third["net"] < 0}
            if n
            else None
        )
        details[name] = result
    matched = [r for r in rows if r.question in shared]
    declines = [name for name, g in details.items() if g["policy"]["net"] < 0]
    missing = expected - len(rows) if expected is not None else None
    bounds = {}
    if expected is not None:
        for key, net in (("r2_r3", third["net"]), ("policy", overall["policy"]["net"])):
            bounds[key] = [100 * (net - missing) / expected, 100 * (net + missing) / expected]
    return {
        "schema": "labpilot.rounds/1",
        "source": {"file": panel.path.name, "sha256": panel.sha256},
        "coverage": {
            "n": len(rows),
            "expected": expected,
            "missing": missing,
            "groups": len(groups),
            "questions": len(questions),
            "group_question_pairs": len(pairs),
            "repeated_pairs": sum(v > 1 for v in pairs.values()),
            "extra_trials": len(rows) - len(pairs),
            "common_questions": len(shared),
            "completion_bounds_pp": bounds,
        },
        **overall,
        "groups": details,
        "matched_random": _matched_random(details),
        "lower_scoring_groups": declines,
        "r2_states": {key: _contrast(states[key], 2, 3) for key in STATES if states[key]},
        "group_equal_pp": fsum(x["rounds"]["r2_r3"]["gap_pp"] for x in details.values())
        / len(details),
        "common_r2_r3": _contrast(matched, 2, 3, infer=True) if matched else None,
        "reversals": [k for k, v in details.items() if v["without"] and v["without"]["reverses"]],
        "examples": _counterexamples(rows, declines),
    }
