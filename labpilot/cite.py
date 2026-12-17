"""Check one manuscript number without requiring a pre-existing desk."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .desk import Desk
from .desk_view import handoff, text_report
from .study import fingerprint


def add_command(sub) -> None:
    p = sub.add_parser("cite", help="直接核对一处文稿数字与结果 JSON，默认只读")
    p.add_argument("draft", type=Path, help="正文、论文或实验台账")
    p.add_argument("report", type=Path, help="已有结果 JSON")
    p.add_argument("--number", required=True, help="原句，只将要核对的数字换成 {number}")
    p.add_argument("--pointer", required=True, help="结果文件中的 JSON Pointer")
    p.add_argument("--atol", type=float, default=0, help="两数允许的最大绝对差")
    p.add_argument("--save-to", type=Path, help="核对一致时在新目录保存交接声明和快照")
    p.add_argument("--json", action="store_true")


def citation(draft: Path, report: Path, number: str, pointer: str, atol: float = 0) -> Desk:
    """Bind one literal manuscript context to a single result field."""
    draft, report = (path.resolve(strict=True) for path in (draft, report))
    if draft.samefile(report):
        raise ValueError("请分别提供文稿和结果文件")
    roots = {"paper": draft.parent, "logs": report.parent}
    sources = {
        "text": {"root": "paper", "path": draft.name, "label": "文稿数字", "number": number},
        "result": {
            "root": "logs",
            "path": report.name,
            "label": "结果字段",
            "pointer": pointer,
        },
    }
    spec = {
        "id": "citation-" + fingerprint(sources)[:12],
        "title": "文稿数字与结果对账",
        "sources": sources,
        "claims": [
            {
                "id": "citation",
                "kind": "reconciliation",
                "question": "文稿中的数字与选定结果一致吗？",
                "finding": f"两处数字在指定的绝对容差 {atol:g} 内一致。",
                "limit": "该检查只覆盖指定数字，指标单位、样本范围和解释仍需核对。",
                "next": "确认两处采用同一指标和分母后再引用。",
                "refs": ["text", "result"],
                "checks": [{"left": "text", "right": "result", "atol": atol}],
            }
        ],
    }
    return Desk(spec, roots)


def _save(desk: Desk, folder: Path) -> dict:
    folder.mkdir(parents=True, exist_ok=False)
    manifest = folder / "desk.json"
    baseline = folder / "baseline.json"
    files = {
        manifest: desk.spec,
        folder / "roots.json": {name: root.as_posix() for name, root in desk.roots.items()},
    }
    for path, content in files.items():
        with path.open("x", encoding="utf-8", newline="\n") as f:
            json.dump(content, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.write("\n")
    desk.pin(baseline)
    saved = Desk(manifest, desk.roots, baseline)
    result = saved.capture()
    handoff(saved, result, folder / "review.md")
    result["saved"] = True
    return result


def dispatch_cite(args: argparse.Namespace) -> int:
    desk = citation(args.draft, args.report, args.number, args.pointer, args.atol)
    result = desk.capture()
    if args.save_to and not result["needs_review"]:
        result = _save(desk, args.save_to)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    else:
        print(text_report(result))
        if result.get("saved"):
            print(f"已保存到 {args.save_to}。交接目录含本机路径，请保留在本地。")
    return 2 if result["needs_review"] else 0
