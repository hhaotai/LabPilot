"""CLI and Markdown handoff for cross-file claim review."""

from __future__ import annotations

import json
from pathlib import Path

from .brief import _link, escape
from .desk import BLOCKING, LEVELS, STATES, Desk
from .sources import read_roots, source_path


def add_command(sub) -> None:
    p = sub.add_parser("desk", help="只读复核现有研究材料，可在项目之外保存证据引用")
    p.add_argument("manifest", type=Path, help="声明研究问题和证据位置的 JSON")
    p.add_argument("--roots", type=Path, help="可信的本机目录映射，省略时仅绑定声明所在目录")
    p.add_argument("--against", type=Path, help="与已保存的引用快照比较")
    p.add_argument("--pin", type=Path, help="将此次研究判断与证据绑定，写入新 JSON")
    p.add_argument("--because", help="修订原因")
    p.add_argument("--brief", type=Path, help="另存 Markdown 交接单")
    p.add_argument("--json", action="store_true", help="输出结构化证据")
    p.add_argument("--only", help="只读取指定问题使用的证据")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--mcp", action="store_true", help="只读 stdio MCP 服务")
    mode.add_argument("--connect", choices=("codex", "claude"), help="配置项目级只读 MCP")
    p.add_argument("--project", type=Path, help="接入目录，默认使用声明所在目录")
    p.add_argument("--preview", action="store_true", help="只打印连接配置，不写文件")


def _value(fact: dict) -> str:
    if "error" in fact:
        return fact["error"]
    if fact["source"].get("sha256") or (
        isinstance(fact["value"], str)
        and len(fact["value"]) == 64
        and all(ch in "0123456789abcdef" for ch in fact["value"])
    ):
        return fact["value"][:12] + "…"
    if fact["source"].get("exists"):
        return "文件已出现" if fact["value"] else "当前路径无文件"
    if "quote" in fact["source"]:
        return "定位原文"
    return str(fact["value"])


def _summary(result: dict) -> str:
    checks = result["checks"]
    parts = [f"{len(result['claims'])} 个问题", f"{len(result['facts'])} 处引用"]
    if checks["total"]:
        parts.append(f"{checks['matched']}/{checks['total']} 项交叉核对一致")
    if result["pending"]:
        parts.append(f"{len(result['pending'])} 个问题仍在等证据")
    return " · ".join(parts)


def _location(fact: dict) -> str:
    filename = Path(fact["source"]["path"]).name
    return filename + (f"#L{fact['line']}" if fact.get("line") else "")


def text_report(result: dict) -> str:
    lines = [result["title"], "本次核对  " + result["checked_at"]]
    lines.append(_summary(result))
    if not result["against"]:
        lines.append("尚无对照快照。以下为作者或助手写入的判断，未核对历史变化。")
    for card in result["claims"]:
        lines += [
            "",
            f"{card['id']} · {LEVELS[card['kind']]} · {STATES[card['state']]}",
            card["question"],
            card["finding"] or "暂缓沿用原判断。",
        ]
        for key in card["refs"]:
            fact = result["facts"][key]
            if fact["state"] in BLOCKING:
                before = f"{fact['previous']} → " if "previous" in fact else ""
                if fact.get("context_changed"):
                    before = "上下文或来源变化，值仍为 "
                lines.append(
                    f"  {fact['source']['label']}  ·  {STATES[fact['state']]}  ·  {before}{_value(fact)}"
                )
        for check in card["checks"]:
            a, b = (result["facts"][check[k]] for k in ("left", "right"))
            if check["match"] is False:
                lines.append(
                    f"  核对不符  {_value(a)} ({_location(a)}) ↔ {_value(b)} ({_location(b)})"
                )
            elif check["match"] and any("number" in f["source"] for f in (a, b)):
                values = [f"{_value(f)} ({_location(f)})" for f in (a, b)]
                lines.append(f"  核对一致  {values[0]} ↔ {values[1]}")
        lines += ["边界  " + card["limit"], "下一步  " + card["next"]]
    if result["removed"]:
        lines.append("本次声明不再包含  " + ", ".join(result["removed"]))
    return "\n".join(lines)


def handoff(desk: Desk, result: dict, target: Path) -> None:
    if target.suffix.lower() != ".md":
        raise ValueError("交接单请使用 .md 后缀")
    target = target.parent.resolve() / target.name
    lines = [f"# {escape(result['title'])}", "", "核对时间　" + result["checked_at"], ""]
    lines += ["**" + _summary(result) + "**", ""]
    if result.get("against"):
        lines += [f"对照记录　\x60{result['against'][:12]}\x60　·　{result['baseline_time']}", ""]
    lines += [
        "研究判断由作者或助手写入。程序核对指定原文、字段和交叉引用。引用保持一致并不能证明解释成立。",
        "",
    ]
    for card in result["claims"]:
        lines += [
            f"## {escape(card['question'])}",
            "",
            f"**{LEVELS[card['kind']]}　·　{STATES[card['state']]}**",
            "",
            escape(card["finding"] or "证据或主张已变，暂缓沿用原判断。"),
            "",
        ]
        if card["edited"]:
            lines += ["原问题的文字、条件或证据清单变化了。", ""]
        lines += ["| 证据 | 当前记录 | 原始位置 | 核对 |", "|---|---|---|---|"]
        for key in card["refs"]:
            fact = result["facts"][key]
            source = fact["source"]
            target_text = Path(source["path"]).name
            link = escape(target_text)
            if not fact.get("error") and (not source.get("exists") or fact["value"]):
                path = source_path(desk.roots, source)
                if fact["line"]:
                    target_text += " · 第 " + str(fact["line"]) + " 行"
                link = _link(path, target, target_text, fact["line"])
            val = escape(_value(fact))
            if "previous" in fact:
                val = escape(str(fact["previous"])[:72]) + " → " + val
            if fact.get("context_changed"):
                val += "（上下文或来源变化）"
            lines.append(
                f"| {escape(source['label'])} | {val} | {link} | {STATES[fact['state']]} |"
            )
        lines.append("")
        for check in card["checks"]:
            names = [
                escape(result["facts"][check[k]]["source"]["label"]) for k in ("left", "right")
            ]
            match = {None: "不能核对", False: "不一致", True: "一致"}[check["match"]]
            tol = f"（绝对容差 {check['atol']:g}）" if "atol" in check else ""
            lines.append(f"- {names[0]} 与 {names[1]}　**{match}**{tol}")
        lines += [
            "",
            "**结论边界**　" + escape(card["limit"]),
            "",
            "**下一步**　" + escape(card["next"]),
            "",
        ]
    if result["removed"]:
        lines += ["原快照中还有本次移除的问题　" + escape(", ".join(result["removed"])), ""]
    if desk.manifest:
        lines += ["---", "", "LabPilot　·　" + _link(desk.manifest, target, "问题与引用定义")]
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write("\n".join(lines) + "\n")


def dispatch_desk(args) -> int:
    if args.only is not None and (args.mcp or args.connect or args.pin):
        raise ValueError("--only 仅用于复核，不适用于连接和存档")
    if (args.mcp or args.connect) and (args.pin or args.brief or args.because or args.json):
        raise ValueError("连接 MCP 和写入快照、导出报告应分开进行")
    if (args.project or args.preview) and not args.connect:
        raise ValueError("--project 和 --preview 需要 --connect")
    if args.because and not args.pin:
        raise ValueError("--because 必须与 --pin 一起使用")
    roots = read_roots(args.manifest, args.roots)
    desk = Desk(args.manifest, roots, args.against)
    if args.connect:
        from .install import desk_connection

        print(
            desk_connection(
                args.project or desk.manifest.parent,
                args.connect,
                desk.manifest,
                args.roots,
                args.against,
                args.preview,
            )
        )
        return 0
    if args.mcp:
        from .server import serve_desk

        serve_desk(desk)
        return 0
    for path, ext in ((args.pin, ".json"), (args.brief, ".md")):
        if not path:
            continue
        if path.suffix.lower() != ext or path.exists() or path.is_symlink():
            raise ValueError(f"请选择新的 {ext} 文件，已有文件不会被覆盖")
        for selector in desk.spec["sources"].values():
            if not selector.get("exists"):
                continue
            try:
                watched = source_path(roots, selector)
            except (OSError, ValueError):
                continue
            if watched == path.resolve():
                raise ValueError("不能把交接单或快照写入待观察的制品路径")
    if args.pin:
        desk.pin(args.pin, args.because)
        desk = Desk(args.manifest, roots, args.pin)
    result = desk.capture(args.only)
    if args.brief:
        handoff(desk, result, args.brief)
    print(
        json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
        if args.json
        else text_report(result)
    )
    return 2 if result["needs_review"] else 0
