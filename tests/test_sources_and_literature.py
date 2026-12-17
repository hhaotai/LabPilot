from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from labpilot.cite import citation
from labpilot.literature import reading_list, terms
from labpilot.study import label


class SourcesAndLiteratureTests(unittest.TestCase):
    def test_label_whitespace_and_control_rules(self) -> None:
        self.assertEqual(label("甲\u3000乙", "q"), "甲\u3000乙")
        self.assertEqual(label("a\u00a0b", "q"), "a\u00a0b")
        with self.assertRaises(ValueError):
            label("a\tb", "q")
        self.assertEqual(label("a\tb", "q", allow_tab=True), "a\tb")
        for bad in ("", "   ", "\u3000", "a\nb", "a\rb", "a\x00b", "a\u202eb"):
            with self.assertRaises(ValueError, msg=repr(bad)):
                label(bad, "q", allow_tab=True)

    def test_cite_supports_tsv_tab_and_fullwidth_space(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            draft = root / "notes.md"
            draft.write_text("结果\u3000col\t42\tunits\n", encoding="utf-8")
            report = root / "res.json"
            report.write_text('{"n": 42}\n', encoding="utf-8")
            desk = citation(draft, report, "结果\u3000col\t{number}\tunits", "/n")
            res = desk.capture()
            self.assertFalse(res["needs_review"])
            self.assertEqual(res["checks"], {"total": 1, "matched": 1})

    def test_literature_jsonl_blank_lines_and_stopwords(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            jsonl = root / "papers.jsonl"
            jsonl.write_text(
                '{"id": "p1", "title": "Memory\u00a0Update", "abstract": "hello"}\n'
                "\n"
                '{"id": "p2", "title": "中文\u3000检索", "text": "world"}\n\n',
                encoding="utf-8",
            )
            res = reading_list(jsonl, "memory update", 5)
            self.assertEqual(res["papers"], 2)
            self.assertEqual(res["matches"][0]["id"], "p1")

            broken = root / "broken.jsonl"
            broken.write_text('{"id":"1","title":"ok"}\nnot-json\n', encoding="utf-8")
            with self.assertRaises(ValueError) as ctx:
                reading_list(broken, "ok", 5)
            self.assertIn("broken.jsonl:2", str(ctx.exception))

        self.assertEqual(terms("如何 是否 可以 能否"), [])
        self.assertIn("检索", terms("论文检索"))
        # English-only mode must remain independent of Chinese stopwords.
        self.assertEqual(terms("The Memory Update via Retrieval", english=True), [
            "memory",
            "update",
            "retrieval",
        ])


if __name__ == "__main__":
    unittest.main()
