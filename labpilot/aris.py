"""Export an explicit saved revision through the user's trusted ARIS checkout."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from .render import _headline
from .study import fingerprint, label, local_file, parse_json


def feedback(wiki: Path, study_id: str, revision: str) -> dict:
    """Read the bound ARIS claim, checking its full receipt before using a review."""
    root = wiki.resolve(strict=True)
    slug = f"labpilot-{study_id}-{revision[:12]}"
    node = f"claim:{slug}"
    name = f"claims/{slug}.md"
    page = local_file(root, name).read_text(encoding="utf-8-sig")
    if not page.startswith("---\n") or "\n---\n" not in page[4:]:
        raise ValueError("ARIS 结论页缺少预期的页头")
    lines = page[4:].split("\n---\n", 1)[0].splitlines()

    def header(key):
        matches = [line.partition(":")[2].strip() for line in lines if line.startswith(key + ":")]
        if len(matches) != 1:
            raise ValueError(f"ARIS 页头缺少唯一的 {key}")
        return matches[0].strip("\"'")

    if header("node_id") != node or header("provenance") != f"labpilot:{study_id}@{revision}":
        raise ValueError("ARIS 记录来源与所选修订不符")
    status = label(header("status"), "claim.status")
    alerts = []
    found_support = False
    graph = local_file(root, "graph/edges.jsonl")
    with graph.open(encoding="utf-8-sig") as stream:
        for number, text in enumerate(stream, 1):
            if not text.strip():
                continue
            edge = parse_json(text)
            if not isinstance(edge, dict):
                raise TypeError("ARIS 证据边格式异常")
            kind = edge.get("type")
            source, dest = edge.get("from"), edge.get("to")
            if kind == "supports" and dest == node and source == f"exp:{slug}":
                found_support = True
            if (
                dest == node and kind in ("refutes", "invalidates", "supersedes", "contradicts")
            ) or (source == node and kind == "contradicts"):
                alerts.append(
                    {
                        "from": label(source, "from"),
                        "to": label(dest, "to"),
                        "type": kind,
                        "line": number,
                    }
                )
    return {
        "page": name,
        "status": status,
        "node": node,
        "support_edge": found_support,
        "alerts": alerts[:8],
        "alert_count": len(alerts),
        "needs_review": (
            status not in {"verified", "drafted"} or bool(alerts) or not found_support
        ),
    }


def export(record: dict, aris_root: Path, wiki: Path) -> str:
    tool = aris_root.resolve(strict=True) / "tools" / "research_wiki.py"
    if not tool.is_file():
        raise ValueError("在 --aris-root 下找不到 tools/research_wiki.py")
    root = wiki.resolve()
    if root.exists() and any(root.iterdir()) and not (root / "graph" / "edges.jsonl").is_file():
        raise ValueError("--wiki 应为空目录、新路径或已初始化的 ARIS Wiki")
    evidence = record["evidence"]
    spec = evidence["spec"]
    assessment = record["assessment"]
    revision = fingerprint(record)
    slug = f"labpilot-{spec['id']}-{revision[:12]}"
    receipt = f"labpilot:{spec['id']}@{revision}"
    statement = _headline(assessment)
    scope = (
        f"{spec['scope']}  A 为 {spec['runs'][0]['name']}，B 为 {spec['runs'][1]['name']}。"
        "这里只记录可见二元分数或其区间。未验证因果机制。"
    )
    sources = "\n".join(
        f"- {run['path']} · SHA-256 {data['sha256']}"
        for run, data in zip(spec["runs"], evidence["runs"])
    )
    reasoning = "\n".join(
        [
            f"研究问题  {spec['question']}",
            f"未证实的解释  {spec.get('hypothesis', '未提出')}",
            f"备选解释  {spec.get('alternative', '未提出')}",
            f"反证条件  {spec.get('falsifier', '未指定')}",
            f"记录理由  {record['reason']}",
        ]
    )
    verdict = {"supported": "yes", "not_met": "no", "undecided": "partial"}[assessment["status"]]

    def run(command: str, **kwargs: str) -> None:
        params = [f"--{key}={value}" for key, value in kwargs.items()]
        try:
            completed = subprocess.run(
                [sys.executable, "-I", "-B", "-X", "utf8", str(tool), command, str(root), *params],
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=40,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"ARIS {command} 执行超时") from exc
        if completed.returncode:
            raise RuntimeError(f"ARIS {command} 未完成，{completed.stderr[-600:]}")

    claims = root / "claims" / f"{slug}.md"
    experiment = root / "experiments" / f"{slug}.md"
    for path in (claims, experiment):
        if path.exists() and receipt not in path.read_text(encoding="utf-8"):
            raise ValueError(f"Wiki 已有同名的其他记录 {path}")
    if not (root / "graph" / "edges.jsonl").exists():
        run("init")
    run(
        "add_experiment",
        slug=slug,
        title=spec["question"],
        verdict=verdict,
        confidence="low",
        metrics=statement,
        reasoning=reasoning,
        provenance=receipt,
        date=record["created"][:10],
        tags="labpilot,paired",
    )
    run(
        "add_claim",
        slug=slug,
        name=f"观测 · {spec['id']} · {revision[:12]}",
        status="drafted",
        statement=statement,
        scope=scope,
        evidence=sources,
        provenance=receipt,
        tags="labpilot,observation",
    )
    run(
        "add_edge",
        **{"from": f"exp:{slug}", "to": f"claim:{slug}", "type": "supports", "evidence": receipt},
    )
    run("rebuild_query_pack")
    edges = [
        json.loads(line)
        for line in (root / "graph/edges.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not all(receipt in p.read_text(encoding="utf-8") for p in (experiment, claims)) or not any(
        e["from"] == f"exp:{slug}" and e["to"] == f"claim:{slug}" and e["type"] == "supports"
        for e in edges
    ):
        raise RuntimeError("未能回读完整的 ARIS 记录")
    return f"已写入实验、草稿观测与支持关系，已回读来源指纹。\n{experiment}\n{claims}"
