"""Boundary checks for the public workflow. All reviewer responses here are fixtures."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from labpilot import catalog, discovery, execution, inquiry, manuscript, reviewers

ROOT = Path(__file__).resolve().parents[1]


class Workflow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root / "study"

    def start(self):
        proposal = discovery.discover("Compare methods", method="A", baseline="B", metric="hits")
        plan = proposal["draft"]
        plan["experiments"]["contrast"]["read"]["path"] = "@run"
        inquiry.start(self.folder, plan["question"], plan)
        inquiry.lock(self.folder)

    def test_only_reviewed_notes_and_comparable_corners(self):
        path = self.root / "leads.jsonl"
        catalog.save_rows(
            path, [{"id": "x", "title": "An abstract about retrieval", "text": "reading lead"}]
        )
        result = discovery.discover("retrieval", library=path)
        self.assertEqual(result["leads"]["matches"][0]["id"], "x")
        self.assertEqual(result["draft"]["prior_work"], [])
        notes = []
        for a, b, c in [
            ("a", "b", "same"),
            ("A", "b", "same"),
            ("a", "B", "same"),
            ("A", "B", "different"),
        ]:
            notes.append(
                catalog.read_note(
                    path,
                    "x",
                    "Table 1",
                    "observation",
                    "scope limit",
                    stratum=c,
                    factors={"one": a, "two": b},
                )
            )
        gaps = discovery.missing_cells(notes)
        self.assertEqual([g["missing"] for g in gaps], [{"one": "A", "two": "B"}])
        notes[-1]["stratum"] = "same"
        self.assertEqual(discovery.missing_cells(notes), [])

    def test_failed_run_is_not_evidence_and_changed_input_reopens_a_draft(self):
        self.start()
        script = self.folder / "analyze.py"
        data = self.folder / "a.txt"
        data.write_text("2", encoding="utf-8")
        script.write_text("print('not valid JSON')", encoding="utf-8")
        bad = execution.execute(self.folder, "contrast", script, [data], observe=True)
        self.assertEqual(bad["status"], "invalid")
        with self.assertRaises(ValueError):
            inquiry.observe(self.folder, "contrast", run_id=bad["id"])
        script.write_text(
            'import sys, json\nprint(json.dumps({"delta":int(open(sys.argv[1]).read())}))',
            encoding="utf-8",
        )
        result = execution.execute(self.folder, "contrast", script, [data], observe=True)
        self.assertEqual(result["value"], 2)
        inquiry.conclude(self.folder, "Limited result", "No transfer", "New data")
        prose = self.folder / "notes.md"
        prose.write_text(
            "## 结果\nBound {{contrast.value}}. Literal \\input{file}.", encoding="utf-8"
        )
        out = self.root / "draft"
        manuscript.generate(self.folder, out, prose=prose)
        self.assertTrue(manuscript.check(self.folder, out)["ok"])
        self.assertNotIn("\\input{file}", (out / "paper.tex").read_text(encoding="utf-8"))
        data.write_text("3", encoding="utf-8")
        report = manuscript.check(self.folder, out)
        self.assertEqual(report["affected_experiments"], ["contrast"])
        self.assertIn("实验结果", report["affected_sections"])
        self.assertIsNone(inquiry.snapshot(self.folder)["conclusion"])
        with self.assertRaises(ValueError):
            manuscript.generate(self.folder, self.root / "second")

    def test_parallel_local_fixtures_abstention_and_incomplete_panel(self):
        self.start()
        fixture = self.root / "fixture.py"
        fixture.write_text(
            'import json,sys\np=json.load(sys.stdin)\nr=p["reply"]\n'
            'r.update(why="test only",control="held out",counterexample="reversal")\n'
            'r["predicts"]["contrast"]={"left":"up","right":"down","other":"*"}[p["reviewer"]]\n'
            "print(json.dumps(r))\n",
            encoding="utf-8",
        )
        names = ["left", "other", "right"]
        a = reviewers.run_workers(self.folder, {"left": str(fixture), "other": str(fixture)}, names)
        self.assertEqual(a["waiting"], ["right"])
        self.assertNotIn("replies", a)
        result = reviewers.run_workers(self.folder, {"right": str(fixture)})
        row = result["checks"]["contrast"]
        self.assertEqual(row["abstain"], ["other"])
        self.assertEqual(len(row["pairs"]), 1)
        self.assertEqual(row["state"], "open")
        self.assertEqual(result["probe"], "contrast")
        with self.assertRaises(ValueError):
            inquiry.close_panel(self.folder, "already revealed")
        second = self.root / "second"
        plan = inquiry.snapshot(self.folder)["plan"]
        inquiry.start(second, plan["question"], plan)
        inquiry.lock(second)
        inquiry.review_panel(second, names)
        self.assertEqual(inquiry.close_panel(second, "peer unavailable")["state"], "closed")
        with self.assertRaises(ValueError):
            inquiry.review_panel(second, collect=True)

    def test_published_draft_and_script_binding(self):
        case = ROOT / "examples" / "fourth-cell"
        self.assertTrue(manuscript.check(case / "study", case / "manuscript")["ok"])
        manifest = json.loads((case / "manuscript" / "evidence.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["facts"]["contrast"]["value"], 5)
