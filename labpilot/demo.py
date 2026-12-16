"""Create a self-contained two-session demonstration without touching live results."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from .engine import review
from .memory import save
from .study import Study
from .votes import write_demo


def _run(case: str, root: Path) -> dict:
    if case == "votes":
        manifest = write_demo(root)
    else:
        source = Path(__file__).resolve().parents[1] / "examples" / "verified"
        if not (source / "a.csv").is_file():
            raise ValueError(
                "Verified 数据单独授权，未放进 wheel。请在 Git 克隆中运行 python -m labpilot demo，或用 demo votes"
            )
        for name in ("a.csv", "b.csv", "study.json", "README.md", "LICENSE.txt"):
            shutil.copyfile(source / name, root / name)
        manifest = root / "study.json"
    save(Study.open(manifest), "演示初始观测，假设为事后构造")
    # A separate read uses only the files left by the first session.
    if case == "votes":
        return review(Study.open(manifest), merge_commas=True)
    return review(Study.open(manifest), weight="macro")


def demo(case: str, destination: Path | None = None) -> dict:
    if destination:
        destination.mkdir(parents=True, exist_ok=False)
        return _run(case, destination)
    with tempfile.TemporaryDirectory(prefix="labpilot-") as folder:
        return _run(case, Path(folder))
