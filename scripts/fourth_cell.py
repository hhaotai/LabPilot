"""Score only the missing SCIDOCS index, then join by query ID to three published arms."""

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

from labpilot.literature import Library, Paper, terms
from labpilot.study import digest
from scripts.scidocs import obtain
from scripts.title_controls import variants

PRIOR = ROOT / "examples" / "title-study" / "paired.csv"
PUBLISHED = ROOT / "examples" / "fourth-cell" / "study" / "cells.csv"


def missing(paper: Paper) -> Paper:
    index = variants(paper)
    return Paper(paper.id, index["boost"].title, index["short"].text)


def score(fetch: bool) -> bytes:
    import duckdb

    if (
        digest(PRIOR.read_bytes())
        != "9cb5e04e446cb6e45f8ed63867b781b9b352ea457589ddd69456ee305c661e18"
    ):
        raise ValueError("Expected the original title study, including LF line endings.")
    corpus = duckdb.read_parquet(str(obtain("corpus", fetch))).project("_id,title,text")
    queries = dict(
        duckdb.read_parquet(str(obtain("queries", fetch))).project("_id,text").fetchall()
    )
    ids = sorted(queries, key=lambda q: sha256(q.encode()).digest())
    index = Library((missing(Paper(*r)) for r in corpus.fetchall()), english=True)
    try:
        if len(ids) != 1000 or len(index.papers) != 25657:
            raise ValueError("Unexpected coverage")
        rankings = {
            k: index.rank(terms(queries[k], english=True), exclude=k, limit=10) for k in ids
        }
    finally:
        index.db.close()
    positives = {}
    with obtain("qrels", fetch).open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if int(row["score"]) > 0:
                positives.setdefault(row["query-id"], set()).add(row["corpus-id"])
    with PRIOR.open(encoding="utf-8", newline="") as f:
        prior = {row["id"]: row for row in csv.DictReader(f)}
    if rankings.keys() != positives.keys() or rankings.keys() != prior.keys():
        raise ValueError("Query IDs differ across arms, scores or labels")
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["id", "original", "boost", "short", "short_boost"])
    for key in ids:
        row = prior[key]
        hit = int(bool(positives[key].intersection(rankings[key])))
        writer.writerow([key, row["original"], row["boost"], row["short"], hit])
    return output.getvalue().encode("utf-8")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true", help="Download missing pinned inputs only")
    p.add_argument("--out", type=Path, help="Save a new four-column paired table")
    args = p.parse_args()
    if args.out and (args.out.exists() or args.out.is_symlink()):
        raise SystemExit("Choose a new output path")
    try:
        import duckdb
    except ImportError:
        raise SystemExit("For the original Parquet files install duckdb==1.4.4") from None
    print(f"SQLite {sqlite3.sqlite_version} / DuckDB {duckdb.__version__}")
    table = score(args.fetch)
    if PUBLISHED.exists() and table != PUBLISHED.read_bytes():
        raise ValueError("Reconstructed and published paired outcomes differ.")
    if args.out:
        with args.out.open("xb") as stream:
            stream.write(table)
    print("SHA-256", digest(table))


if __name__ == "__main__":
    main()
