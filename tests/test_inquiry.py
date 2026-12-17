from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from labpilot import inquiry
from labpilot.research_view import render, render_diff, write_brief
from labpilot.templates import matched_plan


class InquiryTests(unittest.TestCase):
    def test_three_way_band_and_brief_and_atomic_save(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td) / "study"
            plan = {
                "question": "Does method X help?",
                "decision": "Adopt only on clear gain.",
                "scope": "Paired validation split.",
                "origin": "Unit test.",
                "prior_work": [
                    {"source": "https://example.org/p1", "finding": "Baseline", "gap": "Ours"}
                ],
                "hypotheses": {"helps": "Helps", "hurts": "Hurts or flat"},
                "experiments": {
                    "main": {
                        "action": "Compare delta",
                        "mode": "analyze",
                        "outcomes": {"harm": "Worse", "uncertain": "Inconclusive", "gain": "Better"},
                        "predicts": {
                            "helps": ["gain", "uncertain"],
                            "hurts": ["harm", "uncertain"],
                        },
                        "read": {
                            "path": "result.json",
                            "pointer": "/delta",
                            "low": -2,
                            "high": 2,
                            "below": "harm",
                            "between": "uncertain",
                            "above": "gain",
                        },
                    },
                    "note": {
                        "action": "Check qualitative note",
                        "mode": "read",
                        "outcomes": {"ok": "Verified", "bad": "Flawed"},
                        "predicts": {"helps": "*", "hurts": "*"},
                    },
                },
            }
            inquiry.start(folder, plan["question"], plan)
            inquiry.lock(folder)
            history_dir = folder / "history"
            self.assertFalse(list(history_dir.glob("*.pending")))
            self.assertFalse((history_dir / ".writing").exists())

            # Value inside [low, high] -> uncertain (keeps both hypotheses).
            (folder / "result.json").write_text('{"delta": 2}\n', encoding="utf-8")
            inquiry.observe(folder, "main")
            snap = inquiry.snapshot(folder)
            self.assertEqual(snap["facts"]["main"]["outcome"], "uncertain")
            self.assertEqual(snap["live"], ["helps", "hurts"])

            # Value > high -> gain (challenges hurts).
            (folder / "result.json").write_text('{"delta": 5}\n', encoding="utf-8")
            inquiry.observe(folder, "main", why="Updated result after fixing seed")
            snap = inquiry.snapshot(folder)
            self.assertEqual(snap["facts"]["main"]["outcome"], "gain")
            self.assertEqual(snap["live"], ["helps"])

            # Qualitative quote with ideographic space U+3000 succeeds.
            (folder / "note.md").write_text("结论\u3000核对无误\n", encoding="utf-8")
            inquiry.observe(
                folder,
                "note",
                outcome="ok",
                source="note.md",
                quote="结论\u3000核对无误",
                why="Checked directly",
            )
            inquiry.conclude(
                folder,
                "Keep as candidate with caveat.",
                "Only on toy split.",
                "Re-test on out-of-domain tasks.",
            )
            snap = inquiry.snapshot(folder)
            brief_path = folder / "brief.md"
            write_brief(snap, brief_path, folder.resolve())
            brief_text = brief_path.read_text(encoding="utf-8")
            self.assertIn("[result.json · 第 1 行](result.json#L1)", brief_text)
            self.assertNotIn("\\`", brief_text.splitlines()[2])

    def test_paired_csv_stats_and_upstream_invalidation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td) / "mem"
            plan = matched_plan("Does memory help?", "memory")
            inquiry.start(folder, plan["question"], plan)
            inquiry.lock(folder)
            rows = ["id,candidate,base,matched"]
            for i in range(10):
                rows.append(f"t{i},1,0,0")
            for i in range(10, 12):
                rows.append(f"t{i},0,1,1")
            (folder / "trials.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
            inquiry.observe(folder, "base")
            inquiry.observe(folder, "matched")
            (folder / "stress.md").write_text("stale tasks passed\n", encoding="utf-8")
            inquiry.observe(
                folder,
                "boundary",
                outcome="pass",
                source="stress.md",
                quote="stale tasks passed",
                why="No regressions",
            )
            snap = inquiry.snapshot(folder)
            paired = snap["facts"]["base"]["paired"]
            self.assertEqual(paired["gains"], 10)
            self.assertEqual(paired["losses"], 2)
            self.assertAlmostEqual(paired["net_pp"], 100.0 * 8 / 12, places=6)
            self.assertAlmostEqual(paired["mcnemar_p"], 0.03857421875, places=8)
            self.assertIn("McNemar", render(snap))

            # Changing trials.csv suspends base, matched, and dependent boundary.
            rows.append("t12,0,1,0")
            (folder / "trials.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
            snap = inquiry.snapshot(folder)
            self.assertEqual(snap["state"], "review")
            self.assertEqual(snap["facts"]["boundary"]["state"], "upstream")

    def test_plan_diff_and_memory_relevance(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            folder = root / "s1"
            plan = matched_plan("编程智能体记忆效果", "memory")
            inquiry.start(folder, plan["question"], plan)
            inquiry.lock(folder)
            info = inquiry.diff_plan(folder)
            self.assertFalse(info["changed"])
            self.assertIn("无改动", render_diff(info))

            edited = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
            edited["scope"] = "Updated scope"
            edited["hypotheses"]["extra"] = "Extra hypothesis"
            for exp in edited["experiments"].values():
                exp["predicts"]["extra"] = "*"
            (folder / "plan.json").write_text(json.dumps(edited), encoding="utf-8")
            info = inquiry.diff_plan(folder)
            self.assertTrue(info["changed"])
            self.assertIn("scope", info["fields"])
            self.assertEqual(info["hypotheses"]["added"], ["extra"])

            inquiry.lock(folder, "Add extra rival")
            (folder / "trials.csv").write_text(
                "id,candidate,base,matched\nq1,1,0,0\n", encoding="utf-8"
            )
            inquiry.observe(folder, "base")
            inquiry.conclude(
                folder,
                "需要单独排查蒸馏延迟。",
                "仅限当前样例。",
                "更换量化后端后重测。",
            )
            # Generic Chinese stopwords should not create spurious hits.
            self.assertEqual(inquiry.relevant(root, "如何是否可以？"), [])
            # Conclusion text is indexed and found.
            hits = inquiry.relevant(root, "蒸馏延迟")
            self.assertEqual([h["study"] for h in hits], ["s1"])


if __name__ == "__main__":
    unittest.main()
