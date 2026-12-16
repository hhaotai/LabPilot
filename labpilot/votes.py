"""A narrow, auditable replay of lm-eval's GSM8K self-consistency vote.

References and MIT notice in THIRD_PARTY.md. Only the treatment of commas
before voting changes. Never silently discard parsing failures or break ties
differently. Reproduction of the logged winner and score is a precondition.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

PATTERN = re.compile(r"The answer is (\-?[0-9\.\,]*[0-9]+)")
TASKS = {"gsm8k_cot_self_consistency", "gsm8k_platinum_cot_self_consistency"}
VOTES = {"maj@8": 8, "maj@64": 64}


def canonical(value: str) -> str:
    for pattern in (",", r"\$", r"(?s).*#### ", r"\.$"):
        value = re.sub(pattern, "", value)
    return value.lower()


def score(row: dict, filter_name: str, *, merge: bool) -> tuple[str, int]:
    answers = row.get("resps")
    target = row.get("target")
    if (
        not isinstance(answers, list)
        or len(answers) != 1
        or not isinstance(answers[0], list)
        or not isinstance(target, str)
    ):
        raise ValueError("重评需要单请求的 resps 嵌套列表和字符串 target")
    k = VOTES[filter_name]
    if len(answers[0]) < k or len(answers[0]) > 64:
        raise ValueError(f"{filter_name} 的采样数必须在 {k} 到 64 之间")
    if any(not isinstance(text, str) for text in answers[0]):
        raise ValueError("此重评只接受文本回答")
    buckets = []
    for text in answers[0][:k]:
        hit = PATTERN.search(text)
        vote = hit.group(1) if hit else "[invalid]"
        buckets.append(vote.replace(",", "") if merge else vote)
    winner = Counter(buckets).most_common(1)[0][0]
    return winner, int(canonical(winner) == canonical(target))


def replay(row: dict, measure: dict, original: int) -> int:
    if measure["task"] not in TASKS or measure["metric"] != "exact_match":
        raise ValueError("仅支持 GSM8K self-consistency 的 exact_match 重评")
    name = measure["filter"]
    if name not in VOTES:
        raise ValueError("仅支持 maj@8 与 maj@64")
    if not isinstance(row.get("target"), str) or _hash(row["target"]) != row["target_hash"]:
        raise ValueError("target 与原始 target_hash 不符")
    winner, old = score(row, name, merge=False)
    if old != original or row.get("filtered_resps") != [winner]:
        raise ValueError("无法重现原投票或原分数，已停止反事实重评")
    return score(row, name, merge=True)[1]


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_demo(root: Path) -> Path:
    """Construct controls from the public report, not actual model generations."""
    spec = {
        "id": "comma-vote",
        "question": "在这三道构造题里，A 的 exact_match 严格高于 B 吗？",
        "scope": "参照 lm-eval #4678 的构造对照，非模型实测。每题 64 票，保留解析失败票与平票顺序。",
        "hypothesis": "A 的优势可能来自更准确的数值推理。",
        "alternative": "B 的等价数值写法分散了票数。",
        "falsifier": "如果保持所有回答不变，仅合并千分位写法就不再领先，则领先依赖计票规则。",
        "runs": [{"name": "集中写法", "path": "a.jsonl"}, {"name": "分散写法", "path": "b.jsonl"}],
        "measure": {
            "format": "lm-eval",
            "metric": "exact_match",
            "filter": "maj@64",
            "task": "gsm8k_cot_self_consistency",
            "version": "2.0",
            "expected": 3,
        },
        "rule": {"weight": "micro", "margin_pp": 0},
    }
    for side in ("a", "b"):
        with (root / f"{side}.jsonl").open("x", encoding="utf-8", newline="\n") as stream:
            for i, (goal, samples) in enumerate(
                (
                    (
                        "1000",
                        (["1,000"] * 20 if side == "b" else ["1000"] * 20)
                        + ["1000"] * 20
                        + ["900"] * 24,
                    ),
                    ("18", ["18"] * 36 + [None] * 28),
                    ("18", ["18"] * 28 + [None] * 36),
                )
            ):
                prompt = f"Constructed control {i}."
                doc = {"question": prompt, "answer": goal}
                row = {
                    "doc_id": i,
                    "doc": doc,
                    "target": goal,
                    "doc_hash": _hash(json.dumps(doc, indent=2, ensure_ascii=False)),
                    "prompt_hash": _hash(prompt),
                    "target_hash": _hash(goal),
                    "arguments": {"gen_args_0": {"arg_0": prompt, "arg_1": {"repeats": 64}}},
                    "resps": [[f"The answer is {v}." if v else "No final line." for v in samples]],
                    "filter": "maj@64",
                    "metrics": ["exact_match"],
                }
                winner, result = score(row, row["filter"], merge=False)
                row.update(filtered_resps=[winner], exact_match=result)
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    path = root / "study.json"
    with path.open("x", encoding="utf-8") as stream:
        json.dump(spec, stream, ensure_ascii=False, indent=2)
    return path
