"""Optional in-process bridge for a trusted Microsoft RD-Agent FTTrace.

No pickle loading, prompt submission or training. Call after selecting the
parent, before constructing the next proposal. The FT validation summary does
not identify all nuisance variables; the caller supplies runtime receipts.
"""

from __future__ import annotations

from typing import Any, Protocol

from .controls import controls
from .study import digest, label


class FTTraceLike(Protocol):
    def get_sota_experiment(self) -> Any: ...
    def exp2idx(self, exp: Any) -> int | list[int] | None: ...
    def idx2exp(self, idx: int) -> Any: ...
    def get_experiment_info(self, exp: Any) -> dict: ...


def _file_sha(contents: str) -> str:
    if not isinstance(contents, str) or not contents.strip():
        raise ValueError("FTTrace 缺少配置或数据处理脚本")
    return digest(contents.replace("\r\n", "\n").encode("utf-8"))


def proposal_context(
    trace: FTTraceLike,
    *,
    base_idx: int,
    receipts: dict[int, dict],
    dataset: str,
    metric: str,
    focus: str = "data_script",
) -> dict:
    """Find matched prior attempts for the selected parent vs an explicit baseline.

    Only get_experiment_info(...).benchmark[dataset][metric] is used. The
    FTTrace implementation at 484776c returns validation accuracy_summary there.
    Failed attempts with usable validation observations remain eligible.
    """
    parent = trace.get_sota_experiment()
    if parent is None:
        return {"next": {"kind": "choose_parent", "action": "尚无父实验，先明确基线和验证协议。"}}
    selected = trace.exp2idx(parent)
    if type(selected) is not int or selected < 0 or type(base_idx) is not int or base_idx < 0:
        raise ValueError("需要唯一的非负父实验和基线编号")
    if base_idx not in receipts or selected not in receipts:
        raise ValueError("需要基线和已选父实验的运行时条件，不能仅根据分数推断")
    rows = []
    skipped = []
    for idx, condition in sorted(receipts.items()):
        if type(idx) is not int or idx < 0:
            raise ValueError("实验编号应为非负整数")
        if condition.get("split") != "validation":
            skipped.append({"id": f"ft-{idx}", "reason": "non_validation"})
            continue
        for key in ("dataset_version", "mode", "protocol", "model"):
            label(condition.get(key), key)
        try:
            info = trace.get_experiment_info(trace.idx2exp(idx))
            score = info["benchmark"][dataset][metric]
            factors = {
                "config": _file_sha(info["config"]),
                "data_script": _file_sha(info["data_script"]),
            }
            if score is None:
                raise ValueError("缺少观测")
        except (KeyError, TypeError, IndexError, ValueError):
            if idx in (selected, base_idx):
                raise ValueError(f"实验 {idx} 缺少匹配的验证摘要、配置或脚本") from None
            skipped.append({"id": f"ft-{idx}", "reason": "incomplete_artifacts"})
            continue
        rows.append(
            {"id": f"ft-{idx}", "score": score, "factors": factors, "conditions": condition}
        )
    result = controls(
        {
            "base": f"ft-{base_idx}",
            "candidate": f"ft-{selected}",
            "focus": focus,
            "question": f"What validation contrast isolates {focus} for parent ft-{selected}?",
            "metric": f"{dataset}/{metric}",
            "runs": rows,
        }
    )
    result["excluded"].extend(skipped)
    result["provenance"] = "FTTrace.get_experiment_info / benchmark (validation accuracy_summary)"
    result["caveat"] = (
        "File hashes are proxies. Verify effective config, processed data and the raw OpenCompass rows."
    )
    return result
