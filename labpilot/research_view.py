"""Agent and terminal entry points for an inquiry, from a question to the next decision."""

from __future__ import annotations

import json
from pathlib import Path

from . import inquiry, panel
from .brief import _link, escape
from .design import MODE_NAMES, decide
from .study import label, local_file


def add_research(sub):
    def command(name, text):
        p = sub.add_parser(name, help=text, description=text)
        p.set_defaults(research=True)
        p.add_argument("--json", action="store_true", help="结构化返回")
        if name not in ("ask", "pair"):
            p.add_argument("folder", type=Path, help="包含 plan.json 的研究目录")
        return p

    p = command("ask", "从研究想法出发，寻找已有工作和相关决策")
    p.add_argument("question")
    p.add_argument(
        "--template", choices=("memory", "debate", "rag"), help="载入一份可编辑的实验设计"
    )
    p.add_argument("--library", type=Path, help="阅读清单 JSONL 或 Markdown / TXT 目录")
    p.add_argument("--memory", type=Path, help="查找此目录下一层的已存研究")
    p.add_argument("--context", type=Path, action="append", help="上游研究材料，可重复传入")
    p.add_argument("--metric", default="loss", help="可选的 Trainer 或 W&B 指标")
    p.add_argument("--query", help="文献与记忆检索词，默认使用研究问题")
    p.add_argument("--limit", type=int, default=5)
    p.add_argument("--save-to", type=Path, help="在新目录生成方案草稿，供研究者与 Agent 补全")

    p = command("pair", "直接复核一张逐项 0/1 配对表，查看得失和改变判定所需的最小评分变化")
    p.add_argument("table", type=Path, help="包含唯一 id 的 CSV")
    p.add_argument("--candidate", required=True, help="候选方法列名")
    p.add_argument("--reference", required=True, help="基线列名")
    p.add_argument("--expected", type=int, help="期望配对数，缺失时停止判定")
    p.add_argument("--margin-pp", help="严格超过的门槛，单位为百分点，不填只报告观测")

    p = command("plan", "比较实验能区分哪些解释，按需固定预测")
    p.add_argument("--lock", action="store_true", help="将当前方案写入新版本")
    p.add_argument("--because", help="改变研究设计时说明理由")
    p.add_argument("--blind", type=Path, help="仅导出无成绩、无预期结论的设计审阅请求")
    p.add_argument("--diff", action="store_true", help="对比当前 plan.json 草稿与最近一次锁定方案")

    p = command("panel", "为 2 至 8 位评审创建独立任务，按每对预测核对证据")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--queue", nargs="+", metavar="NAME", help="在研究目录生成独立请求")
    group.add_argument("--collect", action="store_true", help="固定已到回复，齐备后一起揭示")
    group.add_argument("--close", metavar="REASON", help="结束未完成的评审，保留已固定的摘要")
    p.add_argument(
        "--worker",
        action="append",
        metavar="NAME=SCRIPT.py",
        help="显式授权并行运行的本地评审适配器，可重复",
    )
    p.add_argument("--timeout", type=int, default=60, help="每个适配器最长运行秒数")
    p.add_argument(
        "--wait", type=int, metavar="SECONDS", help="与 --collect 合用，限时等待当前方案的答复"
    )

    p = command("next", "接手问题，重读证据或预演不同结果")
    group = p.add_mutually_exclusive_group()
    group.add_argument(
        "--if", dest="scenario", metavar="ID=OUTCOME", help="预演一个新结果或替换已有读数，不写回"
    )
    group.add_argument("--mcp", action="store_true", help="为该问题提供只读 stdio 服务")
    group.add_argument("--connect", choices=("codex", "claude"), help="创建项目级 MCP 配置")
    p.add_argument("--project", type=Path, help="接入的项目目录，默认使用研究目录")
    p.add_argument("--preview", action="store_true", help="只打印配置片段")
    p.add_argument("--brief", type=Path, help="保存新的研究交接单 Markdown 文件")

    p = command("observe", "按已保存的规则读数，或明确记录对原文的解释")
    p.add_argument("experiment", help="计划中的实验 ID")
    p.add_argument("--outcome", help="定性判断对应的结果 ID")
    p.add_argument("--source", help="研究目录内的相对路径")
    p.add_argument("--quote", help="唯一出现的原文片段")
    p.add_argument(
        "--run", dest="run_id", help="绑定当前方案成功运行的编号，要求 read.path 为 @run"
    )
    p.add_argument("--because", help="解释原文或修正旧记录的理由")

    p = command("conclude", "记录有适用边界和重开条件的阶段判断")
    p.add_argument("statement")
    p.add_argument("--limit", required=True, help="不能外推到哪里")
    p.add_argument("--reopen", required=True, help="什么观察值得重新考虑")


def ask(args) -> dict:
    question = label(args.question, "question", 2000)
    query = label(args.query or question, "query", 2000)
    if not 1 <= args.limit <= 20:
        raise ValueError("limit 应在 1 到 20 之间")
    result = {
        "question": question,
        "open": [
            "要做哪一个决定？先界定适用对象和最强现有对照。",
            "前人已经回答了哪部分？回到原文，标出与当前设想不同的条件。",
            "给出最强竞争解释。什么结果会让你撤回偏好的解释？",
            "先找现成证据。为不同解释写下互相冲突的预测，再选择实验。",
        ],
    }
    if args.library:
        from .literature import reading_list

        result["library"] = reading_list(args.library, query, args.limit)
    if args.memory:
        result["prior"] = inquiry.relevant(args.memory, query, args.limit)
    if args.context:
        from .context import leads

        result["context"] = leads(args.context, args.metric)
    design = None
    if args.template:
        from .templates import matched_plan

        design = matched_plan(question, args.template)
        result["suggestion"] = design
        result["design"] = decide(design, {})
    if args.save_to:
        inquiry.start(args.save_to, question, design)
        result["draft"] = str(args.save_to / "plan.json")
    return result


def render_ask(result):
    lines = [result["question"]]
    for lead in result.get("context", []):
        lines += [f"{lead['source']}  ·  {lead['summary']}", "  " + lead["challenge"]]
        if lead.get("opposite_branches"):
            row = lead["opposite_branches"][0]
            lines.append(f"  {row['parent']} → {row['below']} / {row['above']}")
        for edge in lead.get("relations", [])[:3]:
            lines.append(f"  {edge['from']} {edge['relation']} {edge['to']}")
        for note in lead.get("disagreements", [])[:3]:
            lines.append(f"  第 {note['previous']['line']} 行与第 {note['candidate']['line']} 行")
    if "library" in result:
        r = result["library"]
        lines.append(
            f"从 {r['papers']} 篇本地材料找到 {len(r['matches'])} 条阅读线索，需核对原文。"
        )
        lines.extend(f"  {v['title']}  ·  {v['location']}" for v in r["matches"])
    if "prior" in result:
        lines.append(f"相关研究 {len(result['prior'])} 项，应用前先核对范围。")
        for item in result["prior"]:
            lines.append(f"  {item['study']}  {item['question']}")
            if note := item["conclusion"]:
                lines += [
                    "  " + note["statement"],
                    "  范围  " + note["limit"],
                    "  重新考虑  " + note["reopen"],
                ]
            elif item["suspended"]:
                lines.append("  依据待复核  " + ", ".join(item["suspended"]))
    lines += ["", *result["open"]]
    if "suggestion" in result:
        plan = result["suggestion"]
        lines += ["", "供修改的设计，尚未执行", plan["decision"], plan["scope"]]
        for key, test in plan["experiments"].items():
            lines.append(f"  {key}  {test['action']}")
        lines.append("优先检查  " + result["design"]["next"])
    if "draft" in result:
        lines.append("已保留问题。由宿主 Agent 和研究者补全草稿  " + result["draft"])
    return "\n".join(lines)


def scenario(view: dict, name: str, outcome: str) -> dict:
    """Preview a measurement or its correction. Never retain dependent observations."""
    available = {r["id"] for r in view["ranking"]} | view["facts"].keys()
    test = view["plan"]["experiments"].get(name)
    if view["suspended"] or name not in available or outcome not in test["outcomes"]:
        raise ValueError("请先复核失效证据，并选择已就绪或已观察的实验及有效的结果 ID")
    active = {k: v["outcome"] for k, v in view["facts"].items()}
    old = active.get(name)
    if old == outcome:
        raise ValueError("这已经是实测分档，请选择不同的结果 ID")
    withdrawn = inquiry.descendants(view["plan"], name, active)
    for key in withdrawn:
        active.pop(key)
    result = decide(view["plan"], {**active, name: outcome})
    fact = view["facts"].get(name, {})
    if "paired" in fact:
        from .paired import score_shift

        result["sensitivity"] = score_shift(test["read"], fact, outcome)
    if view.get("panel", {}).get("state") == "revealed":
        row = view["panel"]["checks"][name]
        result["would_challenge"] = row["would_challenge"][outcome]
        result["abstain"] = row["abstain"]
        result["panel_state"] = panel.verdict(row, outcome)
    return {
        "hypothetical": True,
        "experiment": name,
        "replaces": old,
        "withdrawn": withdrawn,
        "outcome": outcome,
        "meaning": test["outcomes"][outcome],
        "before": view["live"],
        "gate_before": view["gate"],
        **result,
    }


def render_scenario(r):
    old = f"{r['replaces']} → " if r["replaces"] else ""
    lines = [f"仅预演，不写入证据  {r['experiment']} = {old}{r['outcome']}  ·  {r['meaning']}"]
    if shift := r.get("sensitivity"):
        lines.append(
            f"固定 {shift['n']} 条配对，净差从 {shift['net']:+d} 到 {shift['target_net']:+d}，"
            f"至少相差 {shift['min_score_edits']} 个 0/1 评分单元。"
        )
    if r["withdrawn"]:
        lines.append("暂时移除依赖旧读数的观察  " + ", ".join(r["withdrawn"]))
    lines.append(
        "相容解释  " + (", ".join(r["before"]) or "无") + " → " + (", ".join(r["live"]) or "无")
    )
    if "panel_state" in r:
        lines.append("若发生该结果  " + panel.PREVIEW[r["panel_state"]])
        if r["would_challenge"]:
            lines.append("将遇到反例的评审  " + ", ".join(r["would_challenge"]))
    if r.get("gate"):
        lines.append("若结果如此  " + r["gate"]["action"])
    lines.append("下一步  " + (r["next"] or r["notice"]))
    return "\n".join(lines)


def render_diff(info: dict) -> str:
    lines = [f"草稿与已锁定方案 {info['protocol'][:10]}（第 {info['protocol_number']} 条）的差异"]
    if not info["changed"]:
        lines.append("无改动。")
        return "\n".join(lines)
    if info["fields"]:
        lines.append("顶层字段变更  " + ", ".join(info["fields"]))
    for key, title in (("hypotheses", "解释"), ("experiments", "实验")):
        block = info[key]
        for action, label_text in (("added", "新增"), ("removed", "移除"), ("changed", "修改")):
            if block[action]:
                lines.append(f"{label_text}{title}  " + ", ".join(block[action]))
    lines.append('确认后使用 plan <目录> --lock --because "修订理由" 写入新版本。')
    return "\n".join(lines)


def render(view: dict) -> str:
    plan = view["plan"]
    lines = [
        plan["question"],
        "要做的决定  " + plan["decision"],
        ("锁定时的范围  " if view["locked"] else "范围  ") + plan["scope"],
        "来源  " + plan["origin"],
    ]
    if not view["locked"]:
        lines.append("草稿。未读取实验结果，尚未固定预测。")
    else:
        lines.append(f"方案 {view['protocol'][:10]}  ·  历史 {len(view['timeline'])} 条")
    if view["draft_changed"]:
        lines.append("草稿与历史不同。以下使用已保存的方案。")
    if view["gate"]:
        lines.append("按预定门槛  " + view["gate"]["action"])
    if view["conclusion"]:
        note = view["conclusion"]
        lines += [
            "",
            "阶段判断  " + note["statement"],
            "限制  " + note["limit"],
            "重新考虑  " + note["reopen"],
        ]
    if view["facts"]:
        lines += ["", "证据"]
    for key, fact in view["facts"].items():
        path = fact["source"]["path"]
        location = f"{path}#L{fact['line']}"
        method = "原文解读" if fact["method"] == "interpretation" else "按规则读数"
        if key in view["suspended"]:
            extra = f"  {fact['value']} → {fact['current']}" if "current" in fact else ""
            lines.append(f"  {key}  暂停引用  {fact['state']}  {location}{extra}")
            if fact.get("reason"):
                lines.append("    " + fact["reason"])
            continue
        value = fact["value"]
        outcome = plan["experiments"][key]["outcomes"][fact["outcome"]]
        lines.append(f"  {key}  {outcome}  ·  {method} {value}  ·  {location}")
        if run := fact.get("run"):
            lines.append(f"    运行收据  {run['receipt']}  ·  {run['receipt_sha256'][:12]}")
        if pairs := fact.get("paired"):
            extra_stat = ""
            if "net_pp" in pairs and "mcnemar_p" in pairs:
                extra_stat = (
                    f"（净 {pairs['net_pp']:+.2f} pp，精确 McNemar p = {pairs['mcnemar_p']:.4g}）"
                )
            lines.append(
                f"    {pairs['n']} 项配对，新增 {pairs['gains']}，丢失 {pairs['losses']}{extra_stat}"
            )
        if fact["method"] == "interpretation":
            lines.append("    " + fact["why"])
    lines += ["", "哪些解释仍与观察相容"]
    for h, desc in plan["hypotheses"].items():
        reason = view["challenged"].get(h)
        state = "遇到反例 " + ", ".join(reason) if reason else "保留"
        lines.append(f"  {h}  {desc}  ·  {state}")
    if "panel" in view:
        lines += ["", *panel.describe(view["panel"])]
    lines += ["", view["notice"]]
    if view["identical_predictions"]:
        pairs = [" / ".join(pair) for pair in view["identical_predictions"][:5]]
        lines.append("后续预测完全相同，现有设计无法区分  " + "，".join(pairs))
    if view["next"]:
        choice = view["ranking"][0]
        lines += [f"下一步  {choice['id']}  ·  {MODE_NAMES[choice['mode']]}", choice["action"]]
        if choice["guaranteed"]:
            lines.append(
                f"在已列的结果中，至少排除 {choice['guaranteed']} 种解释，"
                f"能区分 {len(choice['separates'])} 对解释。"
            )
        elif choice["required"]:
            lines.append("这是原方案要求的复核。")
        elif choice["exclusive_fraction"]:
            lines.append("部分结果可以区分解释，落在预测交集时仍需保留分歧。")
        elif choice["possible"]:
            lines.append("这项检查可能挑战全部现存解释，无法在它们之间做选择。")
        else:
            lines.append("这是解锁后续关键实验的前置检查。")
        for key, b in choice["branches"].items():
            remain = ", ".join(b["retain"]) or "无，需检查遗漏解释"
            lines.append(f"  {key}  {b['meaning']} → 保留 {remain}")
        others = [v["id"] for v in view["ranking"][1:]]
        if others:
            lines.append("其他已就绪对照  " + ", ".join(others))
    if view["deferred"]:
        lines.append("有前置条件  " + ", ".join(x["id"] for x in view["deferred"]))
    if view["skipped"]:
        lines.append("未满足进入条件，无需执行  " + ", ".join(view["skipped"]))
    return "\n".join(lines)


def write_brief(view: dict, target: Path, folder: Path | None = None):
    if target.suffix.lower() != ".md":
        raise ValueError("交接单应为新的 Markdown 文件")
    out = target.parent.resolve() / target.name
    base = folder.resolve() if folder is not None else None
    plan = view["plan"]
    lines = ["# " + escape(plan["question"]), ""]
    status = (
        f"方案 `{view['protocol'][:10]}` · 历史 {len(view['timeline'])} 条"
        if view["locked"]
        else "草稿（尚未固定预测）"
    )
    lines += [
        f"> **{status}** — {escape(view['notice'])}",
        "",
        "| 项目 | 内容 |",
        "|---|---|",
        f"| 要做的决定 | {escape(plan['decision'])} |",
        f"| 适用范围 | {escape(plan['scope'])} |",
        f"| 来源说明 | {escape(plan['origin'])} |",
        "",
    ]
    if view["draft_changed"]:
        lines += ["**注意**：当前 `plan.json` 草稿与已锁定方案不同，以下基于已锁定方案。", ""]
    if view["gate"]:
        lines += [f"**按预定门槛**：{escape(view['gate']['action'])}", ""]
    if view["conclusion"]:
        note = view["conclusion"]
        lines += [
            "## 阶段判断",
            "",
            escape(note["statement"]),
            "",
            f"- **适用限制**：{escape(note['limit'])}",
            f"- **重新考虑**：{escape(note['reopen'])}",
            "",
        ]
    if view["facts"]:
        lines += [
            "## 证据",
            "",
            "| 实验 | 结果 | 读数 / 状态 | 来源位置 |",
            "|---|---|---|---|",
        ]
        for key, fact in view["facts"].items():
            rel_path = fact["source"]["path"]
            line_no = fact.get("line")
            loc_label = f"{rel_path} · 第 {line_no} 行" if line_no else rel_path
            if base is not None:
                try:
                    loc = _link(local_file(base, rel_path), out, loc_label, line_no)
                except ValueError:
                    loc = escape(loc_label)
            else:
                loc = escape(loc_label)
            if key in view["suspended"]:
                extra = f" ({fact['value']} → {fact['current']})" if "current" in fact else ""
                lines.append(
                    f"| `{escape(key)}` | 暂停引用 | {escape(fact['state'] + extra)} | {loc} |"
                )
            else:
                outcome = plan["experiments"][key]["outcomes"][fact["outcome"]]
                method = "原文解读" if fact["method"] == "interpretation" else "按规则"
                val = f"{method} `{str(fact['value']).replace('`', '').replace('|', '/')}`"
                if pairs := fact.get("paired"):
                    val += f"（n={pairs['n']}, +{pairs['gains']}/−{pairs['losses']}）"
                lines.append(f"| `{escape(key)}` | {escape(outcome)} | {val} | {loc} |")
        lines.append("")
    lines += ["## 候选解释", "", "| ID | 解释 | 当前状态 |", "|---|---|---|"]
    for h, desc in plan["hypotheses"].items():
        reason = view["challenged"].get(h)
        state = "遇到反例：" + ", ".join(reason) if reason else "保留"
        lines.append(f"| `{escape(h)}` | {escape(desc)} | {escape(state)} |")
    lines.append("")
    if view["identical_predictions"]:
        pairs_text = "，".join(" / ".join(pair) for pair in view["identical_predictions"][:5])
        lines += [f"**不可区分**：以下解释后续预测完全相同 — {escape(pairs_text)}", ""]
    if view["next"]:
        choice = view["ranking"][0]
        lines += [
            f"## 下一步：`{escape(choice['id'])}`（{MODE_NAMES[choice['mode']]}）",
            "",
            escape(choice["action"]),
            "",
        ]
        for key, b in choice["branches"].items():
            remain = ", ".join(b["retain"]) or "无，需检查遗漏解释"
            lines.append(f"- `{escape(key)}`：{escape(b['meaning'])} → 保留 {escape(remain)}")
        lines.append("")
    if "panel" in view:
        lines += ["## 独立评审", ""]
        lines += ["- " + escape(line) for line in panel.describe(view["panel"])]
        lines.append("")
    if plan.get("prior_work"):
        lines += ["## 已读材料", ""]
        for ref in plan["prior_work"]:
            lines += [
                f"- **{escape(ref['source'])}**：{escape(ref['finding'])}（仍缺：{escape(ref['gap'])}）"
            ]
        lines.append("")
    lines += [
        "## 判断如何修订",
        "",
        "历史快照仅供追溯，当前可用的依据见上方。",
        "",
        "| # | 类型 | 摘要 | 说明 |",
        "|---:|---|---|---|",
    ]
    for event in view["timeline"]:
        if event["type"] == "observation":
            detail = (
                f"`{event['experiment']}` → `{event['outcome']}`，"
                f"保留 {', '.join(event['after']) or '无'}"
            )
        elif event["type"] == "plan":
            detail = escape(event["question"])
        elif event["type"] == "panel":
            detail = escape(" × ".join(event["reviewers"]))
        elif event["type"] == "commit":
            detail = escape(event["reviewer"] + "  " + event["digest"][:12])
        elif event["type"] == "reveal":
            detail = "校验全部预测并同时揭示"
        elif event["type"] == "run":
            detail = escape(f"{event['experiment']} · {event['run_id']} · {event['status']}")
        elif event["type"] == "close_panel":
            detail = "结束未完成的评审"
        else:
            detail = escape(event["statement"])
        lines.append(
            f"| {event['number']} | `{event['type']}` | {detail} | {escape(event.get('why', ''))} |"
        )
    with out.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write("\n".join(lines) + "\n")


def dispatch_research(args) -> int:
    cmd = args.command
    if cmd == "demo":
        from .research_demo import demo, panel_demo, paper_demo, report

        if args.case == "paper":
            result = paper_demo(args.save_to)
            facts = result["facts"]
            lines = [
                "从已归档的公开证据重新生成并核对初稿。本次未运行实验或联系模型。",
                result["plan"]["question"],
                result["conclusion"]["statement"],
                (
                    f"完整摘要 {facts['full']['value']:+d}，截短摘要 {facts['truncated']['value']:+d}，"
                    f"两种净变化相差 {facts['contrast']['value']:+d}。初稿与证据一致。"
                ),
            ]
            if args.save_to:
                lines.append(f"查看初稿  {args.save_to / result['manuscript']}")
                lines.append(
                    f'复核命令  labpilot paper "{args.save_to / "study"}" --check "{args.save_to / "manuscript"}"'
                )
            else:
                lines.append("使用 --save-to 新目录 保留可点击的稿件和研究记录。")
            print(
                json.dumps(result, ensure_ascii=False, indent=2) if args.json else "\n".join(lines)
            )
            return 0

        if args.case == "panel":
            result = panel_demo(args.save_to)
            text = "\n".join(
                [
                    "Codex × Gemini  ·  离线回放已归档的真实评审，本次没有调用模型",
                    result["plan"]["question"],
                    *panel.describe(result["panel"]),
                    result["conclusion"]["statement"],
                    "",
                    "如果重复标题的效果足以触发复查，哪些判断也要重开？",
                    render_scenario(scenario(result, "boost", "gain")),
                ]
            )
        else:
            result = demo(args.save_to)
            text = report(result)
        if args.save_to:
            write_brief(result, args.save_to / "brief.md", args.save_to.resolve())
            text += f'\n已保留研究档案。下次可用 labpilot next "{args.save_to}"'
    elif cmd == "ask":
        result = ask(args)
        text = render_ask(result)
    elif cmd == "pair":
        from .paired import audit, render_audit

        result = audit(args.table, args.candidate, args.reference, args.expected, args.margin_pp)
        text = render_audit(result)
    elif cmd == "panel":
        if args.close is not None:
            if args.worker or args.wait is not None:
                raise ValueError("--close 不能与 --worker 或 --wait 同用")
            result = inquiry.close_panel(args.folder, args.close)
        elif args.worker:
            from .reviewers import run_workers
            from .workflow_view import named_values

            if args.wait is not None or args.collect:
                raise ValueError("--worker 自动收取答复，不能和 --wait 或 --collect 同用")
            result = run_workers(args.folder, named_values(args.worker), args.queue, args.timeout)
        elif args.wait is not None:
            if not args.collect or not 1 <= args.wait <= 3600:
                raise ValueError("--wait 需要 --collect 和 1 至 3600 秒的等待时间")
            result = inquiry.await_panel(args.folder, args.wait)
        else:
            result = inquiry.review_panel(args.folder, args.queue, collect=args.collect)
        text = "\n".join(panel.describe(result, details=True))
        for key, info in result.get("workers", {}).items():
            text += f"\n{key}  {info['status']}  {info.get('diagnostic', '')}"
    else:
        folder = args.folder.resolve(strict=True)
        if cmd == "plan":
            if args.diff:
                if args.lock or args.blind or args.because:
                    raise ValueError("--diff 请单独使用")
                info = inquiry.diff_plan(folder)
                print(
                    json.dumps(info, ensure_ascii=False, allow_nan=False, indent=2)
                    if args.json
                    else render_diff(info)
                )
                return 0
            if args.blind and (args.lock or args.because):
                raise ValueError("审阅草稿与固定方案请分开执行")
            if args.lock:
                inquiry.lock(folder, args.because)
            elif args.because:
                raise ValueError("--because 需要 --lock")
        elif cmd == "observe":
            inquiry.observe(
                folder,
                args.experiment,
                outcome=args.outcome,
                source=args.source,
                quote=args.quote,
                why=args.because,
                run_id=args.run_id,
            )
        elif cmd == "conclude":
            inquiry.conclude(folder, args.statement, args.limit, args.reopen)
        result = inquiry.snapshot(folder, draft=cmd == "plan" and not args.lock)
        text = render(result)
        if cmd == "plan" and args.blind:
            from .templates import write_review_request

            write_review_request(result["plan"], args.blind)
        if cmd == "next":
            if (args.preview or args.project) and not args.connect:
                raise ValueError("--preview 或 --project 需要 --connect")
            if (args.mcp or args.connect) and (args.brief or args.json):
                raise ValueError("请把 MCP 连接和本地导出分开")
            if args.connect:
                from .install import _configure

                print(
                    _configure(
                        args.project or folder,
                        args.connect,
                        "labpilot_inquiry",
                        ["next", folder.as_posix(), "--mcp"],
                        args.preview,
                    )
                )
                return 0
            if args.mcp:
                from .server import serve_inquiry

                serve_inquiry(folder, result["protocol"])
                return 0
            if args.scenario:
                if args.brief:
                    raise ValueError("预演结果不可写为正式交接单")
                name, _, outcome = args.scenario.partition("=")
                result = scenario(result, name, outcome)
                text = render_scenario(result)
            if args.brief:
                write_brief(result, args.brief, folder)
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) if args.json else text)
    failed = any(r["status"] != "success" for r in result.get("workers", {}).values())
    return 2 if failed or result.get("suspended") else 0
