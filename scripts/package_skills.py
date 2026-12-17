"""Build inspectable, reproducible project skill ZIPs with the built-in Python CLI."""

from __future__ import annotations

import argparse
import hashlib
import io
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from labpilot import __version__
from labpilot.install import skill_files, skill_path
from labpilot.research_demo import demo, panel_demo, paper_demo
from labpilot.rounds_study import public_study


def bundle(client: str) -> bytes:
    payload = skill_files(client, portable=True)
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name, body in sorted(payload.items()):
            info = ZipInfo((skill_path(client) / name).as_posix())
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, body, compress_type=ZIP_DEFLATED, compresslevel=9)
    return buffer.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    demo()
    panel_demo()
    paper_demo()
    public_study()
    args.out.mkdir(parents=True, exist_ok=True)
    for client in ("codex", "claude"):
        archive = bundle(client)
        path = args.out / f"labpilot-{client}-{__version__}.zip"
        if path.is_symlink() or path.resolve().parent != args.out.resolve():
            raise SystemExit(f"Refusing redirected output {path.name}")
        if path.exists():
            if path.read_bytes() != archive:
                raise SystemExit(
                    f"Existing archive differs. Select a new --out directory for {path.name}"
                )
        else:
            with path.open("xb") as stream:
                stream.write(archive)
        print(f"{hashlib.sha256(archive).hexdigest()}  {path.name}")


if __name__ == "__main__":
    main()
