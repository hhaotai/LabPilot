"""Exact finite-population contrasts. No statistical or causal extrapolation."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction

from .evidence import pair_items

Q = Fraction


@dataclass
class Counts:
    n: int = 0
    a: int = 0
    b: int = 0
    missing_a: int = 0
    missing_b: int = 0
    a_only: int = 0
    b_only: int = 0
    both: int = 0
    neither: int = 0

    def add(self, a: dict | None, b: dict | None) -> None:
        self.n += 1
        self.a += a["score"] if a else 0
        self.b += b["score"] if b else 0
        self.missing_a += int(a is None)
        self.missing_b += int(b is None)
        if a and b:
            if a["score"] and b["score"]:
                self.both += 1
            elif a["score"]:
                self.a_only += 1
            elif b["score"]:
                self.b_only += 1
            else:
                self.neither += 1

    @property
    def lo(self) -> Q:
        return Q(100 * (self.a - self.b - self.missing_b), self.n)

    @property
    def hi(self) -> Q:
        return Q(100 * (self.a - self.b + self.missing_a), self.n)

    @property
    def complete(self) -> bool:
        return not (self.missing_a + self.missing_b)


def position(lo: Q, hi: Q, margin: Q) -> str:
    if lo > margin:
        return "supported"
    if hi <= margin:
        return "not_met"
    return "undecided"


def contrast(lo: Q, hi: Q, margin: Q, a: Q) -> dict:
    return {
        "gap_pp": float(lo) if lo == hi else None,
        "a_pct": float(a) if lo == hi else None,
        "b_pct": float(a - lo) if lo == hi else None,
        "bounds_pp": [float(lo), float(hi)],
        "status": position(lo, hi, margin),
    }


def _flip_distance(
    groups: dict[str, Counts], total: Counts, weight: str, margin: Q, delta: Q
) -> dict | None:
    """Fewest individual 0/1 changes to cross the specified strict threshold.

    For a supported claim, every A success and B failure can reduce the gap.
    Otherwise the candidates are A failures and B successes. Each costs one,
    so sorting by descending change in the gap gives the exact minimum.
    """
    reduce = delta > margin
    distance = abs(delta - margin)
    used = 0
    for name, c in sorted(groups.items(), key=lambda it: (it[1].n, it[0])):
        influence = Q(100, total.n if weight == "micro" else len(groups) * c.n)
        available = c.a + c.n - c.b if reduce else c.b + c.n - c.a
        if not available:
            continue
        # Reaching equality refutes "strictly greater". Restoring it requires one more.
        need = -(-distance // influence) if reduce else distance // influence + 1
        if need <= available:
            return {
                "min_score_edits": used + need,
                "direction": "decrease" if reduce else "increase",
                "last_group": name,
                "last_edit_pp": float(influence),
            }
        distance -= influence * available
        used += available
    return None


def analyze(evidence: dict, rule: dict | None = None) -> dict:
    """Evaluate A - B > margin in percentage points, under two declared estimands."""
    spec = evidence["spec"]
    rule = rule or spec["rule"]
    weight = rule["weight"]
    margin = Q(str(rule.get("margin_pp", 0)))
    groups = defaultdict(Counts)
    total = Counts()
    input_diff = input_unknown = 0
    missing = []
    for key, name, a, b in pair_items(evidence):
        total.add(a, b)
        groups[name].add(a, b)
        if not a or not b:
            missing.append((key, name, "a" if not a else "b"))
        elif not a.get("prompt") or not b.get("prompt"):
            input_unknown += 1
        elif a["prompt"] != b["prompt"]:
            input_diff += 1

    k = len(groups)
    expected = spec["measure"].get("expected")
    if expected is not None and total.n > expected:
        raise ValueError(f"两侧 ID 并集为 {total.n}，超过预期 {expected}，请核对任务及数据版本")
    if not total.n:
        raise ValueError("无可比较的样本")

    macro_lo = sum(c.lo for c in groups.values()) / k
    macro_hi = sum(c.hi for c in groups.values()) / k
    micro = contrast(total.lo, total.hi, margin, Q(100 * total.a, total.n))
    macro = contrast(
        macro_lo, macro_hi, margin, sum(Q(100 * c.a, c.n) for c in groups.values()) / k
    )
    selected = micro if weight == "micro" else macro
    incomplete_population = expected is not None and expected != total.n
    summary = {
        "measure": spec["measure"],
        "weight": weight,
        "margin_pp": float(margin),
        "claim": "A - B > margin_pp",
        "union_n": total.n,
        "groups_n": k,
        "paired_n": total.n - len(missing),
        "counts": vars(total),
        "missing_both_n": (expected - total.n if expected else None),
        "coverage": "unknown"
        if expected is None
        else "short"
        if incomplete_population
        else "count_matches",
        "micro": micro,
        "macro": macro,
        "status": "undecided" if incomplete_population else selected["status"],
        "input": {"different_prompt_hash": input_diff, "unknown_prompt_hash": input_unknown},
        "weight_sensitive": micro["status"] != macro["status"],
        "switch_at_macro_share": None,
        "score_sensitivity": None,
        "groups": [],
        "leave_one_out_changes": [],
        "recover_first": [],
    }
    if missing:

        def priority(row):
            return (groups[row[1]].n if weight == "macro" else 1, row[0])

        for key, name, side in sorted(missing, key=priority)[:8]:
            summary["recover_first"].append(
                {
                    "id": key,
                    "group": name,
                    "side": side,
                    "range_reduction_pp": float(
                        Q(100, total.n if weight == "micro" else k * groups[name].n)
                    ),
                }
            )

    if total.complete and not incomplete_population:
        if total.lo != macro_lo and summary["weight_sensitive"]:
            summary["switch_at_macro_share"] = float((margin - total.lo) / (macro_lo - total.lo))
        delta = total.lo if weight == "micro" else macro_lo
        summary["score_sensitivity"] = _flip_distance(groups, total, weight, margin, delta)

    for name, c in sorted(groups.items()):
        group = {
            "group": name,
            **vars(c),
            "gap_pp": float(c.lo) if c.complete else None,
            "bounds_pp": [float(c.lo), float(c.hi)],
            "without_gap_pp": None,
            "without_status": None,
        }
        if k > 1 and total.complete and not incomplete_population:
            without = (
                (total.lo * total.n - c.lo * c.n) / (total.n - c.n)
                if weight == "micro"
                else (macro_lo * k - c.lo) / (k - 1)
            )
            group.update(
                without_gap_pp=float(without), without_status=position(without, without, margin)
            )
            if group["without_status"] != selected["status"]:
                summary["leave_one_out_changes"].append(name)
        summary["groups"].append(group)
    return summary
