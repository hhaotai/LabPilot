"""Small, source-linked review for a pair of existing multi-agent runs."""

from __future__ import annotations

import json
from pathlib import Path

from .brief import _link, escape
from .debate import ARMS, STRATA, audit

GROUPS = {
    "all": "全部",
    "aligned": "起始选项逐槽相同",
    "different": "明确不同",
    "unknown": "含缺失选项",
}
NAMES = {"peer": "同伴讨论", "self": "自行修订"}


def add_command(sub) -> None:
    p = sub.add_parser("debate", help="对照 DebateLedger 同伴讨论与自行修订记录，检查起点和计票")
    p.add_argument("peer", type=Path)
    p.add_argument("self_only", type=Path)
    p.add_argument("--expected", type=int, help="两臂各自预期的题目数")
    p.add_argument("--out", type=Path, help="保留含逐题依据的 JSON 供 desk 使用")
    p.add_argument("--brief", type=Path, help="生成带原始行链接的 Markdown")
    p.add_argument("--json", action="store_true")


def _gap(row: dict) -> str:
    return f"{row['gap_pp']:+.2f}" if row["n"] else "—"


def _votes(options: list) -> str:
    return " ".join(x or "?" for x in options)


def _summary(result: dict) -> list[str]:
    p = result["protocol"]
    logs, replay = (result["endpoints"][k] for k in ("logged", "r3_alpha"))
    matched = replay["aligned"]
    return [
        f"{p['model_name']} · {p['benchmark']} · 思考 {p['enable_thinking']} · {replay['all']['n']} 道配对题",
        f"讨论减自修，日志原分 {_gap(logs['all'])} 个百分点，按第三轮字母破平复算 {_gap(replay['all'])} 个百分点。",
        f"起始选项逐槽相同的 {matched['n']} 题里，复算后只有讨论答对 {matched['peer_only']} 题，只有自修答对 {matched['self_only']} 题。",
    ]


def handoff(result: dict, paths: tuple[Path, Path], target: Path) -> None:
    if target.suffix.lower() != ".md":
        raise ValueError("交接单请使用 .md 后缀")
    target = target.absolute()
    heading, delta, aligned = _summary(result)
    lines = [
        "# 接收同伴答案后，多答对几题？",
        "",
        escape(heading),
        "",
        f"**{delta}**",
        "",
        aligned,
        "",
        result["limit"],
        "",
        "## 分开看起点和计票方式",
        "",
        "保留日志投票。另取第三轮的三个选项，忽略缺失票，同票时选择字母序最小的候选。正分表示同伴讨论领先。",
        "",
        "| 起始状态 | 题数 | 日志分差（百分点） | 复算分差（百分点） | 讨论对 | 自修对 | 仅讨论对 | 仅自修对 | 都对 | 都错 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for k in STRATA:
        logged = result["endpoints"]["logged"][k]
        r = result["endpoints"]["r3_alpha"][k]
        values = [
            GROUPS[k],
            r["n"],
            _gap(logged),
            _gap(r),
            r["peer_correct"],
            r["self_correct"],
            r["peer_only"],
            r["self_only"],
            r["both"],
            r["neither"],
        ]
        lines.append("| " + " | ".join(map(str, values)) + " |")

    def ref(w: dict, side: str, title: str) -> str:
        row = w[side]
        return _link(paths[ARMS.index(side)], target, f"{title} · L{row['line']}", row["line"])

    lines += ["", "## 同样起始选项，复算后正误不同的题", ""]
    witnesses = [
        w
        for w in result["witnesses"]
        if w["alignment"] == "aligned" and w["peer"]["r3_score"] != w["self"]["r3_score"]
    ]
    if not witnesses:
        lines += ["没有这类记录。若没有可比的起始选项，不能推断两组一致。"]
    else:
        lines += ["| 题目 | 起始选项 | 讨论第三轮 | 自修第三轮 | 正解 |", "|---|---|---|---|---|"]
        for w in witnesses:
            cells = [
                escape(w["id"]),
                _votes(w["peer"]["initial"]),
                *[ref(w, k, _votes(w[k]["votes"])) for k in ARMS],
                w["gold"],
            ]
            lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "## 同一批回答，哪些题因计票而改分？", ""]
    for k in ARMS:
        s = result["sources"][k]
        lines += [
            f"- {NAMES[k]}有 {s['vote_changes']} 题投票答案变化，其中 {s['score_changes']} 题改变正误。"
        ]
    changed = [
        (w, k) for w in result["witnesses"] for k in ARMS if w[k]["r3_score"] != w[k]["score"]
    ]
    if changed:
        lines += ["", "| 题目 | 记录 | 第三轮 | 日志 → 复算 | 正解 |", "|---|---|---|---|---|"]
        for w, k in changed:
            row = w[k]
            cells = [
                escape(w["id"]),
                ref(w, k, NAMES[k]),
                _votes(row["votes"]),
                f"{row['logged_vote']} → {row['r3_vote']}",
                w["gold"],
            ]
            lines.append("| " + " | ".join(cells) + " |")
    lines += [
        "",
        "## 下一步",
        "",
        result["next"],
        "",
        "日志只能核对列出的设置。相同种子不等于相同初稿，当前文件也不足以核对实际计算开销。",
        "",
    ]
    for k, path in zip(ARMS, paths):
        s = result["sources"][k]
        lines.append(f"- {_link(path, target, NAMES[k])} · SHA-256 {s['sha256']}")
    with target.open("x", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def dispatch_debate(args) -> int:
    if args.out and args.out.suffix.lower() != ".json":
        raise ValueError("机器可读报告请使用 .json 后缀")
    for p in (args.out, args.brief):
        if p and (p.exists() or p.is_symlink()):
            raise ValueError(f"已保留已有 {p.name}，请另选文件名")
    result = audit(args.peer, args.self_only, args.expected)
    raw = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    if args.brief:
        handoff(result, (args.peer, args.self_only), args.brief)
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(raw + "\n")
    print(raw if args.json else "\n".join([*_summary(result), result["limit"], result["next"]]))
    return 0
