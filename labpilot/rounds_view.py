"""CLI and linked research notes for multi-round evidence."""

from __future__ import annotations

import json
from pathlib import Path

from .brief import _link, escape
from .rounds_study import (
    StudyReport,
    archive,
    coverage_note,
    main_findings,
    public_study,
    single,
    transfer_finding,
)
from .study import parse_json


def add_command(sub) -> None:
    p = sub.add_parser("rounds", help="对照多轮决策的纠正、改错与提前停止，保留重复题")
    p.add_argument("csv", type=Path, help="每场一行，包含初答和三轮正误及第二轮一致状态")
    p.add_argument("--expected", type=int, help="计划场数，缺失时保留最坏和最好情形")
    p.add_argument("--save-to", type=Path, help="在新目录保存报告、引用和只读 MCP 可用的快照")
    p.add_argument("--json", action="store_true")


def _ci(row: dict) -> str:
    iv = row["uncertainty"]["ci95_pp"]
    if iv is None:
        return "题簇不足或无变异，未估区间"
    return f"[{iv[0]:+.2f}, {iv[1]:+.2f}]"


def _uncertainty(row: dict) -> str:
    if not row["uncertainty"]["ci95_pp"]:
        return "题簇不足或无变异，不估计区间。"
    return f"按题号聚类的近似 95% 区间为 {_ci(row)} 个百分点。"


def _annotations(study: StudyReport) -> list[str]:
    example = study.result.get("example_draft")
    if not example:
        return []
    count, scope = example["count"], example["no_group_loss"]
    losses = "、".join(f"{group} 少答对 {-net} 场" for group, net in scope["declines"].items())
    effect = "撤回“每个模型都没有少答对”。" + losses if losses else "现有分组未见答对数下降"
    planned = study.result["panels"]["gsm8k"]["coverage"]["expected"]
    return [
        "练习稿批注 · 两处预先指定的检查",
        f"  draft.md#L{count['line']}  写了 {count['written']} 场。计划 {planned} 场，实际 {count['logged']} 场（receipt.json#L{count['receipt_line']}）。",
        f"  draft.md#L{scope['line']}  {effect}。",
        "",
    ]


def overview(study: StudyReport) -> str:
    result = study.result
    primary = study.main
    third = primary["rounds"]["r2_r3"]
    policy = primary["policy"]
    first, second = main_findings(primary)
    panel = next(iter(study.panels.values()))
    lines = [
        *_annotations(study),
        result["question"],
        *([coverage_note(primary)] if coverage_note(primary) else []),
        "",
        first,
        _uncertainty(third),
        "",
        second,
        f"提前停止的分差为 {policy['gap_pp']:+.2f} 个百分点。{_uncertainty(policy)}",
    ]
    for key, label in (("missed_correction", "错失纠正"), ("avoided_error", "避免改错")):
        item = primary["examples"]["policy"].get(key)
        if item:
            lines.append(
                f"  {label} · {item['group']} · {item['id']} · {panel.path.name}#L{item['line']}"
            )
    if "transfer" in result:
        lines += ["", transfer_finding(result["transfer"])]
        for name in ("qwen32", "gsm8k"):
            m = result["panels"][name]
            lines.append(
                f"  {name} · {m['coverage']['n']}/{m['coverage']['expected']} 场"
                f" · 可跳过 {m['policy']['skipped']} 次第三轮 · 净变化 {m['policy']['net']:+d} 场"
            )
        lines.append("Qwen3-32B 与主实验题号重叠。离线回放不能推出真实费用降幅或无损保证。")
    else:
        lines.append("跳过轮次的比例无法直接换算为费用或延迟降幅。")
    return "\n".join(lines)


def _group_table(data: dict) -> list[str]:
    lines = [
        "| 分组 | 场数 | 第三轮纠正 | 第三轮改错 | 第三轮净变化 | 可跳过 | 早停净变化 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for group, g in data["groups"].items():
        x, p = g["rounds"]["r2_r3"], g["policy"]
        lines.append(
            f"| {escape(group)} | {x['n']:,} | {x['gains']} | {x['losses']} | {x['net']:+} | {p['skipped']:,} | {p['net']:+} |"
        )
    return lines


def _examples(study: StudyReport, target: Path) -> list[str]:
    panel = next(iter(study.panels.values()))
    examples = study.main["examples"]
    lines = []
    raw = None
    if study.example:
        raw = parse_json((study.example / "data" / "receipt.json").read_text(encoding="utf-8"))
    for direction, key in (
        ("避免改错", "avoided_error"),
        ("错失纠正", "missed_correction"),
        ("同题异向", "opposite"),
    ):
        rows = examples[key] if key == "opposite" else [examples["policy"].get(key)]
        for r in rows:
            if not r:
                continue
            title = f"{r['group']} · {r['id']}"
            link = _link(panel.path, target, title, r["line"])
            states = " → ".join("对" if v else "错" for v in r["scores"])
            if raw:
                fn = raw["panels"]["mmlu-pro"]["groups"][r["group"]]["file"]
                link += (
                    f" · [原始 L{r['trial']}]({raw['dataset']}/blob/{raw['revision']}/"
                    f"abc_exp/results/{fn}#L{r['trial']})"
                )
            lines.append(f"| {direction} | {link} | {states} |")
    if not lines:
        return []
    return [
        "## 证据回查",
        "",
        (
            "早停反例优先从正确数下降且两种变化都出现的首个分组中取，分组按名称排序。"
            "若无这样的组，使用全部记录。每种变化取输入顺序中的第一场。同题异向取题号字典序最小的一对。"
        ),
        "",
        "| 现象 | 讨论记录 | 初答 → 第一轮 → 第二轮 → 第三轮 |",
        "|---|---|---|",
        *lines,
        "",
    ]


def render_markdown(study: StudyReport, target: Path) -> str:
    d = study.main
    first, second = main_findings(d)
    policy = d["policy"]
    cov = d["coverage"]
    result = study.result
    lines = ["# " + escape(result["question"]), ""]
    if note := coverage_note(d):
        lines += ["> " + note, ""]
    lines += ["**" + escape(second) + "**", ""]
    if study.example:
        lines += [
            escape(transfer_finding(result["transfer"])),
            "",
            " · ".join(
                [
                    _link(study.example / "protocol.json", target, "分析约定"),
                    _link(study.example / "data" / "receipt.json", target, "复算凭据"),
                    f"[上游版本]({result['upstream']['dataset']}/tree/{result['upstream']['revision']})",
                ]
            ),
            "",
        ]
    lines += [
        "## 主分析",
        "",
        (
            f"共 {cov['n']:,} 场、{cov['questions']:,} 个题号、{cov['groups']} 个分组。"
            f"{cov['repeated_pairs']} 个组内题号有重复，保留额外的 {cov['extra_trials']} 场。"
        ),
        "",
        "每轮以同一场的上一轮为参照。纠正表示由错到对，改错表示由对到错。每场等权，分差与区间均为百分点。",
        "",
        "| 比较 | 纠正 | 改错 | 净变化 | 正确率差 | 近似 95% 区间 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for k, title in (
        ("r0_r1", "初答 → 第一轮"),
        ("r1_r2", "第一轮 → 第二轮"),
        ("r2_r3", "第二轮 → 第三轮"),
        ("r0_r3", "初答 → 第三轮"),
    ):
        r = d["rounds"][k]
        lines.append(
            f"| {title} | {r['gains']} | {r['losses']} | {r['net']:+} | {r['gap_pp']:+.2f} | {_ci(r)} |"
        )
    lines += [
        "",
        escape(first),
        "",
        *_group_table(d),
        "",
        "第三轮净变化以第二轮为基准。早停净变化则以始终采用第三轮为基准。",
        "",
    ]
    third = d["rounds"]["r2_r3"]
    lines += [
        "### 换一种汇总方式",
        "",
        (
            f"以第三轮减第二轮为例，按场等权为 {third['gap_pp']:+.2f}，"
            f"按题号等权为 {third['by_question_pp']:+.2f}，按组等权为 {d['group_equal_pp']:+.2f}。"
        ),
    ]
    if d["common_r2_r3"]:
        common = d["common_r2_r3"]
        lines.append(
            f"只保留各组共有的 {cov['common_questions']} 个题号，{common['n']:,} 场的分差为 {common['gap_pp']:+.2f}。{_uncertainty(common)}"
        )
    random = d["matched_random"]
    lines += [
        "",
        "## 提前停止回放",
        "",
        "只在第二轮三票完整且相同时采用第二轮答案，否则采用第三轮答案。决定是否停止时不读取正确标签。",
        "",
        "| 第二轮状态 | 场数 | 第三轮纠正 | 第三轮改错 | 继续讨论净变化 | 策略 |",
        "|---|---:|---:|---:|---:|---|",
    ]
    states = {"unanimous": "三票一致", "split": "二比一", "tie": "三票不同", "incomplete": "缺票"}
    for state, r in d["r2_states"].items():
        action = "停止" if state == "unanimous" else "继续"
        lines.append(
            f"| {states[state]} | {r['n']:,} | {r['gains']} | {r['losses']} | {r['net']:+} | {action} |"
        )
    lines += [
        "",
        (
            f"始终取第三轮答对 {policy['before_correct']:,} 场，提前停止规则答对 {policy['after_correct']:,} 场。"
            f"正确率差 {policy['gap_pp']:+.2f} 个百分点。{_uncertainty(policy)}"
        ),
        "",
        (
            f"**事后补充的随机对照**　在每组随机跳过相同场数，期望避免 {random['avoided_errors']:.2f} 次改错，"
            f"错失 {random['missed_corrections']:.2f} 次纠正，预计净变化 {random['expected_net']:+.2f} 场。各项用未舍入的数值计算。这里按每组跳过比例乘以相应的变化次数，再跨组求和。"
            "它只匹配轮次，不保证实际推理耗时或 token 相同。"
        ),
        "",
    ]
    if cov["missing"]:
        bounds = cov["completion_bounds_pp"]["policy"]
        lines += [
            f"计划缺 {cov['missing']} 场，补齐后早停分差可能落在 [{bounds[0]:+.3f}, {bounds[1]:+.3f}] 个百分点。",
            "",
        ]
    if study.example:
        transfer = result["transfer"]
        lines += [
            "## 固定规则后的迁移复核",
            "",
            "以下分组在记录规则后才逐场回放。不同任务分别报告。缺失记录未补零。",
            "",
            "| 数据 | 组别 | 覆盖 | 可跳过的第三轮 | 避免改错 | 错失纠正 | 净变化 |",
            "|---|---|---:|---:|---:|---:|---:|",
        ]
        for g in transfer["groups"]:
            p = result["panels"][g["panel"]]["groups"][g["group"]]["policy"]
            task = "MMLU-Pro" if g["panel"] == "qwen32" else "GSM8K"
            lines.append(
                f"| {task} | {escape(g['group'])} | {g['n']}/{g['expected']} | {g['skipped']} | {p['avoided_errors']} | {p['missed_corrections']} | {g['net']:+} |"
            )
        lines += [
            "",
            f"Qwen3-32B 有 {transfer['groups'][0]['overlap_with_discovery']} 个题号与主实验重叠。仅观察同题迁移，无法排除其他设置的差异。",
        ]
        for g in transfer["groups"]:
            if g["missing"]:
                missing = ", ".join(g["absent_vs_union"])
                lo, hi = g["completion_bounds_pp"]
                lines += [
                    "",
                    (
                        f"{escape(g['group'])} 相较同任务题号并集缺少 {escape(missing)}。"
                        f"即使已观测的正误全部一致，补齐后该组分差仍可能在 [{lo:+.3f}, {hi:+.3f}] 个百分点之间。"
                    ),
                ]
        lines += [
            "",
            "无题间变异时不展示零宽区间。迁移数据缺少足够分歧，不能据此声称规则普遍无损。",
            "",
        ]
    lines += _examples(study, target)
    lines += [
        "## 结论边界与下一步",
        "",
        (
            "区间对相同题号的全部记录整簇删除，采用 jackknife 标准误和正态近似。"
            "区间只描述题目抽样的不确定性，无法覆盖模型、提示词或训练随机性。"
        ),
        "",
        "提前停止比较的是日志中已有的轮次。若打算上线，先核对缺失记录，再用未见题、相同初稿和阶段种子，记录真实延迟、token 和逐题回退。",
        "",
    ]
    if study.example:
        ref = result["upstream"]
        lines += [
            "---",
            "",
            (
                f"主分析是事后探索。复算记录显示，原始投票与上游逐场表对齐 {ref['trace_rows']:,} 场，"
                f"另核对 {ref['matched_cells']} 个汇总字段。两份表来自相同日志。"
            ),
            "",
            (
                "基于 Xin Li、Mengbing Liu、Chau Yuen 的 [DebateLedger](https://huggingface.co/datasets/XINLI1997/DebateLedger) 开放记录，"
                "处理包括计票、轨迹归一、分组和离线回放。[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。"
            ),
            "",
        ]
    return "\n".join(lines)


def dispatch_rounds(args) -> int:
    study = public_study() if args.command == "demo" else single(args.csv, args.expected)
    if args.save_to:
        archive(study, args.save_to)
        dest = (args.save_to / "review.md").resolve()
        with dest.open("x", encoding="utf-8", newline="\n") as f:
            f.write(render_markdown(study, dest))
    if args.json:
        print(json.dumps(study.result, ensure_ascii=False, indent=2, allow_nan=False))
    else:
        print(overview(study))
        if args.save_to:
            print(f"已生成 {dest}。同目录的 desk.json 可供 MCP 使用，本机路径保留在 roots.json。")
    return 0
