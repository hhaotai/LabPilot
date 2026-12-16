"""Reconstruct the example from the pinned official leaderboard, then compare bytes."""

import argparse
import csv
import hashlib
import io
import json
import re
import urllib.request
from pathlib import Path

REVISION = "193160a463a435d05cf44a1fa9dc5eac832113c3"
BLOB = "1609701d2d73b0f785d28d247155886062d942f1"
URL = f"https://raw.githubusercontent.com/SWE-bench/swe-bench.github.io/{REVISION}/data/leaderboards.json"
DATA = Path(__file__).resolve().parents[1] / "examples" / "verified"
PAIRS = {
    "a": "20260217_mini-v2.0.0_gpt-5-2-high",
    "b": "20260217_mini-v2.0.0_claude-4-5-sonnet-high",
}


def reconstruct(raw: bytes) -> dict[str, str]:
    digest = hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
    if digest != BLOB:
        raise ValueError(f"Leaderboard Git blob mismatch: {digest}")
    [board] = [b for b in json.loads(raw)["leaderboards"] if b["name"] == "Verified"]
    outputs = {}
    reference = None
    for side, folder in PAIRS.items():
        [run] = [r for r in board["results"] if r["folder"] == folder]
        rows = run["per_instance_details"]
        if len(rows) != 500 or (reference is not None and set(rows) != reference):
            raise ValueError("Unexpected population")
        reference = set(rows)
        stream = io.StringIO()
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["id", "group", "resolved"])
        for key, value in sorted(rows.items()):
            match = re.fullmatch(r"(.+)-[0-9]+", key)
            if not match or type(value["resolved"]) is not bool:
                raise ValueError(key)
            writer.writerow([key, match[1], int(value["resolved"])])
        count = sum(row["resolved"] for row in rows.values())
        if count * 100 / len(rows) != run["resolved"]:
            raise ValueError(f"Aggregate disagrees with instance flags for {side}")
        outputs[side] = stream.getvalue()
        print(f"{side.upper()}  {count} / {len(rows)}  {run['resolved']}%  {folder}")
    return outputs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, nargs="?", help="local leaderboards.json")
    args = parser.parse_args()
    if args.source:
        payload = args.source.read_bytes()
    else:
        with urllib.request.urlopen(URL, timeout=40) as response:
            payload = response.read()
    for label, result in reconstruct(payload).items():
        if result != (DATA / f"{label}.csv").read_text(encoding="utf-8"):
            raise SystemExit(f"{label}.csv differs from the pinned leaderboard")
    print(f"Both CSVs match leaderboard blob {BLOB} (LF-normalized).")
