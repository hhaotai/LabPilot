"""Bind one planned comparison to matching binary columns in the same local table."""

from __future__ import annotations

import csv
import io
import math
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from .analysis import Counts
from .evidence import _binary
from .sources import MAX_BYTES
from .study import digest, fingerprint, label


def score_shift(rule: dict, fact: dict, outcome: str) -> dict:
    """Closest achievable net count for a branch with a fixed binary paired table.

    Each changed binary cell moves the net by exactly one. This measures sensitivity,
    not the number of distinct affected examples or the probability of a correction.
    """
    n = fact["paired"]["n"]
    lo, hi = -n, n
    if "threshold" in rule:
        if outcome == rule["above"]:
            lo = max(lo, math.floor(rule["threshold"]) + 1)
        else:
            hi = min(hi, math.floor(rule["threshold"]))
    elif outcome == rule["above"]:
        lo = max(lo, math.floor(rule["high"]) + 1)
    elif outcome == rule["below"]:
        hi = min(hi, math.ceil(rule["low"]) - 1)
    else:
        lo = max(lo, math.ceil(rule["low"]))
        hi = min(hi, math.floor(rule["high"]))
    if lo > hi:
        raise ValueError("固定样本数下，指定的结果区间没有可达的配对净差")
    net = fact["value"]
    target = min(max(net, lo), hi)
    return {"n": n, "net": net, "target_net": target, "min_score_edits": abs(net - target)}


def _mcnemar_exact(gains: int, losses: int) -> float:
    """Two-sided exact McNemar p-value over discordant binary pairs."""
    n = gains + losses
    if n == 0:
        return 1.0
    m = min(gains, losses)
    if 2 * m == n:
        return 1.0
    if n <= 200:
        tail = math.ldexp(sum(math.comb(n, i) for i in range(m + 1)), -n)
    else:
        log2 = math.log(2.0)
        lg_n = math.lgamma(n + 1)
        terms = [
            lg_n - math.lgamma(i + 1) - math.lgamma(n - i + 1) - n * log2 for i in range(m + 1)
        ]
        peak = max(terms)
        tail = math.exp(peak) * sum(math.exp(t - peak) for t in terms)
    return min(1.0, 2.0 * tail)


def read_pair(path: Path, source: dict) -> dict:
    if not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise ValueError("缺少配对 CSV 或单文件超过 32 MiB")
    with path.open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("配对 CSV 超过 32 MiB")
    a, b = source["candidate"], source["reference"]
    if len({"id", label(a, "candidate"), label(b, "reference")}) != 3:
        raise ValueError("需要不同的 id、候选分数列和基线分数列")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    headings = reader.fieldnames or []
    if len(headings) != len(set(headings)) or not {"id", a, b} <= set(headings):
        raise ValueError(f"CSV 需要 id、{a}、{b}，不接受重复列")
    selected, examples = {}, {}
    counts = Counts()
    try:
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"第 {reader.line_num} 行列数不一致")
            key = label(row["id"], "id")
            if key in selected:
                raise ValueError("同一个 id 出现两次。请先明确重复实验的配对单位")
            x, y = _binary(row[a]), _binary(row[b])
            selected[key] = [x, y]
            counts.add({"score": x}, {"score": y})
            if x != y:
                examples.setdefault(
                    "gain" if x > y else "loss",
                    {"id": key, "line": reader.line_num, "candidate": x, "reference": y},
                )
    except csv.Error as exc:
        raise ValueError("无法解析配对 CSV") from exc
    if not selected or counts.n != source.get("expected", counts.n):
        raise ValueError("配对数量为空或不符合预期，暂不作判断")
    line = next((v["line"] for v in examples.values()), 1)
    return {
        "source": source,
        "line": line,
        "file_sha256": digest(raw),
        "signature": fingerprint([source, selected]),
        "value": counts.a - counts.b,
        "paired": {
            "n": counts.n,
            "candidate": counts.a,
            "reference": counts.b,
            "gains": counts.a_only,
            "losses": counts.b_only,
            "net_pp": 100.0 * (counts.a - counts.b) / counts.n,
            "mcnemar_p": _mcnemar_exact(counts.a_only, counts.b_only),
            "examples": examples,
        },
    }


def audit(
    path: Path, candidate: str, reference: str, expected: int | None, margin: str | None
) -> dict:
    """Answer a single paired question without creating or pre-registering a study."""
    source = {"path": path.name, "candidate": candidate, "reference": reference}
    if expected is not None:
        if expected < 1:
            raise ValueError("--expected 需要正整数")
        source["expected"] = expected
    result = read_pair(path, source)
    if margin is not None:
        value = Decimal(margin)
        if not value.is_finite() or not 0 <= value < 100 or value.as_tuple().exponent < -12:
            raise ValueError("--margin-pp 应在 0 到 100 之间，不含 100，最多 12 位小数")
        # Strict >, including when the requested percentage is exactly on a count boundary.
        threshold = math.floor(Fraction(value) * result["paired"]["n"] / 100)
        passed = result["value"] > threshold
        target = "otherwise" if passed else "above"
        shift = score_shift({"threshold": threshold, "above": "above"}, result, target)
        result["criterion"] = {
            "strict_margin_pp": str(value),
            "minimum_net": threshold + 1,
            "passed": passed,
            "sensitivity": shift,
        }
    return result


def render_audit(result: dict) -> str:
    src, data = result["source"], result["paired"]
    net = result["value"]
    lines = [
        f"{src['candidate']} 对 {src['reference']}  ·  {data['n']} 条配对",
        f"{data['candidate']} 对 {data['reference']}，净差 {net:+d}（{data['net_pp']:+.2f} 个百分点）",
        f"新增 {data['gains']}，丢失 {data['losses']}，双侧精确 McNemar p = {data['mcnemar_p']:.4g}",
    ]
    if rule := result.get("criterion"):
        shift = rule["sensitivity"]
        decision = "已超过" if rule["passed"] else "未超过"
        lines += [
            f"{decision} {rule['strict_margin_pp']} 个百分点的门槛，需要净增至少 {rule['minimum_net']} 条。",
            (
                f"固定配对，反转门槛判定至少相差 {shift['min_score_edits']} 个 0/1 评分单元"
                f"（净差 {net:+d} → {shift['target_net']:+d}）。"
            ),
        ]
    for kind, name in (("loss", "丢失"), ("gain", "新增")):
        if row := data["examples"].get(kind):
            lines.append(f"{name}举例  {src['path']}#L{row['line']}  ·  {row['id']}")
    return "\n".join(lines)
