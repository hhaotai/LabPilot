"""Recompute the paired public title-index study. No training or remote model calls."""

from __future__ import annotations

import argparse
import csv
import io
import sqlite3
import sys
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from labpilot.literature import Library, Paper, terms, tokenize
from labpilot.study import digest
from scripts.scidocs import obtain
from scripts.title_controls import variants

STUDY = ROOT / "examples" / "title-study"
ARMS = ("original", "short", "title", "boost", "matched_title", "matched_tail", "sample")


def sample(paper: Paper) -> Paper:
    words = tokenize(paper.text, english=True)
    if len(words) <= 36:
        return paper

    def rank(i: int) -> bytes:
        return sha256(f"labpilot-v1:{paper.id}:{i}".encode()).digest()

    positions = sorted(range(len(words)), key=rank)[:36]
    text = " ".join(words[i] for i in sorted(positions))
    return Paper(paper.id, paper.title, text, paper.location)


def index_inputs(papers: list[Paper]) -> dict[str, list[Paper]]:
    arms = {key: [] for key in ARMS}
    for paper in papers:
        options = {**variants(paper), "sample": sample(paper)}
        for a, b in (("matched_title", "matched_tail"), ("short", "sample")):
            left, right = options[a], options[b]
            if left.title != right.title or len(tokenize(left.text, english=True)) != len(
                tokenize(right.text, english=True)
            ):
                raise ValueError("Control has different length: " + paper.id)
        for name in ARMS:
            if options[name].id != paper.id:
                raise ValueError("Control changed a document ID")
            arms[name].append(options[name])
    return arms


def retrieve(papers: list[Paper], queries: dict[str, str]) -> dict[str, dict]:
    ids = sorted(queries, key=lambda q: sha256(q.encode()).digest())
    words = {qid: terms(queries[qid], english=True) for qid in ids}
    rankings = {qid: {} for qid in ids}
    for name, items in index_inputs(papers).items():
        print(f"Index and retrieve {name}", flush=True)
        library = Library(items, english=True)
        try:
            for key, query in words.items():
                rankings[key][name] = library.rank(query, exclude=key, limit=10)
        finally:
            library.db.close()
    return rankings


def paired_table(rankings: dict[str, dict], qrels: Path) -> str:
    positives = {}
    with qrels.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if int(row["score"]) > 0:
                positives.setdefault(row["query-id"], set()).add(row["corpus-id"])
    if positives.keys() != rankings.keys():
        raise ValueError("Inconsistent query IDs")
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["id", *ARMS])
    for key, ranks in rankings.items():
        hits = [int(bool(positives[key].intersection(ranks[name]))) for name in ARMS]
        writer.writerow([key, *hits])
    return output.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Get missing pinned public inputs")
    parser.add_argument("--out", type=Path, help="Optional new CSV file, never overwritten")
    args = parser.parse_args()
    try:
        import duckdb
    except ImportError:
        raise SystemExit("Use duckdb==1.4.4 to read the original Parquet files.") from None
    if args.out and (args.out.exists() or args.out.is_symlink()):
        raise SystemExit("Choose a new output file.")
    for name, checksum in {
        "PROTOCOL.md": "eec56e26b50866e52cf59601a6441f383de97b1ef9237517bbe8421be1af986a",
        "plan.json": "d7ac67b07b0cc1ea3f3dcfc25c7d22f9425c6dcf7666f8e2929270ed21cfd282",
    }.items():
        if digest((STUDY / name).read_bytes()) != checksum:
            raise ValueError("Use original protocol and LF line endings")
    corpus = duckdb.read_parquet(str(obtain("corpus", args.fetch))).project("_id,title,text")
    papers = [Paper(*row) for row in corpus.fetchall()]
    source = duckdb.read_parquet(str(obtain("queries", args.fetch))).project("_id,text")
    queries = dict(source.fetchall())
    if len(papers) != 25657 or len(queries) != 1000:
        raise ValueError("Unexpected corpus or query coverage")
    print(f"SQLite {sqlite3.sqlite_version} / DuckDB {duckdb.__version__}", flush=True)
    rankings = retrieve(papers, queries)
    table = paired_table(rankings, obtain("qrels", args.fetch))
    data = table.encode("utf-8")
    print("Paired CSV SHA-256", digest(data))
    published = STUDY / "paired.csv"
    if published.exists() and data != published.read_bytes():
        raise ValueError("Paired results differ from the published table.")
    if args.out:
        with args.out.open("xb") as f:
            f.write(data)
    if published.exists():
        print("Matched all per-query scores.")
    rows = list(csv.DictReader(io.StringIO(table)))
    for name in ARMS:
        print(name, sum(int(row[name]) for row in rows))


if __name__ == "__main__":
    main()
