"""Qualitative experimental design over explicit, falsifiable predictions.

No priors are inferred. A surviving explanation has merely avoided the declared
counterexamples. Reports distinguish unknown predictions from observations.
"""

from __future__ import annotations

import re
from itertools import combinations
from math import isfinite

from .study import fields, label

MODES = ("read", "analyze", "run")
MODE_NAMES = {"read": "查现有证据", "analyze": "做对照分析", "run": "设计新实验"}


def _id(key: str) -> str:
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,62}", label(key, "id")):
        raise ValueError("研究标识符需要小写英文字母开头，可含数字、下划线和连字符")
    return key


def _map(value, name, low=1, high=32):
    if not isinstance(value, dict) or not low <= len(value) <= high:
        raise ValueError(f"{name} 需要 {low} 到 {high} 个具名条目")
    for key in value:
        _id(key)


def prediction(test: dict, hypothesis: str) -> set[str]:
    value = test["predicts"][hypothesis]
    if value == "*":
        return set(test["outcomes"])
    return {value} if isinstance(value, str) else set(value)


def _measurement(read: dict, outcomes: dict) -> None:
    fields(
        read,
        {
            "path",
            "pointer",
            "candidate",
            "reference",
            "expected",
            "threshold",
            "above",
            "otherwise",
            "low",
            "high",
            "below",
            "between",
        },
        "read",
    )
    label(read.get("path"), "read.path", 1024)
    if {"candidate", "reference", "expected"}.intersection(read):
        a, b = (label(read.get(key), key) for key in ("candidate", "reference"))
        if "pointer" in read or len({"id", a, b}) != 3:
            raise ValueError("配对 CSV 需要 id 和两列不同的分数，不接受 pointer")
        if "expected" in read and (type(read["expected"]) is not int or read["expected"] <= 0):
            raise ValueError("expected 需要正整数")
    elif not label(read.get("pointer"), "read.pointer", 600).startswith("/"):
        raise ValueError("read.pointer 需要指向 JSON 中的单个值")
    if set(read) == {"path", "pointer"}:
        return
    has_band = bool({"low", "high", "below", "between"}.intersection(read))
    has_threshold = bool({"threshold", "otherwise"}.intersection(read))
    if has_band and has_threshold:
        raise ValueError("threshold 与 low/high 区间分桶不能同时使用")
    if has_band:
        low, high = read.get("low"), read.get("high")
        if (
            type(low) not in (float, int)
            or type(high) not in (float, int)
            or not (isfinite(low) and isfinite(high))
            or low > high
        ):
            raise ValueError("low 和 high 需要有限数值且满足 low <= high")
        chosen = [read.get("below"), read.get("between"), read.get("above")]
        if len(set(chosen)) != 3 or set(chosen) != set(outcomes):
            raise ValueError("区间比较需要三个不同的结果，分别对应 below、between、above")
        return
    threshold = read.get("threshold")
    if type(threshold) not in (float, int) or not isfinite(threshold):
        raise ValueError("threshold 需要有限的数值")
    if {read.get("above"), read.get("otherwise")} != set(outcomes):
        raise ValueError("数值比较需要两个不同的结果，分别对应严格大于、其余情况")


def validate_plan(plan: dict) -> None:
    fields(
        plan,
        {
            "question",
            "decision",
            "scope",
            "origin",
            "prior_work",
            "hypotheses",
            "experiments",
            "gate",
        },
        "plan",
    )
    for key in ("question", "decision", "scope", "origin"):
        label(plan.get(key), key, 2000)
    papers = plan.get("prior_work", [])
    if not isinstance(papers, list) or len(papers) > 64:
        raise ValueError("prior_work 应为至多 64 条已读材料")
    for paper in papers:
        fields(paper, {"source", "finding", "gap"}, "prior_work")
        for key in ("source", "finding", "gap"):
            label(paper.get(key), key, 1600)

    hyps, tests = plan.get("hypotheses"), plan.get("experiments")
    _map(hyps, "hypotheses", 2, 20)
    _map(tests, "experiments")
    for text in hyps.values():
        label(text, "hypothesis", 1600)
    if len(set(hyps.values())) != len(hyps):
        raise ValueError("相同的解释只能列一次")
    for key, test in tests.items():
        fields(
            test,
            {"action", "mode", "requires", "when", "required", "outcomes", "predicts", "read"},
            key,
        )
        label(test.get("action"), "action", 1600)
        if test.get("mode") not in MODES or type(test.get("required", False)) is not bool:
            raise ValueError(f"{key} 需要 mode 为 read、analyze 或 run，required 为布尔值")
        deps = test.get("requires", [])
        if not isinstance(deps, list) or len(set(deps)) != len(deps) or set(deps) - tests.keys():
            raise ValueError(f"{key} 的 requires 必须列出不同的已声明实验")
        outcomes, predictions = test.get("outcomes"), test.get("predicts")
        _map(outcomes, "outcomes", 2, 12)
        for result in outcomes.values():
            label(result, "outcome", 1200)
        if not isinstance(predictions, dict) or predictions.keys() != hyps.keys():
            raise ValueError(f"{key} 要为每个解释给出预测，不能预测时明确写 *")
        for h, val in predictions.items():
            if (
                not isinstance(val, (str, list))
                or not val
                or (isinstance(val, list) and any(not isinstance(v, str) for v in val))
                or prediction(test, h) - outcomes.keys()
            ):
                raise ValueError(f"{key} 对 {h} 的预测应为结果 ID、ID 数组或 *")
        if "read" in test:
            _measurement(test["read"], outcomes)
    for key, test in tests.items():
        when = test.get("when", {})
        if not isinstance(when, dict) or set(when) - set(test.get("requires", [])):
            raise ValueError(f"{key} 的 when 只能引用已声明的前置实验")
        if any(result not in tests[dep]["outcomes"] for dep, result in when.items()):
            raise ValueError(f"{key} 的前置条件引用了未知结果")
    if "gate" in plan:
        gate = plan["gate"]
        fields(gate, {"need", "pass", "fail"}, "gate")
        _map(gate.get("need"), "gate.need")
        for outcome in ("pass", "fail"):
            label(gate.get(outcome), outcome, 1200)
        for dep, value in gate["need"].items():
            if dep not in tests or value not in tests[dep]["outcomes"]:
                raise ValueError("gate.need 引用了不存在的实验或结果")
            seen, stack = set(), [dep]
            while stack:
                node = stack.pop()
                if node in seen:
                    continue
                seen.add(node)
                for parent, required in tests[node].get("when", {}).items():
                    if gate["need"].get(parent) != required:
                        raise ValueError("gate.need 应包括触发后续实验的前置结果")
                stack.extend(tests[node].get("requires", []))
    todo = set(tests)
    while todo:
        ready = {k for k in todo if not todo.intersection(tests[k].get("requires", []))}
        if not ready:
            raise ValueError("实验之间存在循环依赖")
        todo -= ready


def separation(allowed: dict[str, set[str]], outcomes: dict) -> dict:
    """Measure differences between predictions, without imposing a prior on outcomes."""
    pairs = list(combinations(allowed, 2))
    exclusive = sum(len(allowed[a] ^ allowed[b]) for a, b in pairs)
    return {
        "separates": [[a, b] for a, b in pairs if allowed[a].isdisjoint(allowed[b])],
        "exclusive_fraction": exclusive / (max(1, len(pairs)) * len(outcomes)),
        "two_sided": sum(
            bool(allowed[a] - allowed[b]) and bool(allowed[b] - allowed[a]) for a, b in pairs
        ),
    }


def forecast(test: dict, live: list[str]) -> dict:
    """Rank under the worst compatible outcome. Never assume equal probabilities."""
    allowed = {h: prediction(test, h) for h in live}
    branches = {}
    for key, meaning in test["outcomes"].items():
        retain = [h for h in live if key in allowed[h]]
        branches[key] = {
            "meaning": meaning,
            "retain": retain,
            "challenge": [h for h in live if h not in retain],
        }
    return {
        "branches": branches,
        "guaranteed": len(live) - max(len(b["retain"]) for b in branches.values()),
        "possible": len(live) - min(len(b["retain"]) for b in branches.values()),
        **separation(allowed, test["outcomes"]),
        "constrained": sum(len(a) < len(branches) for a in allowed.values()),
    }


def _gate(plan: dict, accepted: dict[str, str], skipped: set[str] | None = None) -> dict | None:
    if "gate" not in plan:
        return None
    rule = plan["gate"]
    skipped = skipped or set()
    unmet = [
        k for k, v in rule["need"].items() if (k in accepted and accepted[k] != v) or k in skipped
    ]
    missing = [k for k in rule["need"] if k not in accepted and k not in skipped]
    if unmet:
        return {"state": "fail", "why": unmet, "action": rule["fail"]}
    if missing:
        return {"state": "pending", "why": missing, "action": "尚缺 " + ", ".join(missing)}
    return {"state": "pass", "why": list(rule["need"]), "action": rule["pass"]}


def decide(plan: dict, accepted: dict[str, str]) -> dict:
    """Use only current, reviewed observations. Make dependencies and ties visible."""
    tests = plan["experiments"]
    rejected = {
        h: [k for k, outcome in accepted.items() if outcome not in prediction(tests[k], h)]
        for h in plan["hypotheses"]
    }
    live = [h for h, challenged in rejected.items() if not challenged]
    rejected = {h: reasons for h, reasons in rejected.items() if reasons}
    pending = {k: v for k, v in tests.items() if k not in accepted}
    skipped = {
        k
        for k, t in pending.items()
        if any(
            dep in accepted and accepted[dep] != outcome
            for dep, outcome in t.get("when", {}).items()
        )
    }
    while True:
        extra = {k for k, t in pending.items() if skipped.intersection(t.get("requires", []))}
        if extra <= skipped:
            break
        skipped.update(extra)
    pending = {k: v for k, v in pending.items() if k not in skipped}
    forecasts = {k: forecast(t, live) for k, t in pending.items()}
    gate = _gate(plan, accepted, skipped)
    needed = {k for k, t in pending.items() if t.get("required") or forecasts[k]["constrained"]}
    if gate and gate["state"] == "pending":
        needed.update(k for k in gate["why"] if k in pending)
    # An otherwise uninformative prerequisite may unlock a decisive experiment.
    while True:
        previous = len(needed)
        needed.update(
            d for k in list(needed) for d in pending[k].get("requires", []) if d in pending
        )
        if len(needed) == previous:
            break

    ranking, deferred = [], []
    for key, t in pending.items():
        missing = [d for d in t.get("requires", []) if d not in accepted]
        if missing:
            deferred.append({"id": key, "waiting_for": missing})
            continue
        ranking.append(
            {
                "id": key,
                "mode": t["mode"],
                "action": t["action"],
                "required": t.get("required", False),
                "needed": key in needed,
                **forecasts[key],
            }
        )
    # Stable sort leaves equal designs in the author's declaration order.
    ranking.sort(
        key=lambda r: (
            -int(r["needed"]),
            -r["guaranteed"],
            -len(r["separates"]),
            -int(r["required"]),
            -r["exclusive_fraction"],
            -r["two_sided"],
            -r["constrained"],
            MODES.index(r["mode"]),
        )
    )
    choice = ranking[0] if ranking and ranking[0]["needed"] and live else None
    if not live:
        state = "reframe"
        notice = "所有候选都遇到反例。先查测量与假设遗漏，保留反例后再修改问题。"
    elif choice:
        state = "investigate"
        notice = "先核对已有材料，缺证据时再决定是否执行。"
    elif len(live) == 1:
        state = "bounded"
        notice = "现有方案只剩一种相容解释。可限定范围写下判断，仍需警惕未列出的解释。"
    else:
        state = "indistinguishable"
        notice = "现有观察不能区分剩余解释。需要提出预测不同的对照，重复原比较无法区分。"
    indistinguishable = [
        [a, b]
        for a, b in combinations(live, 2)
        if all(prediction(t, a) == prediction(t, b) for t in pending.values())
    ]
    return {
        "state": state,
        "gate": gate if live else None,
        "notice": notice,
        "live": live,
        "challenged": rejected,
        "identical_predictions": indistinguishable,
        "skipped": sorted(skipped),
        "next": choice["id"] if choice else None,
        "ranking": ranking,
        "deferred": deferred,
    }
