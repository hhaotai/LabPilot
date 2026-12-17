"""Command line for research discovery, explicit execution and manuscript review."""

from __future__ import annotations

import json
from pathlib import Path


def add_workflow(sub):
    def add(name, help_text):
        c = sub.add_parser(name, description=help_text, help=help_text)
        c.set_defaults(workflow=True)
        c.add_argument("--json", action="store_true", help="返回完整结构化结果")
        return c

    c = add("papers", "显式联网检索 Crossref 或 arXiv，仅发送给定检索词或 DOI")
    c.add_argument("query", nargs="?")
    c.add_argument("--source", choices=("crossref", "arxiv"), default="crossref")
    c.add_argument("--doi", help="精确解析 Crossref DOI")
    c.add_argument("--limit", type=int, default=5)
    c.add_argument("--save-to", type=Path, help="新的文献清单 .jsonl，可供 ask 或 discover 检索")

    c = add("note", "把已核对的发现、原文位置和缺口绑定到阅读清单的一条记录")
    c.add_argument("library", type=Path)
    c.add_argument("id")
    c.add_argument("--locator", required=True, help="正文页码、节、表或摘要中的位置")
    c.add_argument("--finding", required=True)
    c.add_argument("--gap", required=True)
    c.add_argument("--stratum", help="可比条件，包括指标、样本和协议")
    c.add_argument("--factor", action="append", metavar="NAME=VALUE")
    c.add_argument("--out", type=Path, required=True, help="追加到研究专用的 .jsonl 笔记")

    c = add("discover", "从方向、文献、已知条件提出可证伪的选题和可编辑方案")
    c.add_argument("topic")
    c.add_argument("--library", type=Path, help="仅供检索的 .jsonl 或文献目录")
    c.add_argument("--query", help="检索词，默认使用研究方向")
    c.add_argument("--notes", type=Path, help="已核读的本地 .jsonl 笔记")
    c.add_argument("--focus", help="将指定因素的影响作为交互问题的关注点")
    c.add_argument("--method", default="候选方法")
    c.add_argument("--baseline", default="当前做法")
    c.add_argument("--control", help="匹配对照，生成双对照设计")
    c.add_argument("--transfer", help="希望复查的外部条件")
    c.add_argument("--scope", help="适用范围")
    c.add_argument("--metric", default="主指标", help="改善量的单位")
    c.add_argument("--margin", type=float, default=0, help="实际差异门槛，单位同指标")
    c.add_argument("--pick", help="指定选题 ID，默认采用首个")
    c.add_argument("--save-to", type=Path, help="在新目录生成 discovery.json 和 plan.json")

    c = add("run", "执行一次显式指定的可信 Python 脚本并保留收据，普通本地进程，无安全沙箱")
    c.add_argument("folder", type=Path)
    c.add_argument("experiment")
    c.add_argument("--script", type=Path, required=True)
    c.add_argument(
        "--input",
        dest="inputs",
        type=Path,
        action="append",
        default=[],
        help="可重复，按顺序传递文件快照",
    )
    c.add_argument("--timeout", type=int, default=60)
    c.add_argument("--preview", action="store_true", help="仅显示输入、指纹和限制")
    c.add_argument("--observe", action="store_true", help="成功后按约定读数")
    c.add_argument("--because", help="复查或修正旧证据的原因")

    c = add("paper", "根据有效观察与有边界的判断生成论文初稿，或复核旧稿")
    c.add_argument("folder", type=Path)
    group = c.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path, help="生成至新目录")
    group.add_argument("--check", type=Path, help="只读核对初稿和证据")
    c.add_argument("--title", help="初稿标题，默认使用研究问题")
    c.add_argument("--prose", type=Path, help="可选的作者段落，支持绑定实测值与已读引用")


def named_values(items: list[str] | None) -> dict:
    values = {}
    for item in items or []:
        name, sep, value = item.partition("=")
        if not sep or not name or not value or name in values:
            raise ValueError("需要不重复的 NAME=VALUE")
        values[name] = value
    return values


def _discovery(result):
    lines = [result["topic"], result["coverage"]]
    if hits := result.get("leads"):
        lines.append("检索线索，需回到原文核对")
        lines.extend(f"  {r['id']}  {r['title']}" for r in hits["matches"])
    for r in result["notes"]:
        lines.extend(
            [
                f"已读 {r['index']}  {r['source']}  {r['locator'] or ''}",
                f"  {r['finding']}  {r['gap']}",
            ]
        )
    for c in result["candidates"]:
        lines.extend(
            [
                f"{c['id']}  {c['question']}",
                "  " + c["basis"],
                "  最小对照  " + c["contrast"],
                "  反例  " + c["counterexample"],
            ]
        )
        if cell := c.get("cell"):
            lines.append("  已有组合来自笔记  " + ", ".join(map(str, cell["notes"])))
    lines.append("建议草稿  " + result["selected"] + "，固定前请核实实际度量和条件。")
    return lines


def dispatch_workflow(args) -> int:
    from . import catalog, discovery

    code = 0
    if args.command == "papers":
        rows = catalog.search(args.query, source=args.source, doi=args.doi, limit=args.limit)
        if args.save_to:
            catalog.save_rows(args.save_to, rows)
        result = {"papers": rows, "reviewed": False}
        lines = [f"找到 {len(rows)} 条元数据，引用前请核对原文。"]
        for row in rows:
            lines.extend([f"{row['id']}  {row.get('year', '')}  {row['title']}", "  " + row["url"]])
    elif args.command == "note":
        if args.library.resolve() == args.out.resolve():
            raise ValueError("笔记与原始材料请分开保存")
        result = catalog.read_note(
            args.library,
            args.id,
            args.locator,
            args.finding,
            args.gap,
            factors=named_values(args.factor),
            stratum=args.stratum,
        )
        discovery.append_note(args.out, result)
        lines = [f"已将 {args.id} 的阅读笔记保存在 {args.out}"]
    elif args.command == "discover":
        options = {k: v for k, v in vars(args).items() if k not in ("command", "workflow", "json")}
        result = discovery.discover(**options)
        lines = _discovery(result)
        if args.save_to:
            lines.append(f'查看方案  labpilot plan "{args.save_to}"')
    elif args.command == "run":
        from .execution import execute

        result = execute(
            args.folder,
            args.experiment,
            args.script,
            args.inputs,
            timeout=args.timeout,
            preview=args.preview,
            observe=args.observe,
            why=args.because,
        )
        lines = [f"{args.experiment}  ·  {result['status']}  ·  {args.timeout} 秒上限"]
        lines.extend(f"  {f['name']}  {f['sha256']}" for f in result["files"])
        if args.preview:
            lines.append("仅预览。执行时使用当前 Python 和文件快照，脚本拥有当前用户的进程权限。")
        else:
            lines.append(f"收据  runs/{result['id']}/receipt.json")
            if result["status"] != "success":
                code = 2
                lines.append(result["diagnostic"])
            else:
                lines.append(f"读数  {result['value']}  ·  {result['outcome']}")
                lines.append(
                    "已记入研究历史"
                    if result.get("observation")
                    else f'尚未登记观测。使用 labpilot observe "{args.folder}" {args.experiment} --run {result["id"]}'
                )
    else:
        from . import manuscript

        if args.check:
            if args.title or args.prose:
                raise ValueError("--title 和 --prose 仅用于生成新稿件")
            result = manuscript.check(args.folder, args.check)
            code = 0 if result["ok"] else 2
            lines = ["原证据和初稿一致，仍需作者核阅语义。" if result["ok"] else "初稿需要复核。"]
            lines.extend("  " + s for s in result["issues"])
        else:
            result = manuscript.generate(args.folder, args.out, title=args.title, prose=args.prose)
            lines = [f"已生成可复核初稿  {args.out / 'paper.md'}", *result["warnings"]]
    print(
        json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2)
        if args.json
        else "\n".join(lines)
    )
    return code
