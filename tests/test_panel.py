from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from labpilot import inquiry
from labpilot.paired import audit
from labpilot.research_demo import panel_demo
from labpilot.research_view import scenario, write_brief
from labpilot.templates import matched_plan


class IndependentReview(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "study"
        plan = matched_plan("Does relevant memory help?", "memory")
        inquiry.start(self.folder, plan["question"], plan)
        inquiry.lock(self.folder)
        self.queue = inquiry.review_panel(self.folder, ["one", "two"])
        self.data = self.folder / "trials.csv"

    def reply(self, name, guess):
        request = self.folder / self.queue["requests"][name]
        packet = json.loads(request.read_text(encoding="utf-8"))
        self.assertFalse({"origin", "hypotheses", "gate", "decision"} & packet.keys())
        self.assertNotIn("trials.csv", str(packet))
        self.assertNotIn("predicts", packet["experiments"]["base"])
        response = packet["reply"]
        response.update(why="context", counterexample="no gain", control="placebo")
        response["predicts"].update(base=guess, matched="gain")
        path = request.with_name("reply.json")
        path.write_text(json.dumps(response), encoding="utf-8")
        return path

    def test_commitment_is_checked_before_reveal(self):
        path = self.reply("one", "gain")
        pending = inquiry.review_panel(self.folder, collect=True)
        self.assertEqual(pending["waiting"], ["two"])
        self.assertNotIn("replies", pending)
        self.assertNotIn("context", json.dumps(inquiry.snapshot(self.folder)["timeline"]))
        other = self.reply("two", "other")
        original = path.read_bytes()
        path.write_bytes(other.read_bytes())
        with self.assertRaisesRegex(ValueError, "任务"):
            inquiry.review_panel(self.folder, collect=True)
        self.reply("one", "other")
        with self.assertRaisesRegex(ValueError, "固定"):
            inquiry.review_panel(self.folder, collect=True)
        path.write_bytes(original)
        revealed = inquiry.await_panel(self.folder, 1)
        self.assertEqual(revealed["probe"], "base")
        self.assertEqual(revealed["checks"]["boundary"]["state"], "deferred")
        current = inquiry.snapshot(self.folder)
        self.assertEqual(scenario(current, "base", "gain")["would_challenge"], ["two"])
        self.assertEqual(inquiry.snapshot(self.folder), current)

    def test_real_measurement_and_reversal(self):
        self.reply("one", "gain")
        self.reply("two", "other")
        inquiry.review_panel(self.folder, collect=True)
        self.data.write_text("id,candidate,base,matched\nx,1,0,0\n", encoding="utf-8")
        for name in ("base", "matched"):
            inquiry.observe(self.folder, name)
        (self.folder / "note.md").write_text("safe", encoding="utf-8")
        inquiry.observe(
            self.folder, "boundary", outcome="pass", source="note.md", quote="safe", why="reviewed"
        )
        inquiry.conclude(self.folder, "Continue", "Small sample", "New trials")
        current = inquiry.snapshot(self.folder)
        checks = current["panel"]["checks"]
        self.assertEqual(checks["base"]["state"], "distinguished")
        self.assertEqual(checks["boundary"]["state"], "abstained")
        preview = scenario(current, "base", "other")
        self.assertEqual(preview["withdrawn"], ["boundary"])
        self.assertEqual(preview["gate"]["state"], "fail")
        self.assertEqual(preview["sensitivity"]["min_score_edits"], 1)
        self.assertEqual(inquiry.snapshot(self.folder)["gate"]["state"], "pass")
        self.assertEqual(inquiry.review_panel(self.folder, collect=True)["state"], "revealed")
        self.assertEqual(inquiry.snapshot(self.folder)["conclusion"]["statement"], "Continue")
        brief = self.folder / "brief.md"
        write_brief(current, brief, self.folder)
        self.assertIn("独立评审", brief.read_text(encoding="utf-8"))
        self.data.write_text("id,candidate,base,matched\nx,1,1,0\n", encoding="utf-8")
        stale = inquiry.snapshot(self.folder)
        self.assertIsNone(stale["conclusion"])
        self.assertIsNone(stale["panel"]["probe"])
        self.assertEqual(stale["panel"]["checks"]["base"]["state"], "stale")
        self.assertEqual(stale["panel"]["checks"]["boundary"]["state"], "stale")

    def test_close_after_observation_and_reject_old_task_on_revision(self):
        self.reply("one", "gain")
        prior = self.reply("two", "other").read_bytes()
        self.data.write_text("id,candidate,base,matched\nx,1,0,1\n", encoding="utf-8")
        inquiry.observe(self.folder, "base")
        self.assertEqual(inquiry.review_panel(self.folder)["state"], "closed")
        with self.assertRaisesRegex(ValueError, "观察"):
            inquiry.review_panel(self.folder, collect=True)
        path = self.folder / "plan.json"
        plan = json.loads(path.read_text(encoding="utf-8"))
        plan["scope"] = "new cohort"
        path.write_text(json.dumps(plan), encoding="utf-8")
        inquiry.lock(self.folder, "new sample")
        self.assertNotIn("panel", inquiry.snapshot(self.folder))
        queue = inquiry.review_panel(self.folder, ["one", "two"])
        self.assertTrue(queue["previous_observations"])
        (self.folder / queue["requests"]["two"]).with_name("reply.json").write_bytes(prior)
        with self.assertRaisesRegex(ValueError, "任务"):
            inquiry.review_panel(self.folder, collect=True)

    def test_archived_exchange_and_single_table_agree(self):
        case = self.folder / "case"
        view = panel_demo(case)
        self.assertEqual(view["panel"]["checks"]["short"]["state"], "unresolved")
        self.assertEqual(scenario(view, "short", "gain")["panel_state"], "both_challenged")
        preview = scenario(view, "boost", "gain")
        self.assertEqual(preview["state"], "reframe")
        self.assertEqual(preview["would_challenge"], [])
        result = audit(case / "paired.csv", "boost", "original", 1000, "1")
        self.assertEqual(result["criterion"]["sensitivity"], preview["sensitivity"])
        self.assertEqual(preview["sensitivity"]["min_score_edits"], 5)
        tied = audit(case / "paired.csv", "boost", "original", 1000, "0.6")
        self.assertFalse(tied["criterion"]["passed"])
        self.assertEqual(tied["criterion"]["minimum_net"], 7)
        self.assertEqual(inquiry.snapshot(case)["revision"], view["revision"])
