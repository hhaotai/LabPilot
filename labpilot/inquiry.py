"""A research question and its versioned predictions, observations and bounded conclusions."""

from __future__ import annotations

import json
import os
import re
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path

from . import panel
from .design import decide, validate_plan
from .sources import MAX_BYTES, Reader, validate_source
from .study import fingerprint, label, local_file, parse_json

SCHEMA = "labpilot.inquiry/1"


def write_new(path: Path, value: dict) -> None:
    if path.exists() or path.is_symlink():
        raise FileExistsError(f"文件已存在：{path}")
    text = json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    pending = path.with_name(f".{path.name}.{os.getpid()}.{secrets.token_hex(4)}.pending")
    try:
        with pending.open("x", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        pending.rename(path)
    except BaseException:
        pending.unlink(missing_ok=True)
        raise


def _load(path: Path) -> dict:
    if path.resolve() != path or not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise ValueError("研究文件不可用、过大或路径被重定向")
    obj = parse_json(path.read_text(encoding="utf-8-sig"))
    if not isinstance(obj, dict):
        raise TypeError("研究文件必须是 JSON 对象")
    return obj


def start(folder: Path, question: str, design: dict | None = None) -> None:
    """Do not invent a researcher's hypotheses or attribute the agent's idea to a user."""
    question = label(question, "question", 2000)
    folder = folder.parent.resolve() / folder.name
    if folder.is_symlink() or folder.resolve() != folder:
        raise ValueError("研究目录请使用没有重定向的路径")
    folder.mkdir(parents=True, exist_ok=False)
    write_new(
        folder / "plan.json",
        design
        or {
            "question": question,
            "decision": "",
            "scope": "",
            "origin": "",
            "prior_work": [],
            "hypotheses": {},
            "experiments": {},
        },
    )


def _history(folder: Path) -> list[dict]:
    directory = folder / "history"
    if directory.resolve() != directory:
        raise ValueError("研究历史目录不接受重定向")
    if not directory.exists():
        return []
    if not directory.is_dir():
        raise ValueError("研究历史目录不可用")
    events = []
    for i, path in enumerate(sorted(directory.glob("*.json")), 1):
        if path.name != f"{i:06}.json":
            raise ValueError("研究历史编号不连续，先恢复原文件")
        event = _load(path)
        body = event.get("body")
        if (
            not isinstance(body, dict)
            or body.get("schema") != SCHEMA
            or body.get("parent") != (events[-1]["revision"] if events else None)
            or body.get("type")
            not in (
                "plan",
                "observation",
                "conclusion",
                "panel",
                "commit",
                "reveal",
                "run",
                "close_panel",
            )
            or body.get("number") != i
            or event.get("revision") != fingerprint(body)
        ):
            raise ValueError(f"第 {i} 条研究历史完整性校验失败")
        if i == 1 and body["type"] != "plan":
            raise ValueError("缺少最初的研究方案")
        events.append({**body, "revision": event["revision"]})
    return events


def _save(folder: Path, events: list[dict], kind: str, **content) -> str:
    directory = folder / "history"
    if directory.resolve() != directory:
        raise ValueError("研究历史目录发生变化")
    directory.mkdir(exist_ok=True)
    guard_path = directory / ".writing"
    try:
        guard = guard_path.open("x", encoding="utf-8")
    except FileExistsError:
        raise ValueError(
            "另一个进程正在写入研究历史。若曾异常退出，确认后清理 .writing 文件"
        ) from None
    try:
        guard.close()
        number = len(events) + 1
        target = directory / f"{number:06}.json"
        if target.exists() or target.is_symlink():
            raise ValueError("研究历史已更新，请重新读取后再写入")
        body = {
            "schema": SCHEMA,
            "type": kind,
            "number": number,
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "parent": events[-1]["revision"] if events else None,
            **content,
        }
        revision = fingerprint(body)
        write_new(target, {"revision": revision, "body": body})
        return revision
    finally:
        guard_path.unlink(missing_ok=True)


def _check_plan(plan: dict, root: Path) -> None:
    validate_plan(plan)
    for test in plan["experiments"].values():
        if "read" in test:
            local_file(root, test["read"]["path"])


def _index(events: list[dict]) -> dict:
    return next(row for row in reversed(events) if row["type"] == "plan")


def _summary(event: dict) -> dict:
    keys = (
        "number",
        "type",
        "at",
        "revision",
        "experiment",
        "outcome",
        "why",
        "before",
        "after",
        "next",
        "statement",
        "limit",
        "reopen",
        "reviewers",
        "reviewer",
        "digest",
        "run_id",
        "status",
        "receipt_sha256",
    )
    result = {k: event[k] for k in keys if k in event}
    if event["type"] == "plan":
        result["question"] = event["plan"]["question"]
        result["decision"] = event["plan"]["decision"]
    return result


def lock(folder: Path, why: str | None = None) -> str:
    folder = folder.resolve(strict=True)
    plan = _load(folder / "plan.json")
    events = _history(folder)
    _check_plan(plan, folder)
    if events and _index(events)["plan"] == plan:
        raise ValueError("方案已保存，直接用 next 接着做")
    reason = label(why if events else why or "首次记录", "修订理由 --because", 1600)
    # Distinct projects can start identical templates in the same second.
    identity = {} if events else {"study_id": secrets.token_hex(16)}
    return _save(folder, events, "plan", plan=plan, why=reason, **identity)


def diff_plan(folder: Path) -> dict:
    """Compare the latest locked protocol with the editable plan.json draft."""
    folder = folder.resolve(strict=True)
    events = _history(folder)
    if not events:
        raise ValueError("尚未固定研究方案，暂无可对比的历史版本")
    head = _index(events)
    locked = head["plan"]
    draft = _load(folder / "plan.json")
    _check_plan(draft, folder)

    def map_diff(before: dict, after: dict) -> dict:
        return {
            "added": sorted(after.keys() - before.keys()),
            "removed": sorted(before.keys() - after.keys()),
            "changed": sorted(k for k in before.keys() & after.keys() if before[k] != after[k]),
        }

    top = [
        k
        for k in ("question", "decision", "scope", "origin", "prior_work", "gate")
        if locked.get(k) != draft.get(k)
    ]
    hyps = map_diff(locked["hypotheses"], draft["hypotheses"])
    exps = map_diff(locked["experiments"], draft["experiments"])
    changed = bool(top or any(hyps.values()) or any(exps.values()))
    return {
        "protocol": head["revision"],
        "protocol_number": head["number"],
        "changed": changed,
        "fields": top,
        "hypotheses": hyps,
        "experiments": exps,
    }


def _fact(folder: Path, selector: dict, reader: Reader) -> dict:
    path = folder / selector["path"]
    if path.resolve() != path or not path.is_relative_to(folder):
        raise ValueError("研究证据必须位于本研究目录内，不可重定向")
    if "candidate" in selector:
        from .paired import read_pair

        return read_pair(local_file(folder, selector["path"]), selector)
    validate_source(selector)
    if not ("quote" in selector or "pointer" in selector):
        raise ValueError("研究观察需要可定位的原文或 JSON 字段")
    result = reader.read(selector)
    if "error" in result:
        raise ValueError(result["error"])
    return result


def _classify(rule: dict, value, outcomes: dict) -> str:
    if "low" in rule:
        if type(value) not in (int, float):
            raise ValueError("要和区间比较的字段必须是数字")
        if value > rule["high"]:
            return rule["above"]
        if value < rule["low"]:
            return rule["below"]
        return rule["between"]
    if "threshold" in rule:
        if type(value) not in (int, float):
            raise ValueError("要和阈值比较的字段必须是数字")
        return rule["above"] if value > rule["threshold"] else rule["otherwise"]
    if not isinstance(value, str) or value not in outcomes:
        raise ValueError("实测分类不在约定中。保留原始观测，复核或修订方案，勿强行归类。")
    return value


def selector_for(rule: dict, experiment: str, path: str | None = None) -> dict:
    return {
        "label": experiment,
        "path": path or rule["path"],
        **{k: rule[k] for k in ("pointer", "candidate", "reference", "expected") if k in rule},
    }


def _bound_run(folder, events, run_id, experiment, test, protocol, parents):
    from .execution import binding

    rows = [e for e in events if e["type"] == "run" and e["run_id"] == run_id]
    if len(rows) != 1:
        raise ValueError("本方案没有对应的运行记录")
    return binding(folder, rows[0], experiment, test, protocol, parents)


def _review(folder: Path, plan: dict, events: list[dict], protocol: str) -> tuple[dict, dict]:
    """Only reviewed, live observations participate in the current explanation set."""
    latest = {}
    for event in events:
        if event["type"] == "observation":
            latest[event["experiment"]] = event
    reader = Reader({"project": folder})
    active, facts = {}, {}
    for name, event in latest.items():
        if name not in plan["experiments"]:
            raise ValueError("观察与当前方案不匹配")
        test = plan["experiments"][name]
        prior = event["evidence"]
        info = {
            "id": name,
            "outcome": event["outcome"],
            "why": event["why"],
            "source": prior["source"],
            "value": prior["value"],
            "line": prior["line"],
            "method": event["method"],
            "revision": event["revision"],
        }
        try:
            if "run_id" in event or test.get("read", {}).get("path") == "@run":
                run = _bound_run(
                    folder, events, event.get("run_id"), name, test, protocol, event["parents"]
                )
                if prior["source"] != selector_for(test["read"], name, run["path"]):
                    raise ValueError("运行结果与证据位置不一致")
                info["run"] = run
            current = _fact(folder, prior["source"], reader)
            if "run" in info and info["run"]["output_sha256"] != current["file_sha256"]:
                raise ValueError("复核时运行输出已变化")
        except (ValueError, TypeError, OSError) as e:
            facts[name] = {**info, "state": "unavailable", "reason": str(e)}
            continue
        info.update(line=current["line"], file_sha256=current["file_sha256"])
        if "paired" in current:
            info["paired"] = current["paired"]
        if current["signature"] != prior["signature"]:
            info.update(state="changed", current=current["value"])
            if "read" in test:
                try:
                    info["candidate"] = _classify(test["read"], current["value"], test["outcomes"])
                except ValueError:
                    info["candidate"] = None
        else:
            info["state"] = "stable" if prior["file_sha256"] == current["file_sha256"] else "moved"
            active[name] = event["outcome"]
        facts[name] = info
    # A correction to a prerequisite reopens the linked follow-ups, not the entire study.
    while True:
        invalid = {}
        for name in active:
            stale = [
                k
                for k in plan["experiments"][name].get("requires", [])
                if k not in active or latest[name]["parents"].get(k) != latest[k]["revision"]
            ]
            if stale:
                invalid[name] = stale
        if not invalid:
            return active, facts
        for name, parents in invalid.items():
            active.pop(name)
            facts[name].update(state="upstream", waiting_for=parents)


def snapshot(folder: Path, *, draft=False) -> dict:
    folder = folder.resolve(strict=True)
    events = _history(folder)
    if draft:
        plan = _load(folder / "plan.json")
        _check_plan(plan, folder)
        return {
            "plan": plan,
            "locked": False,
            "draft_changed": False,
            "facts": {},
            "timeline": [],
            "suspended": [],
            "conclusion": None,
            **decide(plan, {}),
        }
    if not events:
        raise ValueError("尚未固定研究方案。先检查 plan.json，再用 plan 目录 --lock")
    head = _index(events)
    plan = head["plan"]
    _check_plan(plan, folder)
    try:
        edited = fingerprint(_load(folder / "plan.json")) != fingerprint(plan)
    except (OSError, ValueError, TypeError):
        edited = True
    active, facts = _review(folder, plan, events[head["number"] :], head["revision"])
    decision = decide(plan, active)
    suspended = [k for k in facts if k not in active]
    conclusion = None
    if suspended:
        decision.update(
            state="review",
            next=None,
            gate=None,
            notice="旧证据变化或依赖待复核，暂缓沿用受影响的判断。先回到原始位置。",
        )
    elif events[-1]["type"] == "conclusion":
        conclusion = {k: events[-1][k] for k in ("statement", "limit", "reopen")}
    view = {
        **decision,
        "plan": plan,
        "locked": True,
        "draft_changed": edited,
        "revision": events[-1]["revision"],
        "protocol": head["revision"],
        "protocol_number": head["number"],
        "facts": facts,
        "suspended": suspended,
        "timeline": [_summary(e) for e in events],
        "conclusion": conclusion,
    }
    if review := panel.inspect(view, events[head["number"] :]):
        view["panel"] = review
    return view


def _writable(folder: Path):
    current = snapshot(folder)
    events = _history(folder)
    if current["draft_changed"] or current["revision"] != events[-1]["revision"]:
        raise ValueError("草稿或记录已变化。先核对原方案，需要修订时用 plan --lock --because")
    return current, events


def review_panel(
    folder: Path, reviewers: list[str] | None = None, *, collect=False, protocol_id=None
) -> dict:
    """Queue once per locked design. Commit all answers before sharing any."""
    folder = folder.resolve(strict=True)
    if not reviewers and not collect:
        view = snapshot(folder)
        if "panel" not in view:
            raise ValueError("当前方案尚未发起评审，请用 panel DIR --queue codex gemini")
        return {**view["panel"], "draft_changed": view["draft_changed"]}
    current, events = _writable(folder)
    protocol, plan = current["protocol"], current["plan"]
    if protocol_id is not None and protocol != protocol_id:
        raise ValueError("等待期间方案已修订，停止收取旧预测")
    review = current.get("panel")
    if reviewers:
        panel.check_names(reviewers)
        if review and review["state"] == "closed":
            raise ValueError("该方案的评审已结束，不能重新收取事前预测")
        if review and list(review["requests"]) != reviewers:
            raise ValueError("该方案已指定评审，不能替换身份")
        if current["facts"] or any(
            e["type"] == "run" for e in events[current["protocol_number"] :]
        ):
            raise ValueError("当前方案已有观察，不能补登事前预测")
        panel.deliver(folder, plan, protocol, reviewers)
        if not review:
            _save(
                folder,
                events,
                "panel",
                reviewers=reviewers,
                previous_observations=any(e["type"] in ("observation", "run") for e in events),
            )
        return snapshot(folder)["panel"]
    if not review:
        raise ValueError("当前方案尚未发起评审，请用 panel DIR --queue codex gemini")
    if review["state"] == "revealed":
        return review
    if current["facts"]:
        raise ValueError("已有观察，停止接收事前预测")
    if review["state"] == "closed":
        raise ValueError("这轮评审已结束，不能补登预测")
    replies = {}
    for name in review["requests"]:
        directory = panel.address(folder, protocol, name)
        packet = panel.request(plan, protocol, name)
        if panel.load_json(directory / "request.json") != packet:
            raise ValueError("请求已变化，不能接收该回复")
        path = directory / "reply.json"
        if not path.exists() and not path.is_symlink() and name not in review["commits"]:
            continue
        reply = panel.load_json(path)
        panel.validate(reply, packet)
        digest = fingerprint(reply)
        if name in review["commits"] and review["commits"][name] != digest:
            raise ValueError(f"{name} 的答复与已固定的预测不一致，不能替换")
        replies[name] = reply
    for name, reply in replies.items():
        if name not in review["commits"]:
            saved = _save(folder, events, "commit", reviewer=name, digest=fingerprint(reply))
            # Never append to an unrelated new head if an observer or editor won the race.
            events = _history(folder)
            if events[-1]["revision"] != saved:
                raise ValueError("研究历史已更新，请重新读取")
    if len(replies) == len(review["requests"]):
        _save(folder, events, "reveal", replies=replies)
    return snapshot(folder)["panel"]


def close_panel(folder: Path, reason: str) -> dict:
    """End an incomplete panel without revealing partial opinions as a joint review."""
    folder = folder.resolve(strict=True)
    view, events = _writable(folder)
    if view.get("panel", {}).get("state") != "waiting":
        raise ValueError("只能结束还在等待回复的评审")
    _save(folder, events, "close_panel", why=label(reason, "结束评审的原因", 1600))
    return snapshot(folder)["panel"]


def await_panel(folder: Path, seconds: int) -> dict:
    """Bounded wait on this version's local mailboxes, without starting other agents."""
    folder = folder.resolve(strict=True)
    until = time.monotonic() + seconds
    current = review_panel(folder, collect=True)
    protocol = current["protocol"]
    while current["state"] == "waiting":
        remaining = until - time.monotonic()
        if remaining <= 0:
            return {**current, "timed_out": True}
        time.sleep(min(remaining, 1))
        current = review_panel(folder, collect=True, protocol_id=protocol)
    return current


def descendants(plan: dict, experiment: str, active: dict) -> list[str]:
    """Find active observations that rely on this measurement, including indirect links."""
    invalid = {experiment}
    while True:
        extra = {
            key
            for key in active
            if invalid.intersection(plan["experiments"][key].get("requires", []))
        }
        if extra <= invalid:
            return [key for key in active if key != experiment and key in invalid]
        invalid.update(extra)


def observe(
    folder: Path,
    experiment: str,
    *,
    outcome: str | None = None,
    source: str | None = None,
    quote: str | None = None,
    why: str | None = None,
    run_id: str | None = None,
) -> str:
    folder = folder.resolve(strict=True)
    current, events = _writable(folder)
    plan = current["plan"]
    test = plan["experiments"].get(experiment)
    if test is None:
        raise ValueError("未找到这项实验，请查看 next 列出的实验 ID")
    if experiment in current["skipped"]:
        raise ValueError("该对照已不满足进入条件。若更改实验设计，请记录原因并修订方案")
    if experiment in current["facts"] and not why:
        raise ValueError("复核或替换已有证据需要 --because，原记录会保留")
    parents = {}
    for key in test.get("requires", []):
        if key not in current["facts"] or key in current["suspended"]:
            raise ValueError(f"请先复核前置证据 {key}")
        parents[key] = current["facts"][key]["revision"]
    bound = {}
    if (run_id is not None) != (test.get("read", {}).get("path") == "@run"):
        raise ValueError("仅 read.path 为 @run 时必须提供 --run 运行编号")
    if "read" in test:
        if any(v is not None for v in (outcome, source, quote)):
            raise ValueError("已约定读数规则。不能再手选结果或更换引用")
        rule = test["read"]
        selector = selector_for(rule, experiment)
        if run_id is not None:
            bound = _bound_run(
                folder,
                events[current["protocol_number"] :],
                run_id,
                experiment,
                test,
                current["protocol"],
                parents,
            )
            selector = selector_for(rule, experiment, bound["path"])
        fact = _fact(folder, selector, Reader({"project": folder}))
        if bound and fact["file_sha256"] != bound["output_sha256"]:
            raise ValueError("读数时运行输出已变化")
        outcome = _classify(rule, fact["value"], test["outcomes"])
        method = "rule"
        why = label(why or "根据已保存的读数规则判定", "because", 1600)
    else:
        if outcome not in test["outcomes"] or not source or not quote or not why:
            raise ValueError("定性判断需要 --outcome、--source、--quote 和 --because")
        selector = {"label": experiment, "path": source, "quote": quote}
        fact = _fact(folder, selector, Reader({"project": folder}))
        why = label(why, "because", 1600)
        method = "interpretation"
    active = {k: v["outcome"] for k, v in current["facts"].items() if k not in current["suspended"]}
    # Do not apply the old verdict of a dependent observation to a replacement parent.
    invalid = set(descendants(plan, experiment, active))
    after = decide(
        plan, {**{k: v for k, v in active.items() if k not in invalid}, experiment: outcome}
    )
    pending = (set(current["suspended"]) | (invalid & active.keys())) - {experiment}
    return _save(
        folder,
        events,
        "observation",
        experiment=experiment,
        outcome=outcome,
        evidence=fact,
        parents=parents,
        method=method,
        why=why,
        before=current["live"],
        after=after["live"],
        next=None if pending else after["next"],
        **({"run_id": run_id} if bound else {}),
    )


def conclude(folder: Path, statement: str, limit: str, reopen: str) -> str:
    folder = folder.resolve(strict=True)
    current, events = _writable(folder)
    if current["suspended"] or not current["facts"]:
        raise ValueError("先取得并复核相关证据，再留下判断")
    return _save(
        folder,
        events,
        "conclusion",
        statement=label(statement, "statement", 2000),
        limit=label(limit, "limit", 1600),
        reopen=label(reopen, "reopen", 1600),
        next=current["next"],
    )


def relevant(memory: Path, query: str, limit: int = 4) -> list[dict]:
    """Only direct child inquiries. A hit is a lead, not an automatically applied rule."""
    from .literature import terms

    root = memory.resolve(strict=True)
    keywords = set(terms(query))
    results = []
    for path in sorted(root.iterdir()):
        if path.resolve() != path or not path.is_dir() or not re.fullmatch(r"[^.].*", path.name):
            continue
        if not (path / "history" / "000001.json").is_file():
            continue
        try:
            events = _history(path)
            plan = _index(events)["plan"]
            parts = [plan["question"], plan["scope"], plan["decision"]]
            if events[-1]["type"] == "conclusion":
                parts.extend([events[-1]["statement"], events[-1]["reopen"]])
            overlap = keywords.intersection(terms(" ".join(parts)))
            if not overlap:
                continue
            current = snapshot(path)
            results.append(
                {
                    "study": path.name,
                    "question": plan["question"],
                    "scope": plan["scope"],
                    "state": current["state"],
                    "overlap": sorted(overlap),
                    "conclusion": current["conclusion"],
                    "suspended": current["suspended"],
                    "draft_changed": current["draft_changed"],
                }
            )
        except (ValueError, OSError, TypeError, KeyError, IndexError, RecursionError):
            continue
    return sorted(results, key=lambda r: -len(r["overlap"]))[:limit]
