"""Explicit, project-scoped installation. Never overwrite other skills or host settings."""

from __future__ import annotations

import json
import shutil
import sys
from importlib.util import find_spec
from pathlib import Path

from .study import Study


def connection(
    project: Path,
    study: Study,
    client: str,
    *,
    wiki: Path | None = None,
    ledger: Path | None = None,
    preview: bool = False,
) -> str:
    args = ["mcp", study.path.as_posix()]
    for flag, value in (("--wiki", wiki), ("--ledger", ledger)):
        if value:
            args.extend([flag, value.resolve(strict=True).as_posix()])
    return _configure(project, client, "labpilot", args, preview)


def desk_connection(
    project: Path,
    client: str,
    manifest: Path,
    roots: Path | None,
    against: Path | None,
    preview: bool = False,
) -> str:
    args = ["desk", manifest.resolve(strict=True).as_posix(), "--mcp"]
    for flag, value in (("--roots", roots), ("--against", against)):
        if value:
            args.extend([flag, value.resolve(strict=True).as_posix()])
    return _configure(project, client, "labpilot_research", args, preview)


def _configure(project: Path, client: str, name: str, arguments: list[str], preview: bool) -> str:
    """Generate only new project settings, without merging arbitrary TOML/JSON."""
    root = project.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("请指定已有项目目录")
    if not preview and find_spec("mcp") is None:
        raise ValueError('先在当前虚拟环境安装 python -m pip install -e ".[mcp]"')
    # Keep the virtual-env interpreter path, even if it is a symlink to the
    # system Python. An explicit working directory also supports source checkouts.
    exe = Path(sys.executable).absolute().as_posix()
    src = Path(__file__).resolve().parent.parent
    args = ["-B", "-X", "utf8", "-m", "labpilot", *arguments]
    if client == "codex":
        path = root / ".codex" / "config.toml"
        config = (
            f"[mcp_servers.{name}]\n"
            f"command = {json.dumps(exe, ensure_ascii=False)}\n"
            f"args = {json.dumps(args, ensure_ascii=False)}\n"
            f"cwd = {json.dumps(src.as_posix(), ensure_ascii=False)}\n"
            "startup_timeout_sec = 20\n"
        )
    else:
        path = root / ".mcp.json"
        # Claude launches from the target project. The installed package is
        # resolved from its own interpreter, independent of that working tree.
        config = (
            json.dumps(
                {"mcpServers": {name: {"command": exe, "args": ["-I", *args]}}},
                indent=2,
                ensure_ascii=False,
            )
            + "\n"
        )
    if preview:
        return config
    if path.resolve() != path or path.is_symlink():
        raise ValueError("项目配置路径发生重定向")
    if path.exists():
        if path.read_text(encoding="utf-8") == config:
            return f"项目已绑定 {path}"
        raise ValueError(f"已保留已有配置 {path}。用 --preview 查看需要合并的片段")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(config)
    return f"已创建 {path}。仅在本机使用，配置含绝对路径。另开受信任的项目会话后加载。"


def install(project: Path, client: str) -> str:
    root = project.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("请指定已有项目目录")
    target = root / (".agents" if client == "codex" else ".claude") / "skills" / "labpilot"
    if target.resolve() != target:
        raise ValueError("技能目录不接受路径重定向")
    src = Path(__file__).resolve().parent / "skill"
    if not (src / "SKILL.md").is_file():
        src = src.parents[1] / ".agents" / "skills" / "labpilot"
    files = ["SKILL.md"] if client == "claude" else ["SKILL.md", "agents/openai.yaml"]
    for name in files:
        dest = target / name
        if dest.resolve() != dest or dest.is_symlink():
            raise ValueError("拒绝覆盖链接")
        if dest.exists() and dest.read_bytes() != (src / name).read_bytes():
            raise ValueError(f"目标已有不同内容，已保留 {dest}")
    for name in files:
        dest = target / name
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            with (src / name).open("rb") as stream, dest.open("xb") as output:
                shutil.copyfileobj(stream, output)
    return f"已就绪 {target}。新会话中使用技能，确保 labpilot 在项目环境可用，或连接只读 MCP。"
