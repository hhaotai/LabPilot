"""Opt-in reviewer processes. Never load an executable from a protocol or a reply."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from . import inquiry, panel
from .execution import LOG_LIMIT, launch
from .study import digest


def run_workers(folder: Path, workers: dict[str, str], reviewers=None, timeout=60) -> dict:
    """Each user-specified adapter reads a single packet on stdin and returns a reply on stdout."""
    folder = folder.resolve(strict=True)
    if not workers or not 1 <= timeout <= 86400:
        raise ValueError("请指定本地评审适配器，限时 1 至 86400 秒")
    if reviewers:
        panel.check_names(reviewers)
        if workers.keys() - set(reviewers):
            raise ValueError("适配器必须对应本次队列中的评审")
    scripts = {}
    for name, target in workers.items():
        script = Path(target)
        if script.is_symlink() or not script.is_file() or script.suffix.lower() != ".py":
            raise ValueError(f"{name} 需要显式提供本地可信 .py 适配器")
        scripts[name] = script.resolve(strict=True)
    if reviewers:
        inquiry.review_panel(folder, reviewers)
    view, _ = inquiry._writable(folder)
    queue = view.get("panel")
    if not queue or queue["state"] != "waiting" or workers.keys() - set(queue["waiting"]):
        raise ValueError("请仅为当前队列中还未作答的评审指定适配器")
    protocol = view["protocol"]
    for name in workers:
        box = panel.address(folder, protocol, name)
        dest = box / "reply.json"
        if dest.exists() or dest.is_symlink():
            raise ValueError(f"{name} 已有回复，请先 --collect")
        if panel.load_json(box / "request.json") != panel.request(view["plan"], protocol, name):
            raise ValueError("评审请求已变化，请复核原请求")

    def dispatch(name):
        script = scripts[name]
        packet = panel.request(view["plan"], protocol, name)
        try:
            with TemporaryDirectory(prefix="labpilot-peer-") as scratch:
                root = Path(scratch).resolve()
                incoming, outgoing = root / "request.json", root / "response.json"
                inquiry.write_new(incoming, packet)
                info = launch(
                    script,
                    [],
                    cwd=root,
                    output=outgoing,
                    log=root / "stderr.txt",
                    stdin=incoming,
                    timeout=timeout,
                    limit=LOG_LIMIT,
                )
                info["adapter_sha256"] = digest(script.read_bytes())
                if info["status"] != "success":
                    return info
                reply = panel.load_json(outgoing)
                panel.validate(reply, packet)
                latest, _ = inquiry._writable(folder)
                if (
                    latest["protocol"] != protocol
                    or latest["facts"]
                    or latest.get("panel", {}).get("state") != "waiting"
                ):
                    raise ValueError("方案或观察已变化，不能补登预测")
                box = panel.address(folder, protocol, name)
                inquiry.write_new(box / "reply.json", reply)
                return info
        except (ValueError, OSError, TypeError) as e:
            return {"status": "invalid", "diagnostic": str(e)}

    with ThreadPoolExecutor(max_workers=len(workers)) as pool:
        reports = dict(zip(workers, pool.map(dispatch, workers)))
    return {**inquiry.review_panel(folder, collect=True, protocol_id=protocol), "workers": reports}
