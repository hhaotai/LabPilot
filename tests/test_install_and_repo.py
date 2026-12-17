from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from labpilot.demo import demo as run_demo
from labpilot.impact import impact
from labpilot.install import install, skill_path
from labpilot.research_demo import demo as run_research_demo
from labpilot.rounds_study import public_study

ROOT = Path(__file__).resolve().parents[1]


def _gh_slug(heading: str) -> str:
    s = heading.strip().lower()
    s = re.sub(r"[^\w\-\s\u4e00-\u9fff]", "", s)
    return s.replace(" ", "-")


class InstallAndRepoTests(unittest.TestCase):
    def test_install_portable_upgrade_and_launcher(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = Path(td)
            msg = install(project, "codex", portable=True)
            self.assertIn("已安装", msg)
            target = project / skill_path("codex")
            self.assertTrue((target / "references" / "research.md").is_file())
            self.assertTrue((target / "references" / "analyses.md").is_file())
            self.assertTrue((target / "agents" / "openai.yaml").is_file())

            # Tamper a managed file and add a custom user file.
            skill_md = target / "SKILL.md"
            skill_md.write_text("old", encoding="utf-8")
            custom = target / "my-notes.md"
            custom.write_text("keep me", encoding="utf-8")

            with self.assertRaises(ValueError):
                install(project, "codex", portable=True)
            self.assertEqual(skill_md.read_text(encoding="utf-8"), "old")

            up_msg = install(project, "codex", portable=True, upgrade=True)
            self.assertIn("更新 1 个文件", up_msg)
            self.assertNotEqual(skill_md.read_text(encoding="utf-8"), "old")
            self.assertEqual(custom.read_text(encoding="utf-8"), "keep me")

            # Portable launcher runs cleanly under -I -X utf8.
            proc = subprocess.run(
                [sys.executable, "-I", "-X", "utf8", str(target / "scripts" / "run.py"), "demo", "research"],
                cwd=project,
                capture_output=True,
                encoding="utf-8",
                check=False,
                timeout=30,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("保留原查询", proc.stdout)

            # Claude install omits openai.yaml.
            install(project, "claude", portable=False)
            self.assertFalse((project / skill_path("claude") / "agents" / "openai.yaml").exists())

    def test_impact_rejects_extra_columns(self) -> None:
        table = ROOT / "examples" / "mmlu" / "mmlu-review.csv"
        with tempfile.TemporaryDirectory() as td:
            checked = Path(td) / "checked.csv"
            checked.write_text(
                "subject,row,a_old,a_new,b_old,b_new,reference\n"
                "astronomy,0,1,0,0,0,ref,EXTRA\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                impact(table, tolerance_pp="0.5", checked=checked)

    def test_offline_demos_succeed(self) -> None:
        self.assertEqual(run_research_demo()["state"], "bounded")
        self.assertEqual(run_demo("votes")["observed"]["status"], "not_met")
        self.assertIsNotNone(public_study())

    def test_markdown_links_and_anchors(self) -> None:
        files = (
            [ROOT / "README.md", ROOT / "THIRD_PARTY.md"]
            + sorted((ROOT / "docs").glob("*.md"))
            + sorted((ROOT / "examples").rglob("*.md"))
            + sorted((ROOT / ".agents").rglob("*.md"))
        )
        pat = re.compile(r'(?:!?\[[^\]]*\]\(|href=|src=)[\"\']?([^\"\'\)\s>]+)')
        headings_cache: dict[Path, set[str]] = {}
        errors: list[str] = []
        for f in files:
            text = f.read_text(encoding="utf-8-sig")
            for i, line in enumerate(text.splitlines(), 1):
                for m in pat.finditer(line):
                    raw = m.group(1)
                    if raw.startswith(("http://", "https://", "mailto:")):
                        continue
                    rel, _, anchor = raw.partition("#")
                    target = f if not rel else (f.parent / rel).resolve()
                    if not target.exists():
                        errors.append(f"MISSING {f.relative_to(ROOT)}:{i} -> {raw}")
                        continue
                    if anchor and target.suffix == ".md" and not re.fullmatch(r"L\d+(-L\d+)?", anchor):
                        if target not in headings_cache:
                            hs = [
                                re.sub(r"^#+\s*", "", ln)
                                for ln in target.read_text(encoding="utf-8-sig").splitlines()
                                if ln.startswith("#")
                            ]
                            headings_cache[target] = {_gh_slug(h) for h in hs}
                        if anchor.lower() not in headings_cache[target]:
                            errors.append(f"BAD ANCHOR {f.relative_to(ROOT)}:{i} -> {raw}")
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
