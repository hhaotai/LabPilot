"""LabPilot CLI. Network lookups and local execution require explicit commands."""

from __future__ import annotations

import argparse
import csv
import decimal
import json
import sqlite3
import sys
from pathlib import Path

from . import __version__
from .cite import add_command as add_cite
from .cite import dispatch_cite
from .debate_view import add_command as add_debate
from .debate_view import dispatch_debate
from .demo import demo
from .desk_view import add_command as add_desk
from .desk_view import dispatch_desk
from .engine import review, summarize
from .evidence import collect, sample_refs
from .memory import details, history, load_record, save
from .render import ref_text, render
from .research_view import add_research, dispatch_research
from .rounds_view import add_command as add_rounds
from .rounds_view import dispatch_rounds
from .study import Study, validate
from .workflow_view import add_workflow, dispatch_workflow


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="labpilot", description="接手研究问题，复核已有证据，决定下一步。"
    )
    p.add_argument("--version", action="version", version=f"LabPilot {__version__}")
    sub = p.add_subparsers(dest="command", required=True)
    add_research(sub)
    add_workflow(sub)
    add_cite(sub)
    add_desk(sub)
    add_debate(sub)
    add_rounds(sub)

    def command(name, help_text, *, study=False, json_output=True):
        c = sub.add_parser(name, help=help_text, description=help_text)
        if study:
            c.add_argument("study", type=Path, nargs="?", default=Path("study.json"))
        if json_output:
            c.add_argument("--json", action="store_true", help="输出机器可读报告")
        return c

    c = command("demo", "用现成记录演示科研流程，全程离线")
    c.add_argument(
        "case",
        nargs="?",
        choices=("research", "panel", "paper", "verified", "votes", "rounds"),
        help="paper 论文与证据，research 研究决策，panel 独立预测，rounds 多轮讨论，verified 编程评测，votes 投票对照",
    )
    c.add_argument("--save-to", type=Path, help="保留新的独立研究目录，供后续会话使用")

    c = command("controls", "从验证集实验记录找已有对照，提出缺失的单因素组合")
    c.add_argument("ledger", type=Path)

    c = command("mmlu-impact", "按公开调查的条件上界决定是否继续复核旧回答")
    c.add_argument("table", type=Path)
    c.add_argument("--weight", choices=("micro", "macro"), default="micro")
    c.add_argument("--tolerance-pp", required=True)
    c.add_argument("--within-group", action="store_true", help="仅在原命中的碰撞组内重映射")
    c.add_argument("--checked", type=Path, help="人工核对过的原始记录与改分")
    c.add_argument("--harness", type=Path, help="用于核对两个旧版文件的 lm-eval 仓库")

    c = command("init", "从两份现有日志创建研究声明", json_output=False)
    c.add_argument("a", type=Path)
    c.add_argument("b", type=Path)
    c.add_argument("--out", type=Path, default=Path("study.json"))
    c.add_argument("--id", default="comparison")
    c.add_argument("--format", choices=("csv", "jsonl", "lm-eval"))
    c.add_argument("--metric", default="score")
    c.add_argument("--task")
    c.add_argument("--task-version")
    c.add_argument("--filter")
    c.add_argument("--expected", type=int)
    c.add_argument("--question", default="在声明的范围内，A 的得分率是否严格高于 B 的得分率？")
    c.add_argument("--scope", default="限两份输入文件可见样本。")
    c.add_argument("--hypothesis", help="未证实的解释")
    c.add_argument("--alternative", help="其他可能原因")
    c.add_argument("--falsifier", help="什么观察会让你放弃原解释")
    c.add_argument(
        "--watch",
        action="append",
        default=[],
        metavar="ROLE=PATH",
        help="跟踪文件，例如 --watch scorer=eval/score.py。可以重复指定",
    )
    c.add_argument("--weight", choices=("micro", "macro"), default="micro")
    c.add_argument("--margin-pp", type=float, default=0)

    c = command("record", "保存原始主张、判据、逐项观测与指纹", study=True)
    c.add_argument("--because", help="另存一次修订的理由")
    c = command("review", "复核原主张，按需改变汇报条件", study=True)
    c.add_argument("--against", default="first", help="first、latest 或指纹前缀，默认对照最初主张")
    c.add_argument("--weight", choices=("micro", "macro"))
    c.add_argument("--margin-pp", type=float)
    c.add_argument(
        "--merge-commas", action="store_true", help="GSM8K 自一致性，先合并逗号写法再投票"
    )
    c.add_argument("--fresh", action="store_true", help="只看当前记录")
    c.add_argument("--brief", type=Path, help="同时生成带证据链接的 Markdown 交接单")
    c.add_argument("--wiki", type=Path, help="回读已绑定 ARIS 结论的状态与反证")
    command("history", "列出研究修订与原始判据", study=True)
    c = command("recall", "只读回历史观测，当前日志缺失也可以使用", study=True)
    c.add_argument("--against", default="first")
    c = command("inspect", "列出可回到原始文件的证据位置", study=True)
    c.add_argument("--group")
    c.add_argument("--all", action="store_true", help="也包括同分项")
    c.add_argument("--limit", type=int, default=8)

    c = command("install-skill", "复制项目级技能，无需更改全局设置", json_output=False)
    c.add_argument("project", type=Path, nargs="?", default=Path.cwd())
    c.add_argument("--client", choices=("codex", "claude"), default="codex")
    c.add_argument(
        "--portable",
        action="store_true",
        help="一并复制标准库版 CLI 与公开样例，之后无需 pip 或 MCP",
    )
    c.add_argument(
        "--upgrade",
        action="store_true",
        help="更新技能目录内已存在的 LabPilot 托管文件（不改动其他自建文件）",
    )
    c = command(
        "connect", "为当前项目生成只读 MCP 配置，保留已有设置", study=True, json_output=False
    )
    c.add_argument("--client", choices=("codex", "claude"), default="codex")
    c.add_argument("--project", type=Path, default=Path.cwd())
    c.add_argument("--wiki", type=Path)
    c.add_argument("--ledger", type=Path)
    c.add_argument("--preview", action="store_true", help="只输出配置片段")
    c = command("mcp", "为一份研究声明启动只读 stdio MCP 服务", study=True, json_output=False)
    c.add_argument("--wiki", type=Path)
    c.add_argument("--ledger", type=Path)
    c = command("aris", "用本地可信 ARIS 工具导出研究记录", study=True, json_output=False)
    c.add_argument("--aris-root", required=True, type=Path)
    c.add_argument("--wiki", type=Path, required=True)
    c.add_argument("--against", default="first")
    return p


def initialize(args: argparse.Namespace) -> None:
    root = args.out.resolve().parent
    fmt = args.format or ("csv" if args.a.suffix.lower() == ".csv" else "jsonl")
    files = [p.resolve(strict=True) for p in (args.a, args.b)]
    if files[0] == files[1] or not all(p.is_file() and p.is_relative_to(root) for p in files):
        raise ValueError("两份日志应是研究声明所在目录内的不同文件")
    measure = {"format": fmt, "metric": args.metric}
    for name, value in (
        ("task", args.task),
        ("version", args.task_version),
        ("filter", args.filter),
        ("expected", args.expected),
    ):
        if value is not None:
            measure[name] = value
    spec = {
        "id": args.id,
        "question": args.question,
        "scope": args.scope,
        "runs": [
            {"name": f"{side} · {p.stem}", "path": p.relative_to(root).as_posix()}
            for side, p in zip("AB", files)
        ],
        "measure": measure,
        "rule": {"weight": args.weight, "margin_pp": args.margin_pp},
    }
    for key in ("hypothesis", "alternative", "falsifier"):
        if value := getattr(args, key):
            spec[key] = value
    for item in args.watch:
        role, sep, filename = item.partition("=")
        if not sep or not filename:
            raise ValueError("--watch 需要 ROLE=PATH")
        source = Path(filename).resolve(strict=True)
        if not source.is_file() or not source.is_relative_to(root):
            raise ValueError("--watch 只能跟踪研究目录内的文件")
        spec.setdefault("watch", []).append(
            {"role": role, "path": source.relative_to(root).as_posix()}
        )
    validate(spec)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(spec, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(f"已创建 {args.out}。请保留真实研究问题、范围与假设，再用 record 保存初始记录。")


def dump(value: object) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False))


def dispatch(args: argparse.Namespace) -> int:
    cmd = args.command
    if getattr(args, "workflow", False):
        return dispatch_workflow(args)
    if getattr(args, "research", False) or (
        cmd == "demo" and args.case in ("research", "panel", "paper")
    ):
        return dispatch_research(args)
    if cmd == "rounds" or (cmd == "demo" and args.case == "rounds"):
        return dispatch_rounds(args)
    if cmd == "cite":
        return dispatch_cite(args)
    if cmd == "desk":
        return dispatch_desk(args)
    if cmd == "debate":
        return dispatch_debate(args)
    if cmd == "mmlu-impact":
        from .impact import impact, render_impact

        result = impact(
            args.table,
            tolerance_pp=args.tolerance_pp,
            weight=args.weight,
            within_group=args.within_group,
            checked=args.checked,
            harness=args.harness,
        )
        if args.json:
            dump(result)
        else:
            print(render_impact(result))
        return 0
    if cmd == "controls":
        from .controls import read_ledger, render_controls

        result = read_ledger(args.ledger)
        if args.json:
            dump(result)
        else:
            print(render_controls(result))
        return 0
    if cmd == "init":
        initialize(args)
        return 0
    if cmd == "install-skill":
        from .install import install

        print(install(args.project, args.client, portable=args.portable, upgrade=args.upgrade))
        return 0
    if cmd == "connect":
        from .install import connection

        print(
            connection(
                args.project,
                Study.open(args.study),
                args.client,
                wiki=args.wiki,
                ledger=args.ledger,
                preview=args.preview,
            )
        )
        return 0
    if cmd == "mcp":
        from .server import serve

        serve(args.study, wiki=args.wiki, ledger=args.ledger)
        return 0
    if cmd == "demo":
        result = demo(args.case, args.save_to)
    else:
        study = Study.open(args.study)
        if cmd == "aris":
            from .aris import export

            print(export(load_record(study, args.against), args.aris_root, args.wiki))
            return 0
        if cmd == "record":
            record = save(study, args.because)
            if args.json:
                dump(summarize(record))
            else:
                print(
                    f"已记录 {study.name} · {details(record)['revision'][:12]} · {record['created']}"
                )
                print(f'下次运行 labpilot review "{args.study}" 可复核原判断。')
            return 0
        if cmd == "history":
            rows = history(study)
            if args.json:
                dump(rows)
            elif not rows:
                print("还没有已保存的研究记录。")
            else:
                for row in rows:
                    print(row["revision"][:12], row["created"], row["status"], row["reason"])
            return 0
        if cmd == "recall":
            result = summarize(load_record(study, args.against))
            if args.json:
                dump(result)
            else:
                from .render import _headline

                print("历史记录，尚未核对当前文件。", result["record"]["revision"][:12])
                print(result["study"]["question"])
                print(_headline(result["observed"]))
                for key in ("scope", "hypothesis", "alternative", "falsifier"):
                    if result["study"].get(key):
                        print(result["study"][key])
                if result.get("decision"):
                    print("当时建议", result["decision"]["next"]["action"])
            return 0
        if cmd == "inspect":
            if not 1 <= args.limit <= 10000:
                raise ValueError("--limit 需要在 1 到 10000 之间")
            rows = sample_refs(
                collect(study), args.group, limit=args.limit, disagreements_only=not args.all
            )
            if args.json:
                dump(rows)
            elif rows:
                print("\n".join(map(ref_text, rows)))
            else:
                print("无匹配记录。可用 --all 查看同分项。")
            return 0
        result = review(
            study,
            weight=args.weight,
            margin_pp=args.margin_pp,
            against=args.against,
            fresh=args.fresh,
            merge_commas=args.merge_commas,
            wiki=args.wiki,
        )
        if args.brief:
            from .brief import write_handoff

            write_handoff(study, result, args.brief)
    if args.json:
        dump(result)
    else:
        print(render(result))
        if cmd == "demo" and args.save_to:
            print(f"\n已保留研究声明、原始记录和初始判定  {args.save_to / 'study.json'}")
    return 2 if result.get("blocked") else 0


def main() -> int:
    args = parser().parse_args()
    try:
        return dispatch(args)
    except (
        TypeError,
        ValueError,
        OSError,
        RuntimeError,
        OverflowError,
        csv.Error,
        sqlite3.Error,
        decimal.InvalidOperation,
    ) as exc:
        print(f"LabPilot · {exc}", file=sys.stderr)
        return 2
