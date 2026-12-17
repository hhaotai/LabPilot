"""Small in-memory BM25 index for explicit reading lists. No remote search or plugins."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from .sources import MAX_BYTES
from .study import label, parse_json

STOP = frozenset(
    [
        "a",
        "an",
        "the",
        "and",
        "or",
        "of",
        "to",
        "in",
        "on",
        "for",
        "by",
        "with",
        "at",
        "as",
        "is",
        "are",
        "was",
        "were",
        "be",
        "from",
        "that",
        "this",
        "these",
        "those",
        "we",
        "our",
        "using",
        "use",
        "used",
        "via",
        "based",
        "into",
        "its",
        "it",
        "their",
        "than",
        "which",
        "can",
        "through",
        "has",
        "have",
        "had",
        "been",
        "such",
        "not",
        "more",
        "most",
        "also",
        "between",
        "about",
        "how",
        "what",
        "when",
        "where",
        "why",
    ]
)


STOP_ZH = frozenset(
    [
        "如何",
        "是否",
        "可以",
        "能否",
        "什么",
        "这个",
        "这些",
        "那些",
        "一个",
        "一种",
        "我们",
        "自己",
        "但是",
        "如果",
        "因为",
        "所以",
        "以及",
        "或者",
        "进行",
        "通过",
        "使用",
        "采用",
        "关于",
        "其中",
        "目前",
        "已经",
        "没有",
        "不是",
        "应该",
        "需要",
        "可能",
        "就是",
        "还是",
        "用于",
        "之后",
        "之前",
        "对于",
        "由于",
        "因此",
        "这样",
        "那样",
        "怎么",
        "怎样",
        "哪些",
        "哪一",
    ]
)


def tokenize(text: str, *, english=False) -> list[str]:
    words = re.findall(r"[a-z0-9]+" if english else r"[a-z0-9]+|[\u3400-\u9fff]+", text.lower())
    if english:
        return words
    result = []
    for word in words:
        if word.isascii() or len(word) == 1:
            result.append(word)
        else:
            result.extend(word[i : i + 2] for i in range(len(word) - 1))
    return result


def terms(query: str, *, english=False) -> list[str]:
    stopped = STOP if english else STOP | STOP_ZH
    return list(dict.fromkeys(w for w in tokenize(query, english=english) if w not in stopped))


@dataclass(frozen=True)
class Paper:
    id: str
    title: str
    text: str
    location: str = ""
    metadata: dict | None = field(default=None, compare=False, repr=False)

    def additions(self, original: list[str]) -> list[str]:
        """A deliberately simple feedback rule, evaluated separately in the case study."""
        candidates = terms(self.title + " " + self.text, english=True)
        return [w for w in candidates if w not in original and w.isalpha() and len(w) >= 4][:3]


class Library:
    def __init__(self, papers: Iterable[Paper], *, english=False):
        import sqlite3

        self.db = sqlite3.connect(":memory:")
        self.papers = {}
        try:
            self.db.execute("CREATE VIRTUAL TABLE papers USING fts5(words, id UNINDEXED)")
        except sqlite3.OperationalError as exc:
            self.db.close()
            raise ValueError("本地检索需要带 SQLite FTS5 的 Python，仍可由宿主直接阅读") from exc
        with self.db:
            self.db.executemany(
                "INSERT INTO papers(words,id) VALUES (?,?)", self._documents(papers, english)
            )

    def _documents(self, papers, english):
        for paper in papers:
            if paper.id in self.papers:
                raise ValueError("文献 ID 重复，无法确定引用")
            self.papers[paper.id] = paper
            yield " ".join(tokenize(paper.title + " " + paper.text, english=english)), paper.id

    def rank(self, words: list[str], *, exclude="", limit=10) -> list[str]:
        if not words:
            return []
        expr = " OR ".join('"' + w.replace('"', '""') + '"' for w in words)
        return [
            row[0]
            for row in self.db.execute(
                "SELECT id FROM papers WHERE papers MATCH ? AND id <> ? ORDER BY bm25(papers),id LIMIT ?",
                (expr, exclude, limit),
            )
        ]


def papers_from(path: Path) -> Iterable[Paper]:
    """JSONL (BEIR or title/abstract) or top-level text notes. No link traversal."""
    if path.is_dir():
        sources = sorted(
            p
            for p in path.iterdir()
            if not p.name.startswith(".") and p.suffix.lower() in (".md", ".txt")
        )
    else:
        sources = [path]
    size = 0
    if not sources or len(sources) > 5000:
        raise ValueError("请选择一份 JSONL，或在目录顶层放置 1 至 5000 篇 Markdown 或 TXT")
    for p in sources:
        if p.is_symlink() or not p.is_file() or p.resolve().parent != p.parent.resolve():
            raise ValueError("请使用普通的文献文件")
        size += p.stat().st_size
        if size > 4 * MAX_BYTES:
            raise ValueError("本地阅读材料合计上限为 128 MiB")
        name = label(p.name, "file")
        if p.suffix.lower() in (".md", ".txt"):
            body = p.read_text(encoding="utf-8-sig")
            title = next((s.strip("# ") for s in body.splitlines() if s.strip()), p.stem)
            yield Paper(name, title[:300], body, name)
        elif p.suffix.lower() == ".jsonl":
            with p.open(encoding="utf-8-sig") as f:
                for i, line in enumerate(f, 1):
                    if not line.strip():
                        continue
                    try:
                        row = parse_json(line)
                    except ValueError as exc:
                        raise ValueError(f"{name}:{i} · JSON 无效") from exc
                    if not isinstance(row, dict):
                        raise TypeError(f"第 {i} 行需要文献对象")
                    key = label(row.get("_id", row.get("id", str(i))), "paper.id")
                    title = label(row.get("title"), "title", 2000)
                    abstract = row.get("text", row.get("abstract", ""))
                    if not isinstance(abstract, str):
                        raise TypeError("text 或 abstract 需为文本")
                    yield Paper(key, title, abstract, f"{name}#L{i}", row)
        else:
            raise ValueError("文献文件支持 .jsonl、.md 或 .txt")


def reading_list(path: Path, query: str, limit: int) -> dict:
    if not 1 <= limit <= 20:
        raise ValueError("limit 应在 1 到 20 之间")
    keys = terms(query)[:64]
    library = Library(papers_from(path))
    try:
        matches = []
        for key in library.rank(keys, limit=limit):
            paper = library.papers[key]
            matches.append({"id": key, "title": paper.title, "location": paper.location})
        return {"papers": len(library.papers), "query_terms": keys, "matches": matches}
    finally:
        library.db.close()
