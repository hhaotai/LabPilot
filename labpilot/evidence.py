"""Streaming adapters. Retain decisions and hashes, never free-form model outputs."""

from __future__ import annotations

import csv
import hashlib
import itertools
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path

from .study import Study, fingerprint, label, local_file, observe_watches, parse_json


@dataclass(frozen=True)
class Item:
    id: str
    group: str
    score: int
    line: int
    doc: str | None = None
    target: str | None = None
    prompt: str | None = None
    response: str | None = None
    request: str | None = None
    logged_score: int | None = None

    def compact(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v is not None}


def _binary(value: object) -> int:
    if type(value) in (int, bool, float) and value in (0, 1):
        return int(value)
    if value in ("0", "1"):
        return int(value)
    raise ValueError("仅支持高分更优的 0/1 逐项分数")


def _read_item(row: dict, line: int, measure: dict) -> Item | None:
    if not isinstance(row, dict):
        raise TypeError("每行必须是 JSON 对象或 CSV 记录")
    lm = measure["format"] == "lm-eval"
    if lm:
        if "filter" not in row:
            raise ValueError("缺少 filter，无法区分同一题的多种过滤器")
        if row["filter"] != measure["filter"]:
            return None
        for key in ("task", "version"):
            if key in row and str(row[key]) != measure[key]:
                raise ValueError(f"日志里的 {key} 与声明不符")
        for key in ("doc_hash", "target_hash", "prompt_hash"):
            label(row.get(key), key)
    metric = measure["metric"]
    if metric not in row:
        raise ValueError(f"缺少指标 {metric!r}")
    if (
        lm
        and "metrics" in row
        and (not isinstance(row["metrics"], list) or metric not in row["metrics"])
    ):
        raise ValueError("指标与 lm-eval 的 metrics 列表不符")
    key = row.get("doc_id" if lm else "id")
    if type(key) is int:
        key = str(key)
    key = label(key, "doc_id" if lm else "id")
    group = measure["task"] if lm else label(row.get("group", "all"), "group")

    def optional_hash(name: str) -> str | None:
        return label(row[name], name) if row.get(name) not in (None, "") else None

    response = optional_hash("response_hash")
    if "resps" in row and row["resps"] is not None:
        response = fingerprint(row["resps"])
    request = None
    if row.get("arguments") is not None:
        request = fingerprint(row["arguments"])

    original = value = _binary(row[metric])
    if measure.get("replay"):
        from .votes import replay

        value = replay(row, measure, value)
    return Item(
        key,
        group,
        value,
        line,
        optional_hash("doc_hash"),
        optional_hash("target_hash"),
        optional_hash("prompt_hash"),
        response,
        request,
        original if measure.get("replay") else None,
    )


def _rows(lines: Iterator[str], fmt: str) -> Iterator[tuple[int, dict]]:
    if fmt == "csv":
        reader = csv.DictReader(lines, strict=True)
        header = reader.fieldnames
        if not header or len(set(header)) != len(header) or "" in header:
            raise ValueError("CSV 列名缺失或重复")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"CSV 第 {reader.line_num} 行与表头列数不符")
            yield reader.line_num, row
    else:
        for number, text in enumerate(lines, 1):
            if text.strip():
                try:
                    yield number, parse_json(text)
                except ValueError as exc:
                    raise ValueError(f"第 {number} 行 JSON 无效") from exc


def read_run(path: Path, measure: dict, *, adapter=_read_item) -> dict:
    """Hash each input once and preserve physical row numbers for all adapters."""
    if not path.is_file():
        raise ValueError(f"缺少逐项记录 {path.name}")
    sha = hashlib.sha256()
    items = {}
    ignored = 0

    def lines() -> Iterator[str]:
        with path.open("rb") as source:
            for n, data in enumerate(source):
                sha.update(data)
                yield data.decode("utf-8-sig" if n == 0 else "utf-8")

    for number, row in _rows(lines(), measure["format"]):
        try:
            item = adapter(row, number, measure)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{path.name}:{number} · {exc}") from exc
        if item is None:
            ignored += 1
            continue
        if item.id in items:
            raise ValueError(f"{path.name}:{number} 重复 ID {item.id!r}，请先区分试次或过滤器")
        items[item.id] = item.compact()
    if not items:
        raise ValueError(f"{path.name} 没有符合条件的样本，请核对 filter 和任务")
    return {"sha256": sha.hexdigest(), "items": items, "ignored_by_filter": ignored}


def collect(study: Study) -> dict:
    spec = study.spec
    runs = [read_run(local_file(study.root, run["path"]), spec["measure"]) for run in spec["runs"]]
    return {"spec": spec, "runs": runs, "watch": observe_watches(study)}


def pair_items(evidence: dict) -> Iterator[tuple[str, str, dict | None, dict | None]]:
    a, b = [run["items"] for run in evidence["runs"]]
    for key in sorted(a.keys() | b.keys()):
        first, second = a.get(key), b.get(key)
        if first and second:
            for field in ("group", "doc", "target"):
                if first.get(field) != second.get(field):
                    raise ValueError(f"ID {key!r} 的 {field} 不一致或仅一侧提供，无法配对")
        yield key, (first or second)["group"], first, second


def sample_refs(
    evidence: dict, group: str | None = None, *, limit: int = 8, disagreements_only: bool = True
) -> list[dict]:
    """Bounded pointers into raw evidence. Prompt text stays on disk."""
    paths = [run["path"] for run in evidence["spec"]["runs"]]

    def refs():
        for key, name, a, b in pair_items(evidence):
            if group is not None and group != name:
                continue
            if disagreements_only and a and b and a["score"] == b["score"]:
                continue
            yield {
                "id": key,
                "group": name,
                **{
                    side: {
                        "path": path,
                        "line": row["line"],
                        "score": row["score"],
                        "logged_score": row.get("logged_score", row["score"]),
                    }
                    if row
                    else None
                    for path, row, side in zip(paths, (a, b), ("a", "b"))
                },
            }

    return list(itertools.islice(refs(), limit))
