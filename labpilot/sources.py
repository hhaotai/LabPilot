"""Locate declared evidence in existing files without importing project code."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

from .study import digest, fields, fingerprint, label, local_file, parse_json

MAX_BYTES = 32 * 1024 * 1024
DECODER = json.JSONDecoder()
WS = re.compile(r"[ \r\n\t]*")
NUMBER = (
    r"(?<![0-9.,+−-])(?P<value>[+−-]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)"
    r"(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)(?![0-9]|[.,][0-9])"
)


def _start(text: str, offset: int) -> int:
    return WS.match(text, offset).end()


def _member(text: str, offset: int, key: str) -> int:
    """Find the value token in a validated container, not a same-named sibling."""
    is_map = text[offset] == "{"
    if not is_map and text[offset] != "[":
        raise ValueError("JSON Pointer 穿过了标量")
    index = 0
    pos = _start(text, offset + 1)
    while text[pos] not in "]}":
        if is_map:
            name, end = DECODER.raw_decode(text, pos)
            pos = _start(text, _start(text, end) + 1)
        else:
            name = str(index)
        if name == key:
            return pos
        _, end = DECODER.raw_decode(text, pos)
        pos = _start(text, end)
        if text[pos] == ",":
            pos = _start(text, pos + 1)
        index += 1
    raise ValueError("找不到指定的 JSON 字段")


@dataclass
class Document:
    sha256: str
    raw: bytes
    _text: str | None = None
    _valid: bool = False

    @property
    def text(self) -> str:
        if self._text is None:
            self._text = self.raw.decode("utf-8-sig")
        return self._text

    def scalar(self, pointer: str) -> tuple[object, int]:
        text = self.text
        if not pointer.startswith("/") or re.search(r"~(?![01])", pointer):
            raise ValueError("无效的 JSON Pointer")
        if not self._valid:
            # Duplicate keys would make a line citation ambiguous.
            parse_json(text)
            self._valid = True
        pos = _start(text, 0)
        for part in pointer[1:].split("/"):
            pos = _member(text, pos, part.replace("~1", "/").replace("~0", "~"))
        value, _ = DECODER.raw_decode(text, pos)
        if value is None or isinstance(value, (list, dict)):
            raise TypeError("请定位到有值的单个字段，不能使用 null、数组或对象")
        if isinstance(value, str):
            label(value, "value", 400)
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("非有限数值不能用作证据")
        return value, text.count("\n", 0, pos) + 1

    def quote(self, phrase: str) -> tuple[str, int]:
        """Use the whole line for revision checks but only expose the named fragment."""
        pos = self.text.find(phrase)
        if pos < 0 or self.text.find(phrase, pos + 1) != -1:
            raise ValueError("原文定位需唯一，请核对引用并增加必要的前后文")
        start = self.text.rfind("\n", 0, pos) + 1
        end = self.text.find("\n", pos)
        full = self.text[start : None if end == -1 else end]
        return digest(full.rstrip("\r").encode()), self.text.count("\n", 0, pos) + 1

    def number(self, pattern: str) -> tuple[int | float, str, int]:
        """Select a number in literal context, retaining the full line as a drift signal."""
        left, right = pattern.split("{number}")
        regex = re.compile(re.escape(left) + NUMBER + re.escape(right))
        hit = None
        for n, line in enumerate(self.text.split("\n"), 1):
            for match in regex.finditer(line):
                if hit is not None:
                    raise ValueError("数字定位不唯一，请增加前后文")
                raw = match["value"].replace(",", "").replace("−", "-")
                value = float(raw) if re.search(r"[.Ee]", raw) else int(raw)
                if isinstance(value, float) and not math.isfinite(value):
                    raise ValueError("不能引用非有限数字")
                hit = (value, digest(line.rstrip("\r").encode()), n)
        if hit is None:
            raise ValueError("找不到指定上下文的数字")
        return hit


def read_roots(manifest: Path, roots: Path | None) -> dict[str, Path]:
    """Only the operator can grant a second project root, outside the desk file."""
    if roots is None:
        return {"project": manifest.resolve().parent}
    path = roots.resolve(strict=True)
    raw = parse_json(path.read_text(encoding="utf-8-sig"))
    if not isinstance(raw, dict) or not raw:
        raise ValueError("--roots 需要非空的项目别名与目录映射")
    result = {}
    for alias, value in raw.items():
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,62}", alias):
            raise ValueError("目录别名需要小写字母、数字、下划线或连字符")
        # A disconnected drive must not hide questions about another project.
        folder = (path.parent / label(value, alias, 2048)).resolve()
        if folder.exists() and not folder.is_dir():
            raise ValueError(f"{alias} 未指向目录")
        result[alias] = folder
    return result


def source_path(roots: dict[str, Path], selector: dict) -> Path:
    alias = label(selector.get("root", "project"), "root")
    if alias not in roots:
        raise ValueError(f"尚未绑定目录 {alias}")
    root = roots[alias]
    if root.resolve() != root or not root.is_dir():
        raise ValueError("绑定目录已变化，请重新连接")
    return local_file(root, selector["path"])


def validate_source(selector: dict) -> None:
    fields(
        selector,
        {"label", "root", "path", "pointer", "quote", "number", "sha256", "exists"},
        "source",
    )
    label(selector.get("label"), "label")
    if "root" in selector and not re.fullmatch(
        r"[a-z][a-z0-9_-]{0,62}", label(selector["root"], "root")
    ):
        raise ValueError("root 应为已绑定的目录别名")
    label(selector.get("path"), "path", 1024)
    choices = [key for key in ("pointer", "quote", "number", "sha256", "exists") if key in selector]
    if len(choices) != 1:
        raise ValueError("每条引用只选择 pointer、quote、number、sha256、exists 中的一种")
    key = choices[0]
    if key in ("sha256", "exists"):
        if selector[key] is not True:
            raise ValueError(f"{key} 应为 true")
    else:
        label(selector[key], key, 600, allow_tab=key in ("quote", "number"))
        if key == "number" and (
            selector[key].count("{number}") != 1
            or not selector[key].replace("{number}", "").strip()
        ):
            raise ValueError("number 应包含一次 {number} 和能唯一定位的原文")


class Reader:
    """A per-review cache. Never hold on to old bytes across MCP calls."""

    def __init__(self, roots: dict[str, Path]):
        self.roots = roots
        self.documents: dict[Path, Document] = {}

    def read(self, selector: dict) -> dict:
        validate_source(selector)
        path = source_path(self.roots, selector)
        output = {"source": selector, "line": None, "file_sha256": None}
        try:
            if selector.get("exists"):
                try:
                    path.stat()
                except FileNotFoundError:
                    value = False
                else:
                    if not path.is_file():
                        raise ValueError("等待的制品路径不是普通文件")
                    value = True
                selected = value
            else:
                if path not in self.documents:
                    if not path.is_file() or path.stat().st_size > MAX_BYTES:
                        raise ValueError("文件缺失、不是普通文件或超出单文件 32 MiB 的限制")
                    with path.open("rb") as stream:
                        raw = stream.read(MAX_BYTES + 1)
                    if len(raw) > MAX_BYTES:
                        raise ValueError("超出单文件 32 MiB 的限制")
                    self.documents[path] = Document(digest(raw), raw)
                doc = self.documents[path]
                output["file_sha256"] = doc.sha256
                if "pointer" in selector:
                    value, output["line"] = doc.scalar(selector["pointer"])
                    selected = value
                elif "quote" in selector:
                    selected, output["line"] = doc.quote(selector["quote"])
                    value = selector["quote"]
                elif "number" in selector:
                    value, selected, output["line"] = doc.number(selector["number"])
                else:
                    value = selected = doc.sha256
            output.update(value=value, signature=fingerprint([selector, selected]))
        except (OSError, UnicodeError, RecursionError, json.JSONDecodeError):
            output["error"] = "无法读取来源或解析内容"
        except (TypeError, ValueError) as exc:
            output["error"] = str(exc)
        return output
