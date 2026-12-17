"""Local, declarative study files. No evaluation code is imported or executed."""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROLES = {"input", "scorer", "data", "training", "environment"}
FORMATS = {"jsonl", "csv", "lm-eval"}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def encode(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def fingerprint(value: Any) -> str:
    return digest(encode(value))


def _object(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"重复的 JSON 字段 {key!r}")
        result[key] = value
    return result


def _invalid_number(value: str) -> None:
    raise ValueError(f"不支持的数值 {value!r}")


def parse_json(text: str) -> Any:
    return json.loads(text, object_pairs_hook=_object, parse_constant=_invalid_number)


def label(value: Any, key: str, limit: int = 512, *, allow_tab: bool = False) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"{key} 需要非空字符串，长度上限为 {limit}")
    allowed_space = ("\u3000", "\u00a0", "\t") if allow_tab else ("\u3000", "\u00a0")
    if any(not ch.isprintable() and ch not in allowed_space for ch in value):
        raise ValueError(f"{key} 含控制字符或不可见字符")
    return value


def fields(value: Any, allowed: set[str], place: str) -> None:
    if not isinstance(value, dict):
        raise TypeError(f"{place} 应为 JSON 对象")
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise ValueError(f"{place} 有未识别字段 {unknown}")


def local_file(root: Path, name: str) -> Path:
    """Resolve both links and .., including for paths read from a manifest."""
    path = Path(label(name, "path", 1024))
    if path.anchor or path.drive or ":" in name:
        raise ValueError(f"只接受项目相对路径 {name!r}")
    target = (root / path).resolve()
    if not target.is_relative_to(root) or target == root:
        raise ValueError(f"路径超出研究目录 {name!r}")
    return target


def check_rule(rule: dict) -> None:
    fields(rule, {"weight", "margin_pp"}, "rule")
    weight = rule.get("weight")
    if weight not in ("micro", "macro"):
        raise ValueError("rule.weight 应为 micro 或 macro")
    margin = rule.get("margin_pp", 0)
    if type(margin) not in (int, float) or not 0 <= margin <= 100:
        raise ValueError("rule.margin_pp 应介于 0 和 100 个百分点之间")


def validate(spec: dict) -> None:
    fields(
        spec,
        {
            "id",
            "question",
            "hypothesis",
            "alternative",
            "falsifier",
            "scope",
            "runs",
            "measure",
            "rule",
            "watch",
        },
        "study",
    )
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", label(spec.get("id"), "id")):
        raise ValueError("id 仅接受 1–64 位小写英文、数字、下划线和连字符，以字母或数字开头")
    for key in ("question", "scope", "hypothesis", "alternative", "falsifier"):
        if key in ("question", "scope") or key in spec:
            label(spec.get(key), key, 2000)
    check_rule(spec.get("rule"))
    measure = spec.get("measure")
    fields(
        measure, {"format", "metric", "expected", "filter", "task", "version", "replay"}, "measure"
    )
    fmt = label(measure.get("format"), "format")
    if fmt not in FORMATS:
        raise ValueError(f"不支持的格式 {fmt!r}")
    label(measure.get("metric"), "metric")
    for key in ("task", "version", "filter"):
        if key in measure or fmt == "lm-eval":
            label(measure.get(key), f"measure.{key}")
    if fmt != "lm-eval" and "filter" in measure:
        raise ValueError("filter 只应用于 lm-eval 日志")
    if "replay" in measure and (fmt != "lm-eval" or measure["replay"] != "merge-commas"):
        raise ValueError("仅支持 lm-eval 的 merge-commas 重评")
    n = measure.get("expected")
    if "expected" in measure and (type(n) is not int or n <= 0):
        raise ValueError("measure.expected 必须是正整数")
    runs = spec.get("runs")
    if not isinstance(runs, list) or len(runs) != 2:
        raise ValueError("请按 A、B 顺序提供两次运行")
    for run in runs:
        fields(run, {"name", "path"}, "run")
        label(run.get("name"), "run.name")
        label(run.get("path"), "run.path")
    if runs[0]["name"] == runs[1]["name"]:
        raise ValueError("请用不同的名称区分 A 与 B")
    watches = spec.get("watch", [])
    if not isinstance(watches, list):
        raise TypeError("watch 必须是数组")
    for watch in watches:
        fields(watch, {"role", "path", "pointer", "when"}, "watch")
        if label(watch.get("role"), "watch.role") not in ROLES:
            raise ValueError(f"watch.role 可选值为 {sorted(ROLES)}")
        label(watch.get("path"), "watch.path")
        if "pointer" in watch:
            label(watch["pointer"], "pointer")
        if "when" in watch:
            cond = watch["when"]
            fields(cond, {"path", "pointer", "equals"}, "when")
            label(cond.get("path"), "when.path")
            label(cond.get("pointer"), "when.pointer")
            if "equals" not in cond or isinstance(cond["equals"], (dict, list)):
                raise ValueError("when.equals 必须指定 JSON 标量")
            if type(cond["equals"]) is float and not math.isfinite(cond["equals"]):
                raise ValueError("when.equals 不是有限数值")


@dataclass(frozen=True)
class Study:
    path: Path
    spec: dict

    @property
    def root(self) -> Path:
        return self.path.parent

    @property
    def name(self) -> str:
        return self.spec["id"]

    @classmethod
    def open(cls, path: Path) -> Study:
        path = path.resolve(strict=True)
        if not path.is_file():
            raise ValueError("请指定 study.json 文件")
        spec = parse_json(path.read_text(encoding="utf-8-sig"))
        validate(spec)
        paths = [local_file(path.parent, run["path"]) for run in spec["runs"]]
        if paths[0] == paths[1]:
            raise ValueError("A、B 不能引用同一个文件")
        for watch in spec.get("watch", []):
            local_file(path.parent, watch["path"])
            if "when" in watch:
                local_file(path.parent, watch["when"]["path"])
        return cls(path, spec)


def select_json(raw: bytes, pointer: str) -> Any:
    if not pointer.startswith("/") or re.search(r"~(?![01])", pointer):
        raise ValueError(f"无效 JSON Pointer {pointer!r}")
    obj = parse_json(raw.decode("utf-8-sig"))
    for part in pointer[1:].split("/"):
        key = part.replace("~1", "/").replace("~0", "~")
        if isinstance(obj, list) and re.fullmatch(r"0|[1-9][0-9]*", key) and int(key) < len(obj):
            obj = obj[int(key)]
        elif isinstance(obj, dict) and key in obj:
            obj = obj[key]
        else:
            raise ValueError(f"找不到配置字段 {pointer!r}")
    return obj


def observe_watches(study: Study) -> list[dict]:
    """Preserve both the raw file hash and the selected value's fingerprint."""
    hashes = {}
    watches = []
    for spec in study.spec.get("watch", []):
        item = {"spec": spec, "active": True}
        try:
            if cond := spec.get("when"):
                src = local_file(study.root, cond["path"]).read_bytes()
                actual = select_json(src, cond["pointer"])
                item["condition_sha256"] = fingerprint(actual)
                item["active"] = encode(actual) == encode(cond["equals"])
            path = local_file(study.root, spec["path"])
            if path not in hashes or "pointer" in spec:
                raw = path.read_bytes()
                hashes[path] = digest(raw)
                if "pointer" in spec:
                    item["selected_sha256"] = fingerprint(select_json(raw, spec["pointer"]))
            item["file_sha256"] = hashes[path]
        except (OSError, ValueError):
            item["error"] = "无法读取文件或解析声明的配置字段"
        watches.append(item)
    return watches
