"""Generate a new evidence-linked draft or recheck one against the current research state."""

from __future__ import annotations

import re
from pathlib import Path

from . import inquiry
from .sources import MAX_BYTES, Reader
from .study import digest, fingerprint, label, local_file

SCHEMA = "labpilot.manuscript/1"
HEADINGS = ("摘要", "动机", "方法", "结果", "讨论", "局限")
TOKEN = re.compile(r"\{\{([^{}\n]+)\}\}")
FILES = ("paper.md", "paper.tex", "references.bib")


def ready(view: dict) -> dict:
    """For both the CLI and a read-only bound MCP. No access to additional paths."""
    errors, warnings = [], []
    plan = view["plan"]
    if view["draft_changed"]:
        errors.append("方案草稿已改变，请先核对锁定版本。")
    if view["suspended"]:
        errors.append("以下证据暂停引用  " + ", ".join(view["suspended"]))
    required = [
        k
        for k, t in plan["experiments"].items()
        if t.get("required") and k not in view["facts"] and k not in view["skipped"]
    ]
    if required:
        errors.append("尚缺必做实验  " + ", ".join(required))
    if view.get("gate") and view["gate"]["state"] == "pending":
        errors.append("决策门槛尚未判定。")
    if not view["facts"] or not view["conclusion"]:
        errors.append("缺少有效的阶段判断，请复核观测并用 conclude 说明判断、局限和重开条件。")
    if view["next"]:
        warnings.append("仍有可区分解释的实验待做  " + view["next"])
    if not view["live"]:
        warnings.append("全部候选解释均遇反例，需要重建假设。")
    refs = plan.get("prior_work", [])
    if not refs:
        warnings.append("尚无已读材料，相关工作和引用需补充。")
    elif any("locator" not in r for r in refs):
        warnings.append("部分材料缺少原文位置，请人工复核。")
    if any(not is_reference(r) for r in refs):
        warnings.append("书目信息不全的材料只列为来源，不补造 BibTeX。")
    if any(f["method"] == "interpretation" for f in view["facts"].values()):
        warnings.append("定性判读来自研究者或宿主，需要复核原文语义。")
    return {
        "ready": not errors,
        "blockers": errors,
        "warnings": warnings,
        "verified_observations": [k for k in view["facts"] if k not in view["suspended"]],
        "references": sum(is_reference(r) for r in refs),
    }


def is_reference(item: dict) -> bool:
    return {"title", "authors", "year", "locator"} <= item.keys()


def _read(path: Path) -> bytes:
    if path.resolve() != path or not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise ValueError(f"无法读取稿件材料 {path.name}")
    return path.read_bytes()


def _resolve(expression: str, view: dict, reader: Reader) -> tuple[str, dict]:
    if expression.startswith("ref:"):
        index = int(expression[4:])
        if not 1 <= index <= len(view["plan"].get("prior_work", [])):
            raise ValueError("引用超出方案中的阅读笔记范围")
        return f"[{index}]", {"reference": index}
    key, sep, pointer = expression.partition(":")
    if not sep:
        key, _, field = expression.partition(".")
    fact = view["facts"].get(key)
    if not fact or key in view["suspended"]:
        raise ValueError(f"作者文字引用了不可用的实验 {key}")
    if sep:
        if not fact.get("run") or "pointer" not in fact["source"]:
            raise ValueError("补充字段只能从已核对运行的 JSON 输出读取")
        selected = reader.read({"label": key, "path": fact["source"]["path"], "pointer": pointer})
        if "error" in selected or selected["file_sha256"] != fact["file_sha256"]:
            raise ValueError(f"{key} 的补充字段无法定位或内容已变动")
        return str(selected["value"]), {
            "experiment": key,
            "pointer": pointer,
            "line": selected["line"],
            "signature": selected["signature"],
        }
    values = {"value": fact["value"], "outcome": fact["outcome"], **fact.get("paired", {})}
    if field not in values or not isinstance(values[field], (int, float, str)):
        raise ValueError(f"实验没有这个可引用的标量 {expression}")
    value = values[field]
    return (f"{value:.4g}" if type(value) is float else str(value)), {
        "experiment": key,
        "field": field,
    }


def paragraphs(text: str, folder: Path, view: dict) -> list[dict]:
    """Optional author paragraphs with explicit measured values, never executable templates."""
    reader = Reader({"project": folder})
    result = []
    section = None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("## "):
            section = line[3:].strip()
            if section not in HEADINGS:
                raise ValueError("支持的作者段落标题  " + "、".join(HEADINGS))
            continue
        if not section:
            raise ValueError("作者段落先写二级标题，如 ## 动机")
        line = label(line, "paragraph", 4000)
        uses = []

        def replace(m, uses=uses):
            value, source = _resolve(m[1], view, reader)
            uses.append({**source, "token": m[1], "rendered": value})
            return value

        body = TOKEN.sub(replace, line)
        if "{{" in body or "}}" in body:
            raise ValueError("未能完整解析作者文字中的证据字段")
        result.append({"section": section, "text": body, "source": line, "bindings": uses})
    return result


def _assemble(folder: Path, dest: Path, view: dict, title: str, author: dict):
    from .paper_render import render

    content = paragraphs(author["text"], folder, view)
    report = ready(view)
    if not report["ready"]:
        raise ValueError(" ".join(report["blockers"]))
    documents, blocks = render(folder, dest, view, title, content)
    files = {name: text.encode("utf-8") for name, text in documents.items()}
    manifest = {
        "schema": SCHEMA,
        "title": title,
        "protocol": view["protocol"],
        "revision": view["revision"],
        "author": author,
        "paragraphs": content,
        "sections": blocks,
        "facts": view["facts"],
        "conclusion": view["conclusion"],
        "prior_work": view["plan"].get("prior_work", []),
        "warnings": report["warnings"],
        "files": {name: digest(data) for name, data in files.items()},
    }
    return files, manifest


def generate(folder: Path, out: Path, *, title=None, prose: Path | None = None) -> dict:
    folder = folder.resolve(strict=True)
    dest = out.parent.resolve() / out.name
    if dest.exists() or dest.is_symlink() or dest.resolve() != dest:
        raise ValueError("初稿需要新的输出目录，以保留原稿和手工修改")
    view = inquiry.snapshot(folder)
    report = ready(view)
    if not report["ready"]:
        raise ValueError(" ".join(report["blockers"]))
    title = label(title if title is not None else view["plan"]["question"], "title", 2000)
    author = {"text": ""}
    if prose:
        src = prose.resolve(strict=True)
        raw = _read(src)
        if len(raw) > 128 * 1024:
            raise ValueError("作者补充文字请控制在 128 KiB 内")
        author = {"text": raw.decode("utf-8-sig"), "sha256": digest(raw)}
        if src.is_relative_to(folder):
            author["path"] = src.relative_to(folder).as_posix()
    files, manifest = _assemble(folder, dest, view, title, author)
    dest.mkdir(parents=True, exist_ok=False)
    for name, data in files.items():
        with (dest / name).open("xb") as f:
            f.write(data)
    inquiry.write_new(dest / "evidence.json", manifest)
    return {"directory": str(out), "files": list(files) + ["evidence.json"], **report}


def check(folder: Path, out: Path) -> dict:
    folder = folder.resolve(strict=True)
    dest = out.resolve(strict=True)
    manifest = inquiry._load(dest / "evidence.json")
    if (
        manifest.get("schema") != SCHEMA
        or not isinstance(manifest.get("files"), dict)
        or set(manifest["files"]) != set(FILES)
        or not isinstance(manifest.get("facts"), dict)
        or not isinstance(manifest.get("author"), dict)
        or not isinstance(manifest["author"].get("text"), str)
        or not isinstance(manifest.get("sections"), list)
    ):
        raise ValueError("初稿证据索引缺失或版本不支持")
    view = inquiry.snapshot(folder)
    issues = ready(view)["blockers"]
    if manifest.get("protocol") != view["protocol"]:
        issues.append("锁定方案已换版，重新审核研究问题、方法和相关工作。")
    if manifest.get("revision") != view["revision"]:
        issues.append("研究历史已有更新，重新审核摘要、讨论和结论。")
    affected = []
    for key, old in manifest["facts"].items():
        if key in view["suspended"] or old != view["facts"].get(key):
            affected.append(key)
            issues.append(f"{key} 的来源、读数或修订已变化。")
    sections = [
        s["heading"]
        for s in manifest["sections"]
        if isinstance(s, dict)
        and "heading" in s
        and isinstance(s.get("depends_on"), list)
        and any(k in affected for k in s["depends_on"])
    ]
    if sections:
        issues.append("优先核对  " + "、".join(sections))
    author = manifest["author"]
    if "path" in author:
        try:
            path = local_file(folder, author["path"])
            if path != folder / author["path"] or digest(_read(path)) != author.get("sha256"):
                issues.append("作者补充文字已改变。")
        except (OSError, ValueError):
            issues.append("作者补充文字已不可用。")
    for name in FILES:
        try:
            if digest(_read(dest / name)) != manifest["files"][name]:
                issues.append(name + " 已编辑，请人工核对或另存新稿。")
        except (OSError, ValueError):
            issues.append(name + " 缺失或被重定向。")
    if not issues:
        _, expected = _assemble(
            folder, dest, view, label(manifest.get("title"), "title", 2000), author
        )
        if fingerprint(expected) != fingerprint(manifest):
            issues.append("当前证据无法重建原稿或索引，需核对位置、生成版本及作者文字。")
    return {
        "ok": not issues,
        "issues": issues,
        "affected_experiments": affected,
        "affected_sections": sections,
        "revision": view["revision"],
        "scope": "核对原始文件、已绑定数值和生成内容的一致性。作者的语义、因果和引用解读仍需人工复核。",
    }
