"""Rebuild the two public comparisons from four checksum-pinned, open-tier logs."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from labpilot.debate import audit
from labpilot.debate_view import handoff

REVISION = "6ec187b1f2cddfd6e129b444a2e6ea9c17385f4f"
DATASET = "https://huggingface.co/datasets/XINLI1997/DebateLedger"
CACHE = ROOT / "artifacts" / "public" / "DebateLedger" / REVISION
DIGESTS = {
    ("off", "peer"): "294e0dc4645f712f235c4ef78d0872cc7245aa13db5b4c917d2874a656b882fe",
    ("off", "self"): "c12b2542385a47bad543351c916399c344a2ca3cdd72302792ae42647fc9bdcf",
    ("on", "peer"): "96e47394babbfc473d995a92f67219d63179a4ede71b52c374dee0f88afcb11a",
    ("on", "self"): "9f07d55101ab724b09bd67243370a22193e33457010f846864ebc2fffcfedf90",
}
MAX_BYTES = 16 * 1024 * 1024


def obtain(mode: str, side: str, fetch: bool) -> Path:
    name = f"abc_exp/results/debate_traces_vllm_q8b_think{mode.upper()}_{side}_r3_mt8192_n200.jsonl"
    return checked_file(name, DIGESTS[mode, side], fetch)


def checked_file(name: str, expected: str, fetch: bool) -> Path:
    """Only use immutable files in the declared public cache."""
    path = CACHE / name
    if path.resolve() != path or path.is_symlink() or not path.resolve().is_relative_to(CACHE):
        raise ValueError("下载缓存不接受链接重定向")
    missing = not path.exists()
    if missing:
        if not fetch:
            raise ValueError(f"缺少 {path.name}。首次下载开放数据请显式加 --fetch")
        req = Request(
            f"{DATASET}/resolve/{REVISION}/{name}", headers={"User-Agent": "LabPilot/0.3"}
        )
        with urlopen(req, timeout=60) as response:
            data = response.read(MAX_BYTES + 1)
    else:
        with path.open("rb") as f:
            data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES or hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"{path.name} 校验失败，已保留原文件")
    if missing:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(data)
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="允许下载缺少的四份公开数据文件")
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "artifacts" / "debateledger-review",
        help="新的报告目录，已有目录不覆盖",
    )
    args = parser.parse_args()
    if args.out.exists() or args.out.is_symlink():
        raise ValueError("请用 --out 指定新的目录，报告不会原地重写")
    cases = {}
    snapshot = {
        "dataset": DATASET,
        "revision": REVISION,
        "license": "CC BY 4.0",
        "authors": ["Xin Li", "Mengbing Liu", "Chau Yuen"],
    }
    for mode in ("off", "on"):
        files = tuple(obtain(mode, side, args.fetch) for side in ("peer", "self"))
        result = audit(*files, expected=200)
        for side in ("peer", "self"):
            if result["sources"][side]["sha256"] != DIGESTS[mode, side]:
                raise ValueError("读取期间来源发生变化")
        if result["protocol"]["enable_thinking"] != mode:
            raise ValueError("思考配置与文件名不符")
        snapshot[mode] = {
            k: v for k, v in result.items() if k not in ("witnesses", "next", "limit")
        }
        cases[mode] = (files, result)

    if snapshot["off"]["question_set_sha256"] != snapshot["on"]["question_set_sha256"]:
        raise ValueError("两种思考模式题号集合不同")
    args.out.mkdir(parents=True, exist_ok=False)
    for mode, (files, result) in cases.items():
        handoff(result, files, args.out / f"{mode}.md")
        with (args.out / f"{mode}.json").open("x", encoding="utf-8", newline="\n") as f:
            json.dump(result, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.write("\n")
    with (args.out / "results.json").open("x", encoding="utf-8", newline="\n") as f:
        json.dump(snapshot, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
    print(f"DebateLedger · Xin Li, Mengbing Liu, Chau Yuen · CC BY 4.0 · {DATASET}")
    print(f"配对、分层和第三轮计票复算已写入 {args.out}")
    example = ROOT / "examples" / "debate" / "results.json"
    if json.loads(example.read_text(encoding="utf-8")) != snapshot:
        raise ValueError("本次复算与仓库快照不同，已单独保存结果，请核对来源或算法变化")
    print("四份日志 SHA-256 和公开汇总均一致。两种模式下使用同一组题号。")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, TypeError, ValueError) as exc:
        raise SystemExit(f"DebateLedger · {exc}") from exc
