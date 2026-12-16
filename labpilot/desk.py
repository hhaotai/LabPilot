"""Keep authored research claims bound to evidence in unmodified project folders."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from .sources import Reader, validate_source
from .study import encode, fields, fingerprint, label, parse_json

LEVELS = {
    "reconciliation": "数字核对",
    "observation": "观察关联",
    "plan": "方案核对",
    "pending": "等候证据",
    "replication": "外部复核",
    "measurement": "实测记录",
}
STATES = {
    "unbound": "尚未存档",
    "stable": "引用未变",
    "moved": "引用未变，文件有更新",
    "changed": "需复核",
    "unavailable": "材料不全",
    "conflict": "核对不符",
}
BLOCKING = {"conflict", "unavailable", "changed"}
SCHEMA = "labpilot.desk/1"


def _key(value) -> str:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,79}", label(value, "id")):
        raise ValueError("ID 只接受小写英文字母、数字、下划线和连字符")
    return value


def _validate(desk: dict) -> None:
    fields(desk, {"id", "title", "sources", "claims"}, "desk")
    _key(desk.get("id"))
    label(desk.get("title"), "title")
    if not isinstance(desk.get("sources"), dict) or not 1 <= len(desk["sources"]) <= 256:
        raise ValueError("需要 1 至 256 个具名来源")
    for key, src in desk["sources"].items():
        _key(key)
        validate_source(src)
    if not isinstance(desk.get("claims"), list) or not 1 <= len(desk["claims"]) <= 64:
        raise ValueError("需要 1 至 64 个问题")
    ids = set()
    linked = set()
    for card in desk["claims"]:
        fields(
            card, {"id", "question", "kind", "finding", "limit", "next", "refs", "checks"}, "claim"
        )
        key = _key(card.get("id"))
        if key in ids:
            raise ValueError(f"重复研究问题 {key}")
        ids.add(key)
        if label(card.get("kind"), "kind") not in LEVELS:
            raise ValueError(f"kind 可选 {sorted(LEVELS)}")
        for text in ("question", "finding", "limit", "next"):
            label(card.get(text), text, 1600)
        refs = card.get("refs")
        if not isinstance(refs, list) or not refs or any(not isinstance(k, str) for k in refs):
            raise ValueError(f"{key} 需要具名引用")
        if len(set(refs)) != len(refs) or set(refs) - desk["sources"].keys():
            raise ValueError(f"{key} 包含重复或未知的证据")
        linked.update(refs)
        if not isinstance(card.get("checks", []), list):
            raise TypeError("checks 应为数组")
        for check in card.get("checks", []):
            fields(check, {"left", "right", "atol"}, "check")
            if any(check.get(k) not in refs for k in ("left", "right")):
                raise ValueError(f"{key} 需要列出用于核对的两个引用")
            if check["left"] == check["right"]:
                raise ValueError("不能把证据与自身核对")
            selectors = [desk["sources"][check[k]] for k in ("left", "right")]
            if any("quote" in source for source in selectors):
                raise ValueError("原文定位仅用于追踪内容变化，不能代替数据字段进行对账")
            if all(
                selectors[0].get(k, "project" if k == "root" else None)
                == selectors[1].get(k, "project" if k == "root" else None)
                for k in ("root", "path", "pointer", "number", "exists", "sha256")
            ):
                raise ValueError("同一引用换名称不能作为第二份核对依据")
            if "atol" in check and (
                type(check["atol"]) not in (int, float) or not 0 <= check["atol"] < float("inf")
            ):
                raise ValueError("atol 必须为有限非负数")
    if linked != desk["sources"].keys():
        raise ValueError("存在没有关联到研究问题的来源，请移除或引用")


def _check(check: dict, facts: dict) -> dict:
    a, b = (facts[check[name]] for name in ("left", "right"))
    ok = None
    if not any("error" in x for x in (a, b)):
        left, right = a["value"], b["value"]
        if type(left) in (int, float) and type(right) in (int, float):
            ok = abs(Decimal(str(left)) - Decimal(str(right))) <= Decimal(str(check.get("atol", 0)))
        elif "atol" in check:
            ok = False
        else:
            ok = encode(left) == encode(right)
    return {**check, "match": ok}


def _fact_summary(fact: dict) -> dict:
    # Do not duplicate a document's text in the archive.
    return {
        k: fact[k]
        for k in ("signature", "file_sha256", "line", "value")
        if k in fact and not (k == "value" and "quote" in fact["source"])
    }


def read_anchor(path: Path) -> dict:
    record = parse_json(path.read_text(encoding="utf-8-sig"))
    fields(record, {"schema", "revision", "payload"}, "anchor")
    if record.get("schema") != SCHEMA or record.get("revision") != fingerprint(
        record.get("payload")
    ):
        raise ValueError("研究快照的版本或完整性校验失败")
    data = record["payload"]
    if not isinstance(data, dict) or not all(
        isinstance(data.get(k), dict) for k in ("claims", "facts", "bindings")
    ):
        raise ValueError("快照结构不完整")
    _key(data.get("id"))
    for group in ("claims", "facts"):
        for entry in data[group].values():
            if not isinstance(entry, dict) or not isinstance(entry.get("signature"), str):
                raise TypeError("快照缺少完整的研究问题或证据指纹")
            if group == "facts" and "file_sha256" not in entry:
                raise ValueError("快照缺少来源信息")
    return record


class Desk:
    """Freeze only the allowed selectors at startup. Re-read their inputs on every question."""

    def __init__(self, manifest: Path | dict, roots: dict[str, Path], against: Path | None = None):
        self.manifest = None if isinstance(manifest, dict) else manifest.resolve(strict=True)
        self.spec = (
            parse_json(self.manifest.read_text(encoding="utf-8-sig")) if self.manifest else manifest
        )
        _validate(self.spec)
        self.roots = roots
        self.bindings = {key: fingerprint(str(folder)) for key, folder in roots.items()}
        self.anchor = read_anchor(against) if against else None
        self.prior = self.anchor["payload"] if self.anchor else {}
        if self.prior and self.prior["id"] != self.spec["id"]:
            raise ValueError("对照快照属于另一份研究")
        self.cards = {entry["id"]: entry for entry in self.spec["claims"]}

    def capture(self, only: str | None = None) -> dict:
        if only is not None and only not in self.cards:
            raise ValueError("未找到该研究问题，请先查询问题列表")
        selected = {only: self.cards[only]} if only is not None else self.cards
        needed = {k for card in selected.values() for k in card["refs"]}
        if self.manifest and fingerprint(
            parse_json(self.manifest.read_text(encoding="utf-8-sig"))
        ) != fingerprint(self.spec):
            raise ValueError("研究声明已修改，请重新绑定后再继续")
        reader = Reader(self.roots)
        facts = {}
        for key, source in self.spec["sources"].items():
            if key not in needed:
                continue
            try:
                fact = reader.read(source)
            except (ValueError, OSError):
                fact = {"source": source, "error": "来源路径超出绑定范围或不可用"}
            facts[key] = fact
            previous = self.prior.get("facts", {}).get(key)
            root = source.get("root", "project")
            if "error" in fact:
                state = "unavailable"
            elif not self.anchor:
                state = "unbound"
            elif (
                not previous
                or previous.get("signature") != fact["signature"]
                or ("value" in previous and encode(previous["value"]) != encode(fact["value"]))
                or (self.prior["bindings"].get(root) != self.bindings.get(root))
            ):
                state = "changed"
                if previous and "value" in previous:
                    if encode(previous["value"]) == encode(fact["value"]):
                        fact["context_changed"] = True
                    else:
                        fact["previous"] = previous["value"]
            elif fact["file_sha256"] != previous["file_sha256"]:
                state = "moved"
            else:
                state = "stable"
            fact["state"] = state

        cards = []
        for key, card in selected.items():
            checks = [_check(check, facts) for check in card.get("checks", [])]
            states = {facts[k]["state"] for k in card["refs"]}
            edited = bool(
                self.anchor
                and self.prior["claims"].get(key, {}).get("signature") != fingerprint(card)
            )
            if "unavailable" in states:
                state = "unavailable"
            elif any(check["match"] is False for check in checks):
                state = "conflict"
            elif edited or "changed" in states:
                state = "changed"
            elif not self.anchor:
                state = "unbound"
            elif "moved" in states:
                state = "moved"
            else:
                state = "stable"
            item = {**card, "state": state, "checks": checks, "edited": edited}
            if state in BLOCKING:
                item["finding"] = None
                item["limit"] = "旧解读和适用范围已暂缓引用。"
                item["next"] = "先核对发生变化或缺失的依据，解释差异后另存新版本。"
            cards.append(item)
        removed = [] if only else sorted(self.prior.get("claims", {}).keys() - self.cards.keys())
        checks = [check for card in cards for check in card["checks"]]
        return {
            "id": self.spec["id"],
            "title": self.spec["title"],
            "only": only,
            "pending": [card["id"] for card in cards if card["kind"] == "pending"],
            "checks": {"total": len(checks), "matched": sum(c["match"] is True for c in checks)},
            "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "against": self.anchor["revision"] if self.anchor else None,
            "baseline_time": self.prior.get("created"),
            "removed": removed,
            "claims": cards,
            "facts": facts,
            "needs_review": bool(removed or any(c["state"] in BLOCKING for c in cards)),
        }

    def pin(self, target: Path, reason: str | None = None) -> dict:
        if self.anchor and not reason:
            raise ValueError("修订快照需要 --because，原快照保留")
        if reason is not None:
            label(reason, "because", 1000)
        if target.suffix.lower() != ".json":
            raise ValueError("研究快照请使用 .json 后缀")
        result = self.capture()
        if any(c["state"] in ("unavailable", "conflict") for c in result["claims"]):
            raise ValueError("证据有缺失或交叉核对不符，暂不存档。请先查看 desk 报告")
        data = {
            "id": self.spec["id"],
            "created": result["checked_at"],
            "bindings": self.bindings,
            "parent": result["against"],
            "reason": reason or "首次记录",
            "claims": {k: {"signature": fingerprint(v), "note": v} for k, v in self.cards.items()},
            "facts": {k: _fact_summary(v) for k, v in result["facts"].items()},
        }
        record = {"schema": SCHEMA, "payload": data, "revision": fingerprint(data)}
        with target.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
        return record
