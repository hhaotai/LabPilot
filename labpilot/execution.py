"""Explicit local Python runs, immutable inputs and receipts. This is not a sandbox."""

from __future__ import annotations

import os
import platform
import re
import secrets
import subprocess
import sys
import time
from pathlib import Path

from . import __version__, inquiry
from .sources import MAX_BYTES, Reader
from .study import digest, local_file

RUN_ID = re.compile(r"[0-9a-f]{16}")
LOG_LIMIT = 1024 * 1024


def _bytes(path: Path) -> bytes:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise ValueError(f"仅接受至多 32 MiB 的普通文件 {path.name}")
    with path.open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("文件超过 32 MiB")
    return raw


def _inside(root: Path, name: str) -> Path:
    path = local_file(root, name)
    if root / name != path or path.is_symlink():
        raise ValueError("运行文件路径不能重定向")
    return path


def launch(
    script: Path,
    inputs: list[Path],
    *,
    cwd: Path,
    output: Path,
    log: Path,
    timeout: int,
    stdin: Path | None = None,
    limit=MAX_BYTES,
) -> dict:
    """No shell, no commands from research files, no unbounded pipe buffers."""
    if not 1 <= timeout <= 86400:
        raise ValueError("timeout 需要在 1 至 86400 秒之间")
    command = [sys.executable, "-I", "-B", "-X", "utf8", str(script), *map(str, inputs)]
    start = time.monotonic()
    status = "success"
    with (
        output.open("xb") as out,
        log.open("xb") as err,
        (stdin or Path(os.devnull)).open("rb") as src,
    ):
        with subprocess.Popen(command, cwd=cwd, stdin=src, stdout=out, stderr=err) as child:
            while child.poll() is None:
                if time.monotonic() - start > timeout:
                    status = "timeout"
                elif out.tell() > limit or err.tell() > LOG_LIMIT:
                    status = "too_large"
                if status != "success":
                    child.kill()
                    break
                time.sleep(0.03)
            code = child.wait()
        if out.tell() > limit or err.tell() > LOG_LIMIT:
            status = "too_large"
            out.truncate(min(limit, out.tell()))
            err.truncate(min(LOG_LIMIT, err.tell()))
    if code and status == "success":
        status = "failed"
    return {
        "status": status,
        "exit_code": code,
        "elapsed_seconds": round(time.monotonic() - start, 3),
        "timeout_seconds": timeout,
    }


def _check_files(root: Path, files: list[dict]) -> None:
    for item in files:
        for field in ("copy", "original"):
            if field in item and digest(_bytes(_inside(root, item[field]))) != item["sha256"]:
                raise ValueError("执行脚本或输入已变化，请核对 " + item[field])


def _output(test: dict) -> str:
    return "result.csv" if "candidate" in test["read"] else "result.json"


def binding(
    folder: Path, event: dict, experiment: str, test: dict, protocol: str, parents: dict
) -> dict:
    """Validate the chain from the locked experiment and parent observations to stdout."""
    rid = event["run_id"]
    if not RUN_ID.fullmatch(rid):
        raise ValueError("无效的运行编号")
    directory = f"runs/{rid}/"
    path = _inside(folder, directory + "receipt.json")
    if digest(_bytes(path)) != event["receipt_sha256"]:
        raise ValueError("执行收据已变化")
    receipt = inquiry._load(path)
    if (
        receipt.get("schema") != "labpilot.run/1"
        or receipt.get("id") != rid
        or receipt.get("status") != "success"
        or receipt.get("exit_code") != 0
        or receipt.get("experiment") != experiment
        or receipt.get("protocol") != protocol
        or receipt.get("parents") != parents
        or event["experiment"] != experiment
        or test.get("read", {}).get("path") != "@run"
    ):
        raise ValueError("运行未成功，或其研究版本、实验或前置证据不匹配")
    _check_files(folder, receipt["files"])
    output = directory + _output(test)
    if digest(_bytes(_inside(folder, output))) != receipt["output_sha256"]:
        raise ValueError("运行结果已变化，请重新执行或恢复原始输出")
    return {
        "id": rid,
        "path": output,
        "receipt": directory + "receipt.json",
        "receipt_sha256": event["receipt_sha256"],
        "output_sha256": receipt["output_sha256"],
        "protocol": protocol,
        "files": receipt["files"],
    }


def _parents(view: dict, test: dict) -> dict:
    result = {}
    for dep in test.get("requires", []):
        if dep not in view["facts"] or dep in view["suspended"]:
            raise ValueError(f"先取得并核对前置证据 {dep}")
        result[dep] = view["facts"][dep]["revision"]
    return result


def execute(
    folder: Path,
    experiment: str,
    script: Path,
    inputs=(),
    *,
    timeout=60,
    preview=False,
    observe=False,
    why=None,
) -> dict:
    folder = folder.resolve(strict=True)
    current, events = inquiry._writable(folder)
    test = current["plan"]["experiments"].get(experiment)
    if not test or test.get("read", {}).get("path") != "@run":
        raise ValueError("只执行已锁定且 read.path 为 @run 的实验，不更换既有数据来源")
    if experiment in current["skipped"]:
        raise ValueError("该实验不满足已约定的进入条件")
    if not preview and current.get("panel", {}).get("state") == "waiting":
        raise ValueError("先收齐本轮预测，或用 panel DIR --close 理由 结束未完成的评审")
    if experiment in current["facts"] and observe and not why:
        raise ValueError("替换已有证据时请用 --because 说明原因")
    parents = _parents(current, test)
    if not 1 <= timeout <= 86400 or len(inputs) > 32:
        raise ValueError("运行限时 1 至 86400 秒，最多 32 个输入文件")
    if script.suffix.lower() != ".py":
        raise ValueError("--script 必须显式指定可信的 Python 脚本")
    sources = [script, *inputs]
    files = []
    for file in sources:
        sha = digest(_bytes(file))
        path = file.resolve(strict=True)
        entry = {"name": file.name, "sha256": sha}
        if path.is_relative_to(folder):
            entry["original"] = path.relative_to(folder).as_posix()
        files.append(entry)
    report = {
        "schema": "labpilot.run/1",
        "experiment": experiment,
        "protocol": current["protocol"],
        "starting_revision": current["revision"],
        "parents": parents,
        "files": files,
        "runtime": {
            "python": platform.python_version(),
            "system": platform.system(),
            "labpilot": __version__,
        },
        "timeout_seconds": timeout,
        "output": _output(test),
    }
    if preview:
        return {**report, "status": "preview", "observe": observe}
    rid = secrets.token_hex(8)
    directory = _inside(folder, f"runs/{rid}")
    directory.mkdir(parents=True, exist_ok=False)
    copies = []
    for i, (file, entry) in enumerate(zip(sources, files)):
        suffix = file.suffix if re.fullmatch(r"\.[a-zA-Z0-9]{1,12}", file.suffix) else ".bin"
        name = f"input-{i:02}{suffix}" if i else "experiment.py"
        dest = directory / name
        raw = _bytes(file)
        if digest(raw) != entry["sha256"]:
            raise ValueError("输入在执行前发生变化")
        with dest.open("xb") as f:
            f.write(raw)
        entry["copy"] = dest.relative_to(folder).as_posix()
        copies.append(dest)
    output = directory / _output(test)
    log = directory / "stderr.txt"
    report.update(
        id=rid,
        **launch(copies[0], copies[1:], cwd=directory, output=output, log=log, timeout=timeout),
    )
    report["output_sha256"] = digest(_bytes(output))
    report["stderr_sha256"] = digest(_bytes(log))
    if report["status"] == "success":
        try:
            _check_files(folder, files)
            selector = inquiry.selector_for(
                test["read"], experiment, output.relative_to(folder).as_posix()
            )
            fact = inquiry._fact(folder, selector, Reader({"project": folder}))
            report["outcome"] = inquiry._classify(test["read"], fact["value"], test["outcomes"])
            report["value"] = fact["value"]
        except (ValueError, OSError, TypeError) as exc:
            report.update(status="invalid", diagnostic=str(exc))
    if report["status"] != "success" and "diagnostic" not in report:
        report["diagnostic"] = {
            "timeout": "超过运行限时，核对输入规模和资源。",
            "failed": "进程返回非零退出码，查看本次 stderr.txt。",
            "too_large": "结果或标准错误超出上限，已截断。请输出汇总结果。",
        }[report["status"]]
    receipt = directory / "receipt.json"
    inquiry.write_new(receipt, report)
    current_after, _ = inquiry._writable(folder)
    if current_after["revision"] != current["revision"] or _parents(current_after, test) != parents:
        raise ValueError(f"执行期间研究已变化。已保留 runs/{rid}，未绑定到新版本")
    inquiry._save(
        folder,
        events,
        "run",
        experiment=experiment,
        run_id=rid,
        receipt_sha256=digest(_bytes(receipt)),
        status=report["status"],
    )
    if observe and report["status"] == "success":
        report["observation"] = inquiry.observe(folder, experiment, run_id=rid, why=why)
    return report
