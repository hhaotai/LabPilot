"""Replay the already collected SCIDOCS evidence through the public research commands."""

from __future__ import annotations

import tempfile
from pathlib import Path

from . import inquiry
from .study import digest, parse_json

FILES = ("plan.json", "result.json", "PROTOCOL.md", "NOTICE.md")
PAPER_FILES = (
    "NOTICE.md",
    "notes.jsonl",
    *(
        "study/" + name
        for name in ("plan.json", "discovery.json", "cells.csv", "effect.py", "prose.md")
    ),
    *(f"study/history/{number:06}.json" for number in range(1, 7)),
    *(
        "study/runs/3ae55fd483c05a51/" + name
        for name in (
            "experiment.py",
            "input-01.csv",
            "receipt.json",
            "result.json",
            "stderr.txt",
        )
    ),
)
PANEL_FILES = (
    "plan.json",
    "paired.csv",
    "PROTOCOL.md",
    "NOTICE.md",
    *(f"history/{number:06}.json" for number in range(1, 10)),
)


def panel_root() -> Path:
    package = Path(__file__).resolve().parent
    installed = package / "panel_example"
    return installed if installed.is_dir() else package.parent / "examples" / "title-study"


def paper_root() -> Path:
    package = Path(__file__).resolve().parent
    installed = package / "paper_example"
    return installed if installed.is_dir() else package.parent / "examples" / "fourth-cell"


def paper_demo(destination: Path | None = None) -> dict:
    """Regenerate a linked manuscript from archived evidence. Never run example code."""
    from .manuscript import check, generate

    if destination is None:
        with tempfile.TemporaryDirectory(prefix="labpilot-paper-") as td:
            return paper_demo(Path(td) / "example")
    root = paper_root()
    destination.mkdir(parents=True, exist_ok=False)
    for name in PAPER_FILES:
        src, target = root / name, destination / name
        if src.resolve() != src or not src.is_file():
            raise ValueError("示例研究的材料缺失或被重定向")
        target.parent.mkdir(exist_ok=True, parents=True)
        with target.open("xb") as f:
            f.write(src.read_bytes())
    folder, out = destination / "study", destination / "manuscript"
    view = inquiry.snapshot(folder)
    if view["revision"] != "6207156e7b7d9a6ce8873ac9067f5bc153f36498a129a54d43c521a568970ff9":
        raise ValueError("公开初稿的原始历史已变化")
    generate(folder, out, title="摘要长度会改变重复标题的检索收益吗？", prose=folder / "prose.md")
    report = check(folder, out)
    if not report["ok"]:
        raise ValueError(" ".join(report["issues"]))
    return {
        **view,
        "mode": "archived_paper",
        "check": report,
        "manuscript": "manuscript/paper.md",
        "evidence": "manuscript/evidence.json",
    }


def panel_demo(destination: Path | None = None) -> dict:
    """Recheck the original archived exchange. No model is contacted during playback."""
    source = panel_root()
    view = inquiry.snapshot(source)
    if (
        view["revision"] != "deb1fdaac785bbbd1bcc72e38b91a0aadbfb5bf09be58c44dd9b4497705efa09"
        or view["suspended"]
        or view["draft_changed"]
        or digest((source / "paired.csv").read_bytes())
        != "9cb5e04e446cb6e45f8ed63867b781b9b352ea457589ddd69456ee305c661e18"
    ):
        raise ValueError("内置联合评审档案已改变，请重新核对来源")
    if destination:
        destination.mkdir(parents=True, exist_ok=False)
        (destination / "history").mkdir()
        for name in PANEL_FILES:
            with (destination / name).open("xb") as stream:
                stream.write((source / name).read_bytes())
    return {**view, "mode": "archived_panel"}


def example_root() -> Path:
    package = Path(__file__).resolve().parent
    installed = package / "scidocs_example"
    return (
        installed
        if (installed / "plan.json").is_file()
        else package.parent / "examples" / "scidocs"
    )


def _replay(folder: Path) -> dict:
    original = example_root()
    data = {name: (original / name).read_bytes() for name in FILES}
    if (
        digest(data["plan.json"])
        != "1e39c0d8ac1e611d1a5615af36a5b47df95c9ec61e285656b307c39ffe0ab8b7"
    ):
        raise ValueError("内置方案已改变，不能按原方案回放")
    result = parse_json(data["result.json"].decode("utf-8"))
    for batch in result.values():
        for arm in ("original", "placebo"):
            contrast = batch["vs_" + arm]
            net = batch["hits"]["feedback"] - batch["hits"][arm]
            if net != contrast["net"] or net != contrast["gains"] - contrast["losses"]:
                raise ValueError("内置对照的分数与得失数不符")
        if batch["smaller_net"] != min(batch["vs_original"]["net"], batch["vs_placebo"]["net"]):
            raise ValueError("内置对照读数不符")
    for key in ("original", "feedback", "placebo"):
        if sum(result[b]["hits"][key] for b in ("first", "second")) != result["all"]["hits"][key]:
            raise ValueError("内置样例合计不符")
    for name in ("plan.json", "PROTOCOL.md", "NOTICE.md"):
        with (folder / name).open("xb") as f:
            f.write(data[name])
    inquiry.lock(folder, "离线回放，以已公开的事前方案为起点")
    first = inquiry.snapshot(folder)
    with (folder / "result.json").open("xb") as f:
        f.write(data["result.json"])
    current = first
    while current["next"]:
        inquiry.observe(folder, current["next"])
        current = inquiry.snapshot(folder)
    candidate = all(result[k]["smaller_net"] > 0 for k in ("first", "second"))
    inquiry.conclude(
        folder,
        "可将首篇扩词列为候选，仍需独立验证。"
        if candidate
        else "保留原查询。首篇扩词没有在两半都胜过两个对照。",
        "仅限固定的英文标题检索、BM25、抽词方法与 Hit@10。命中引用不说明论文支持某个论断。",
        "若改变抽词方式或阅读量，先在新问题上与同等阅读量的原查询重新比较。",
    )
    return {
        **inquiry.snapshot(folder),
        "initial": first["ranking"],
        "results": result,
        "mode": "replay",
    }


def demo(destination: Path | None = None) -> dict:
    if destination:
        destination.mkdir(parents=True, exist_ok=False)
        return _replay(destination)
    with tempfile.TemporaryDirectory(prefix="labpilot-research-") as temp:
        return _replay(Path(temp))


def report(view: dict) -> str:
    data, plan = view["results"], view["plan"]
    best = view["initial"][0]
    lines = [
        plan["question"],
        "SCIDOCS · 25,657 篇候选论文 · 1,000 个标题查询 · 回放既有研究",
        "",
        "为什么做这个实验",
        plan["decision"],
        "把首篇提供的信息和单纯加词分开。错配组从另一条查询的首篇抽取相同数量的新词。",
        f"共有 {len(plan['hypotheses'])} 种预期。第一项比较无论结果如何，至少排除 {best['guaranteed']} 种。",
        "",
        "前十篇中至少找到一篇已标注引用的查询数",
        "                原查询   首篇扩词   错配扩词",
    ]
    for k, label in (("first", "前半"), ("second", "后半"), ("all", "合计")):
        hits = data[k]["hits"]
        lines.append(
            f"{label} {data[k]['n']:>4}     {hits['original']:>5}     {hits['feedback']:>5}      {hits['placebo']:>5}"
        )
    v, p = data["all"]["vs_original"], data["all"]["vs_placebo"]
    lines += [
        "",
        f"相比错配 {p['net']:+d}，相比原查询 {v['net']:+d}（新增命中 {v['gains']}，丢失 {v['losses']}）。",
        "研究判断如何变化",
    ]
    for item in view["timeline"]:
        if item["type"] == "observation":
            key = item["experiment"]
            fact = view["facts"][key]
            outcome = plan["experiments"][key]["outcomes"][item["outcome"]]
            lines.append(
                f"  {len(item['before'])} → {len(item['after'])}  {outcome}  "
                f"({key}，{fact['value']:+d}，result.json#L{fact['line']})"
            )
    lines += [
        "",
        view["conclusion"]["statement"],
        view["conclusion"]["limit"],
        "重新考虑的条件  " + view["conclusion"]["reopen"],
    ]
    return "\n".join(lines)
