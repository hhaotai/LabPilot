"""Local, append-only evidence records. The original question remains the default."""

from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .analysis import analyze
from .changes import compare
from .evidence import collect
from .planning import plan
from .study import Study, fingerprint, label, local_file, parse_json, validate

SCHEMA = "labpilot.record/1"


def _git_head(root: Path) -> str | None:
    """A location hint at capture time, never a guarantee of execution provenance."""
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--verify", "HEAD"],
            capture_output=True,
            check=True,
            timeout=4,
        )
        oid = result.stdout.decode("ascii", "replace").strip()
        if re.fullmatch("[0-9a-f]{40,64}", oid):
            return oid
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def directory(study: Study) -> Path:
    base = local_file(study.root, ".labpilot")
    folder = local_file(study.root, ".labpilot/" + study.name)
    if base != study.root / ".labpilot" or folder != base / study.name:
        raise ValueError("研究记录目录不接受符号链接或重定向")
    return folder


def paths(study: Study) -> list[Path]:
    folder = directory(study)
    return sorted(
        p for p in folder.glob("*.json") if re.fullmatch(r"[0-9]{6}-[a-f0-9]{64}", p.stem)
    )


def load_record(study: Study, against: str = "first") -> dict:
    records = paths(study)
    if not records:
        raise ValueError("尚无记录。先运行 labpilot record 保存初始证据")
    if not records[0].name.startswith("000001-"):
        raise ValueError("最初的记录缺失，无法确定原始主张")
    if against in ("first", "latest"):
        path = records[0 if against == "first" else -1]
    else:
        matches = [p for p in records if p.stem.split("-")[1].startswith(against)]
        if len(matches) != 1 or len(against) < 8:
            raise ValueError("请提供唯一的记录指纹前缀，至少 8 位")
        path = matches[0]
    if path.resolve() != path:
        raise ValueError("记录文件不能是符号链接")
    record = parse_json(path.read_text(encoding="utf-8"))
    if fingerprint(record) != path.stem.split("-")[1]:
        raise ValueError(f"记录校验失败 {path.name}。请找回原文件")
    if record.get("schema") != SCHEMA:
        raise ValueError("不兼容的研究记录版本")
    validate(record["evidence"]["spec"])
    if record["evidence"]["spec"]["id"] != study.name:
        raise ValueError("记录不属于当前研究")
    return record


def details(record: dict) -> dict:
    return {
        "revision": fingerprint(record),
        "created": record["created"],
        "reason": record["reason"],
        "parent": record["parent"],
        "git_head": record["git_head"],
        "engine": record["engine"],
        "question": record["evidence"]["spec"]["question"],
        "rule": record["evidence"]["spec"]["rule"],
        "status": record["assessment"]["status"],
    }


def history(study: Study) -> list[dict]:
    result = []
    parent = None
    for index, path in enumerate(paths(study), 1):
        record = load_record(study, path.stem.split("-")[1])
        if record["parent"] != parent or int(path.stem.split("-")[0]) != index:
            raise ValueError("记录的修订关系不连续，请找回缺失版本")
        result.append(details(record))
        parent = result[-1]["revision"]
    return result


def save(study: Study, reason: str | None = None) -> dict:
    folder = directory(study)
    folder.mkdir(parents=True, mode=0o700, exist_ok=True)
    ignore = folder.parent / ".gitignore"
    if not ignore.exists():
        with ignore.open("x", encoding="utf-8") as stream:
            stream.write("*\n")
    lock = folder / ".writing"
    try:
        guard = lock.open("x", encoding="utf-8")
    except FileExistsError:
        raise ValueError("另一个进程正在保存。若曾异常退出，确认后清理 .writing 文件") from None
    try:
        guard.close()
        old = history(study)
        if old and not reason:
            raise ValueError("已有记录。先 review，若确需另存版本，用 --because 说明修订理由")
        if reason is not None:
            label(reason, "because", 1200)
        evidence = collect(study)
        if any(w.get("error") for w in evidence["watch"]):
            raise ValueError("有监测文件缺失或配置字段未找到，请先核对 watch")
        report = analyze(evidence)
        original = load_record(study) if old else None
        changes = compare(original, evidence, report) if original else None
        decision = plan(report, changes)
        record = {
            "schema": SCHEMA,
            "engine": __version__,
            "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "reason": reason or "首次记录",
            "git_head": _git_head(study.root),
            "parent": old[-1]["revision"] if old else None,
            "evidence": evidence,
            "assessment": report,
            "decision": decision,
            "against_first": changes["matrix"] if changes else None,
        }
        path = folder / f"{len(old) + 1:06d}-{fingerprint(record)}.json"
        pending = path.with_suffix(".pending")
        with pending.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(record, stream, ensure_ascii=False, sort_keys=True, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        pending.rename(path)
        return record
    finally:
        lock.unlink(missing_ok=True)
