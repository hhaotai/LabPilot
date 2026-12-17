"""Explicit, project-scoped installation. Never overwrite other skills or host settings."""

from __future__ import annotations

import json
import os
import secrets
import sys
from importlib.metadata import distribution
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


def skill_path(client: str) -> Path:
    if client not in ("codex", "claude"):
        raise ValueError("请选择 codex 或 claude")
    return Path(".agents" if client == "codex" else ".claude") / "skills" / "labpilot"


def skill_files(client: str, *, portable: bool) -> dict[str, bytes]:
    """Same project-only payload for the CLI installer and downloadable archives."""
    package = Path(__file__).resolve().parent
    src = package / "skill"
    if not (src / "SKILL.md").is_file():
        src = package.parent / ".agents" / "skills" / "labpilot"
    files = {"SKILL.md": (src / "SKILL.md").read_bytes()}
    ref_dir = src / "references"
    if not ref_dir.is_dir():
        raise ValueError("缺少技能参考文档目录 references/")
    for ref in sorted(ref_dir.glob("*.md")):
        if ref.is_symlink() or ref.resolve().parent != ref_dir.resolve():
            raise ValueError("不打包指向其他位置的参考文档")
        files["references/" + ref.name] = ref.read_bytes()
    if "references/research.md" not in files:
        raise ValueError("缺少 references/research.md")
    if client == "codex":
        files["agents/openai.yaml"] = (src / "agents/openai.yaml").read_bytes()
    if not portable:
        return files

    from . import research_demo
    from .rounds_study import example_root

    files["scripts/run.py"] = (src / "scripts" / "run.py").read_bytes()
    for module in sorted(package.glob("*.py")):
        if module.is_symlink() or module.resolve().parent != package:
            raise ValueError("不打包指向其他位置的模块")
        files["scripts/labpilot/" + module.name] = module.read_bytes()
    for name in research_demo.FILES:
        files["scripts/labpilot/scidocs_example/" + name] = (
            research_demo.example_root() / name
        ).read_bytes()
    for name in research_demo.PANEL_FILES:
        files["scripts/labpilot/panel_example/" + name] = (
            research_demo.panel_root() / name
        ).read_bytes()
    for name in research_demo.PAPER_FILES:
        files["scripts/labpilot/paper_example/" + name] = (
            research_demo.paper_root() / name
        ).read_bytes()
    data = example_root()
    for name in (
        "NOTICE.md",
        "draft.md",
        "protocol.json",
        "sources.json",
        "data/receipt.json",
        "data/mmlu-pro.csv",
        "data/gsm8k.csv",
        "data/qwen32.csv",
    ):
        files["scripts/labpilot/rounds_example/" + name] = (data / name).read_bytes()
    for name in ("LICENSE", "LICENSES/EleutherAI-MIT.txt"):
        if (package.parent / "pyproject.toml").is_file() and src.parent.name == "skills":
            content = (package.parent / name).read_bytes()
        else:
            text = distribution("labpilot-research").read_text("licenses/" + name)
            if not text:
                raise ValueError(f"安装包缺少许可文件 {name}")
            content = text.encode("utf-8")
        files["scripts/" + name] = content
    return files


def install(project: Path, client: str, *, portable: bool = False, upgrade: bool = False) -> str:
    root = project.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("请指定已有项目目录")
    target = root / skill_path(client)
    if target.resolve() != target:
        raise ValueError("技能目录不接受路径重定向")
    files = skill_files(client, portable=portable)
    for name in files:
        dest = target / name
        if dest.resolve() != dest or dest.is_symlink():
            raise ValueError("拒绝覆盖链接")
        if dest.exists() and dest.read_bytes() != files[name] and not upgrade:
            raise ValueError(f"目标已有不同内容，已保留 {dest}（如需升级请加 --upgrade）")
    created = updated = 0
    for name, body in files.items():
        dest = target / name
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as output:
                output.write(body)
            created += 1
        elif upgrade and dest.read_bytes() != body:
            pending = dest.with_name(f".{dest.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
            try:
                with pending.open("xb") as output:
                    output.write(body)
                os.replace(pending, dest)
            except BaseException:
                pending.unlink(missing_ok=True)
                raise
            updated += 1
    note = f"（新增 {created} 个，更新 {updated} 个文件）" if upgrade else ""
    if portable:
        use = "用 $labpilot" if client == "codex" else "/labpilot"
        return (
            f"已安装到 {target}{note}。只需 Python 3.10+，无需配置 MCP。\n"
            f"在该项目新会话试试  {use} 先看我的研究想法和已有证据，找一个值得补的对照。先不训练。\n"
            f"检查本机入口  python -I -X utf8 {skill_path(client).as_posix()}/scripts/run.py --help"
        )
    return (
        f"已就绪 {target}{note}。新会话中使用技能，确保 labpilot 在项目环境可用，或连接只读 MCP。"
    )
