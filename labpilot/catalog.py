"""Opt-in public metadata searches. A search hit never becomes a cited finding by itself."""

from __future__ import annotations

import html
import json
import re
import xml.etree.ElementTree as ET
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from . import __version__
from .study import fields, label

MAX_RESPONSE = 4 * 1024 * 1024
CROSSREF = "https://api.crossref.org/works"
ARXIV = "https://export.arxiv.org/api/query"
META = {"title", "year", "authors", "doi", "locator", "factors", "stratum"}


def _clean(value) -> str:
    value = html.unescape(re.sub(r"<[^>]*>", " ", str(value or "")))
    return " ".join("".join(c if c.isprintable() else " " for c in value).split())


def _doi(value: str) -> str:
    value = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", label(value, "doi"), flags=re.IGNORECASE)
    if not re.fullmatch(r"10\.\d{4,9}/[^\s?#]+", value) or ".." in value.split("/"):
        raise ValueError("需要 DOI，例如 10.18653/v1/2020.acl-main.207")
    return value.lower()


def check_reference(item: dict) -> None:
    fields(item, {"source", "finding", "gap"} | META, "prior_work")
    for key in ("source", "finding", "gap"):
        label(item.get(key), key, 1600)
    for key in ("title", "locator", "stratum"):
        if key in item:
            label(item[key], key, 2000)
    if "year" in item and (type(item["year"]) is not int or not 1000 <= item["year"] <= 9999):
        raise ValueError("year 需要四位年份")
    if "authors" in item:
        if not isinstance(item["authors"], list) or not 1 <= len(item["authors"]) <= 500:
            raise ValueError("authors 需要作者姓名数组")
        for author in item["authors"]:
            label(author, "author")
    if "doi" in item:
        _doi(item["doi"])
    if "factors" in item or "stratum" in item:
        label(item.get("stratum"), "stratum")
        factors = item.get("factors")
        if not isinstance(factors, dict) or not 2 <= len(factors) <= 12:
            raise ValueError("对照标注需要同一组可比条件 stratum 和 2 至 12 个因素")
        for name, value in factors.items():
            label(name, "factor", 80)
            label(value, "value", 100)


def _get(url: str) -> bytes:
    request = Request(
        url,
        headers={
            "User-Agent": f"LabPilot/{__version__} (+https://github.com/hhaotai/LabPilot)",
            "Accept": "application/json, application/atom+xml, application/xml",
        },
    )
    try:
        with urlopen(request, timeout=20) as response:
            raw = response.read(MAX_RESPONSE + 1)
    except HTTPError as e:
        raise ValueError(f"文献服务返回 HTTP {e.code}，可稍后再查或直接使用本地阅读材料") from None
    except (OSError, HTTPException) as e:
        raise ValueError(f"文献服务暂不可用（{type(e).__name__}），仍可使用本地阅读材料") from None
    if len(raw) > MAX_RESPONSE:
        raise ValueError("文献响应超过 4 MiB，请缩小检索范围")
    return raw


def _crossref(item: dict) -> dict:
    doi = _doi(item["DOI"])
    title = _clean((item.get("title") or [""])[0])
    row = {
        "id": doi,
        "title": title[:2000],
        "text": _clean(item.get("abstract")),
        "provider": "crossref",
        "doi": doi,
        "url": "https://doi.org/" + quote(doi, safe="/"),
    }
    authors = [
        _clean(a.get("name") or f"{a.get('given', '')} {a.get('family', '')}")
        for a in item.get("author", [])
    ]
    if authors and all(authors) and len(authors) <= 500:
        row["authors"] = authors
    for field in ("published", "issued", "published-print", "published-online"):
        parts = item.get(field, {}).get("date-parts")
        if parts and parts[0] and type(parts[0][0]) is int:
            row["year"] = parts[0][0]
            break
    return row


def _arxiv(raw: bytes) -> list[dict]:
    if re.search(rb"<!DOCTYPE|<!ENTITY", raw, re.IGNORECASE):
        raise ValueError("文献响应包含不支持的 XML 声明")
    ns = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
    feed = ET.fromstring(raw)
    if feed.tag != "{http://www.w3.org/2005/Atom}feed":
        raise ValueError("没有收到有效的 arXiv Atom 文献列表")
    rows = []
    for entry in feed.findall("a:entry", ns):
        ident = entry.findtext("a:id", "", ns).split("/abs/")[-1].strip()
        if not re.fullmatch(r"(?:[a-zA-Z.-]+/\d{7}|\d{4}\.\d{4,5})(?:v\d+)?", ident):
            raise ValueError("arXiv 没有返回有效的论文编号，请调整检索词")
        row = {
            "id": "arXiv:" + ident,
            "title": _clean(entry.findtext("a:title", "", ns))[:2000],
            "text": _clean(entry.findtext("a:summary", "", ns)),
            "provider": "arxiv",
            "url": "https://arxiv.org/abs/" + ident,
            "year": int(entry.findtext("a:published", "", ns)[:4]),
        }
        names = [_clean(a.text) for a in entry.findall("a:author/a:name", ns)]
        if names and all(names) and len(names) <= 500:
            row["authors"] = names
        if doi := entry.findtext("x:doi", "", ns):
            row["doi"] = _doi(doi)
        rows.append(row)
    return rows


def search(query=None, *, source="crossref", doi=None, limit=5) -> list[dict]:
    """Send only the provided keywords or DOI to one fixed public endpoint."""
    if (query is None) == (doi is None) or source not in ("crossref", "arxiv"):
        raise ValueError("给出检索词或 --doi，二选一")
    if not 1 <= limit <= 20:
        raise ValueError("limit 需要在 1 到 20 之间")
    if doi:
        if source != "crossref":
            raise ValueError("DOI 解析由 Crossref 提供")
        doi = _doi(doi)
        url = CROSSREF + "/" + quote(doi, safe="/")
    elif source == "crossref":
        url = (
            CROSSREF
            + "?"
            + urlencode({"query.bibliographic": label(query, "query"), "rows": limit})
        )
    else:
        words = re.findall(r"[\w.-]+", label(query, "query"))[:24]
        if not words:
            raise ValueError("需要 arXiv 检索词")
        url = (
            ARXIV
            + "?"
            + urlencode(
                {
                    "search_query": " AND ".join("all:" + word for word in words),
                    "max_results": limit,
                }
            )
        )
    raw = _get(url)
    try:
        if source == "arxiv":
            rows = _arxiv(raw)
        else:
            data = json.loads(raw)["message"]
            rows = [_crossref(d) for d in ([data] if doi else data["items"]) if d.get("title")]
            if doi and (not rows or rows[0]["doi"] != doi):
                raise ValueError("返回的 DOI 与请求不符或缺少标题")
    except (
        ET.ParseError,
        json.JSONDecodeError,
        KeyError,
        IndexError,
        AttributeError,
        TypeError,
    ) as e:
        raise ValueError("无法解析文献服务响应，请稍后重试") from e
    unique = {r["id"]: r for r in rows if r["title"]}
    return list(unique.values())[:limit]


def save_rows(path: Path, rows: list[dict]) -> None:
    if path.suffix.lower() != ".jsonl":
        raise ValueError("请指定新的 .jsonl 文件")
    if not rows:
        raise ValueError("未找到文献，没有写入文件")
    with path.open("x", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")


def read_note(
    library: Path,
    paper_id: str,
    locator: str,
    finding: str,
    gap: str,
    *,
    factors=None,
    stratum=None,
) -> dict:
    """Join a reader's explicit notes to a single search record. No inferred attribution."""
    from .literature import papers_from

    choices = [p for p in papers_from(library) if p.id == paper_id]
    if len(choices) != 1:
        raise ValueError("请选择阅读材料中唯一的文献 ID")
    paper = choices[0]
    info = paper.metadata or {}
    note = {
        "source": info.get("url") or info.get("source") or paper.location,
        "title": paper.title,
        "locator": locator,
        "finding": finding,
        "gap": gap,
        **{k: info[k] for k in ("authors", "year", "doi") if k in info},
    }
    if factors or stratum:
        note.update(factors=factors, stratum=stratum)
    check_reference(note)
    return note
