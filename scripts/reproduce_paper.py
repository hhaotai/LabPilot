"""Rebuild the fourth-cell study from published paired scores. Offline, no training."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from labpilot import discovery, execution, inquiry, manuscript
from labpilot.study import digest, parse_json

CASE = ROOT / "examples" / "fourth-cell"
SOURCE = CASE / "study"
TABLE_SHA256 = "a235966e4013c76111e5637453d6ee6d7f53efa756ef04a851bf449ce5b25cda"
SCRIPT_SHA256 = "a19138a7073a771d0af29e938a9deffeeedc08ed197f13371c308fed4e53a911"


def reproduce(out: Path):
    """New history and run IDs. The published judgment is reused only on identical evidence."""
    if out.exists() or out.is_symlink():
        raise ValueError("Please choose a new output folder")
    for name, checksum in (("effect.py", SCRIPT_SHA256), ("cells.csv", TABLE_SHA256)):
        if digest((SOURCE / name).read_bytes()) != checksum:
            raise ValueError(f"Expected the published {name} with LF line endings")
    original = inquiry.snapshot(SOURCE)
    if original["suspended"] or original["draft_changed"] or not original["conclusion"]:
        raise ValueError("The published evidence needs review")
    folder = out / "study"
    ideas = discovery.discover(
        "标题与摘要对论文检索的影响",
        notes=CASE / "notes.jsonl",
        method="重复标题",
        baseline="保留单次标题",
        focus="标题出现次数",
        metric="命中条数",
        margin=10,
        save_to=folder,
    )
    cell = ideas["candidates"][0].get("cell")
    if not cell or cell["missing"] != {"摘要范围": "前 36 词", "标题出现次数": "三次"}:
        raise ValueError("Could not recover the missing comparison")
    print("1. 已读材料中缺少", cell["missing"])
    if ideas["draft"]["prior_work"] != original["plan"]["prior_work"]:
        raise ValueError("The notes have changed, review prior work before continuing")
    # Keep the proposed draft. Replay the researcher's prior edits rather than infer them.
    (folder / "plan.json").rename(folder / "proposed.json")
    for name in ("plan.json", "effect.py", "cells.csv", "prose.md"):
        shutil.copyfile(SOURCE / name, folder / name)
    inquiry.lock(folder, "已见结果，离线复算公开方案，沿用原始判据。")
    for key in ("full", "truncated"):
        inquiry.observe(folder, key)
    run = execution.execute(
        folder, "contrast", folder / "effect.py", [folder / "cells.csv"], observe=True
    )
    if not run.get("observation"):
        raise ValueError("Execution needs review. " + run["status"])
    current = inquiry.snapshot(folder)
    for key, old in original["facts"].items():
        new = current["facts"][key]
        same = all(old.get(k) == new.get(k) for k in ("paired", "value", "outcome"))
        if "run" in old:
            # The archived stdout keeps its original bytes. Fresh runs can use LF or CRLF.
            prior_result = parse_json((SOURCE / old["source"]["path"]).read_text(encoding="utf-8"))
            result = parse_json((folder / new["source"]["path"]).read_text(encoding="utf-8"))
            same = same and prior_result == result
        else:
            same = same and old["file_sha256"] == new["file_sha256"]
        if not same:
            raise ValueError(f"Evidence for {key} changed. Re-evaluate the judgment.")
    print("2. 配对净差和交互差", {k: f["value"] for k, f in current["facts"].items()})
    inquiry.conclude(folder, **original["conclusion"])
    manuscript.generate(
        folder,
        out / "manuscript",
        title="摘要长度会改变重复标题的检索收益吗？",
        prose=folder / "prose.md",
    )
    report = manuscript.check(folder, out / "manuscript")
    if not report["ok"]:
        raise ValueError(" ".join(report["issues"]))
    print("3. 已核对", out / "manuscript" / "paper.md")
    print("4. 新执行收据", folder / "runs" / run["id"] / "receipt.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="New folder for a fresh replay")
    try:
        reproduce(parser.parse_args().out.resolve())
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc)) from None


if __name__ == "__main__":
    main()
