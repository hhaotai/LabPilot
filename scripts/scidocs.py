"""Reproduce the frozen SCIDOCS paper-search experiment. No generation or model training."""

from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import sys
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from labpilot.literature import Library, Paper, terms
from labpilot.study import digest, fingerprint

EXAMPLE = ROOT / "examples" / "scidocs"
CACHE = ROOT / "artifacts" / "public" / "scidocs-hf"
DATA = "scidocs/resolve/acebceec772628c6679d76d6cff30ad517d17f4e/"
LABELS = "scidocs-qrels/resolve/735ea1048e37b1ebce14c6dc3d33a5edaf66d3dc/"
FILES = {
    "corpus": (
        DATA + "corpus/corpus-00000-of-00001.parquet",
        18673258,
        "e1855cbf47a19e4ff1fc870674c3c441bc5a32a76ecc151851d4452a9aa43a28",
    ),
    "queries": (
        DATA + "queries/queries-00000-of-00001.parquet",
        92568,
        "f9ad7adff7d396e652789de371f69b5a3adfa8f39e1f37fff728c231e7db3202",
    ),
    "qrels": (
        LABELS + "test.tsv",
        2543906,
        "dcd3d7f77417294bb6f338537f3c28d8a5ea72b30fe6633f407fa85528767e35",
    ),
}


def obtain(key: str, fetch: bool) -> Path:
    uri, size, expected = FILES[key]
    dest = CACHE / (uri.split("/")[0] + "-" + uri.rsplit("/", 1)[1])
    if not dest.is_file():
        if not fetch:
            raise SystemExit(
                "Missing " + dest.name + ". Supply --fetch for the fixed public files."
            )
        with urlopen("https://huggingface.co/datasets/BeIR/" + uri, timeout=180) as response:
            raw = response.read(size + 1)
        if digest(raw) != expected:
            raise ValueError("Unexpected response for " + key)
        dest.parent.mkdir(exist_ok=True, parents=True)
        with dest.open("xb") as f:
            f.write(raw)
    if dest.is_symlink() or dest.stat().st_size != size or digest(dest.read_bytes()) != expected:
        raise ValueError("Public source checksum mismatch for " + key)
    return dest


def retrieve(library: Library, queries: dict[str, str], ids: list[str]) -> list[dict]:
    """Neither relevance labels nor aggregate scores are inputs to any retrieval arm."""
    words = {qid: terms(queries[qid], english=True) for qid in ids}
    originals = {qid: library.rank(words[qid], exclude=qid) for qid in ids}

    def feedback(donor, query):
        result = originals[donor]
        return library.papers[result[0]].additions(words[query]) if result else []

    results = []
    for i, qid in enumerate(ids):
        donor = ids[(i + 1) % len(ids)]
        own = feedback(qid, qid)
        other = feedback(donor, qid)
        k = min(len(own), len(other))
        results.append(
            {
                "id": qid,
                "donor": donor,
                "added": k,
                "original": originals[qid],
                "feedback": library.rank(words[qid] + own[:k], exclude=qid),
                "placebo": library.rank(words[qid] + other[:k], exclude=qid),
            }
        )
    return results


def score(retrieved: list[dict], qrels: Path) -> list[dict]:
    positives = {}
    with qrels.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if int(row["score"]) > 0:
                positives.setdefault(row["query-id"], set()).add(row["corpus-id"])
    if len(positives) != 1000:
        raise ValueError("Unexpected label coverage")
    output = []
    for row in retrieved:
        gold = positives[row["id"]]
        outcome = {
            k: int(bool(gold.intersection(row[k]))) for k in ("original", "feedback", "placebo")
        }
        output.append({**{k: row[k] for k in ("id", "donor", "added")}, **outcome})
    return output


def summary(rows: list[dict]) -> dict:
    def compare(reference):
        gains = [r["id"] for r in rows if r["feedback"] and not r[reference]]
        losses = [r["id"] for r in rows if r[reference] and not r["feedback"]]
        return {
            "gains": len(gains),
            "losses": len(losses),
            "net": len(gains) - len(losses),
            "first_gain": next(iter(gains), None),
            "first_loss": next(iter(losses), None),
        }

    a, b = compare("original"), compare("placebo")
    return {
        "n": len(rows),
        "added_three": sum(r["added"] == 3 for r in rows),
        "hits": {k: sum(r[k] for r in rows) for k in ("original", "feedback", "placebo")},
        "vs_original": a,
        "vs_placebo": b,
        "smaller_net": min(a["net"], b["net"]),
        "paired_sha256": fingerprint(rows),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true", help="Get only missing pinned BEIR files")
    p.add_argument("--first-only", action="store_true", help="Do not score the second half")
    p.add_argument("--out", type=Path, help="Write fresh paired tables and result.json locally")
    args = p.parse_args()
    try:
        import duckdb
    except ImportError:
        raise SystemExit("Install duckdb==1.4.4 for this optional Parquet reconstruction.")
    if args.out and args.out.exists():
        raise SystemExit("Use a new --out folder.")
    for file, expected in (
        ("plan.json", "1e39c0d8ac1e611d1a5615af36a5b47df95c9ec61e285656b307c39ffe0ab8b7"),
        ("PROTOCOL.md", "1c355d87d54baee29caff8f1925f2e3fb90509d72d5ca0aaa65b4fb2f8a6d044"),
    ):
        if digest((EXAMPLE / file).read_bytes()) != expected:
            raise ValueError("Use the original research protocol, including LF line endings.")
    files = {k: obtain(k, args.fetch) for k in FILES}
    corpus = duckdb.read_parquet(str(files["corpus"])).project("_id,title,text")
    queries = dict(duckdb.read_parquet(str(files["queries"])).project("_id,text").fetchall())
    ids = sorted(queries, key=lambda q: sha256(q.encode()).digest())
    print(f"SQLite {sqlite3.sqlite_version} / BM25  ·  {len(ids)} queries", flush=True)
    library = Library((Paper(*row) for row in corpus.fetchall()), english=True)
    if len(library.papers) != 25657 or len(queries) != 1000:
        raise ValueError("Unexpected corpus or query coverage")
    report = {}
    all_rows = []
    for name, batch in [("first", ids[:500]), ("second", ids[500:])]:
        if name == "second" and args.first_only:
            break
        print("Retrieving", name, flush=True)
        retrieved = retrieve(library, queries, batch)
        rows = score(retrieved, files["qrels"])
        report[name] = summary(rows)
        all_rows.extend(rows)
        print(name, report[name]["hits"], flush=True)
    library.db.close()
    if not args.first_only:
        report["all"] = summary(all_rows)
    rendered = json.dumps(report, indent=2) + "\n"
    if args.out:
        args.out.mkdir(exist_ok=False, parents=True)
        with (args.out / "paired.csv").open("x", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(all_rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(all_rows)
        (args.out / "result.json").write_text(rendered, encoding="utf-8", newline="\n")
    if (EXAMPLE / "result.json").is_file():
        published = json.loads((EXAMPLE / "result.json").read_text(encoding="utf-8"))
        if any(v != published[k] for k, v in report.items()):
            raise ValueError("Reconstruction and published paired statistics disagree.")
        print("Matched the published counts, examples and paired digests.")
    else:
        print(rendered)


if __name__ == "__main__":
    main()
