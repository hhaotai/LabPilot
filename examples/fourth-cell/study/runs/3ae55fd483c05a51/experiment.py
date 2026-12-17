"""Pre-declared four-cell contrast. Pass one paired CSV, emit JSON on stdout."""

import csv
import json
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path


def analyze(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, strict=True)
        names = ["original", "boost", "short", "short_boost"]
        if next(reader, None) != ["id", *names]:
            raise ValueError("Unexpected column layout")
        scores = {}
        for row in reader:
            if len(row) != 5 or not row[0] or row[0] in scores or set(row[1:]) - {"0", "1"}:
                raise ValueError(f"Invalid pair at line {reader.line_num}")
            scores[row[0]] = list(map(int, row[1:]))
    if len(scores) != 1000:
        raise ValueError("Expected 1,000 distinct query IDs")
    ids = sorted(scores, key=lambda q: sha256(q.encode()).digest())
    hits = dict(zip(names, map(sum, zip(*scores.values()))))
    if [hits[key] for key in names[:3]] != [483, 489, 448]:
        raise ValueError("Known cells do not match the original experiment")
    diffs = []
    for key in ids:
        original, boost, short, short_boost = scores[key]
        diffs.append((short_boost - short) - (boost - original))
    return {
        "n": len(scores),
        "hits": hits,
        "full_change": hits["boost"] - hits["original"],
        "short_change": hits["short_boost"] - hits["short"],
        "delta": sum(diffs),
        "halves": [sum(diffs[:500]), sum(diffs[500:])],
        "per_query_interaction": dict(sorted(Counter(diffs).items())),
    }


if __name__ == "__main__":
    print(json.dumps(analyze(sys.argv[1]), indent=2))
