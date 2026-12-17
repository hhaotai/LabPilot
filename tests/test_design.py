from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path

from labpilot.design import _gate, decide, validate_plan
from labpilot.templates import matched_plan

ROOT = Path(__file__).resolve().parents[1]


def _base_plan() -> dict:
    return {
        "question": "q",
        "decision": "d",
        "scope": "s",
        "origin": "o",
        "hypotheses": {"h1": "first", "h2": "second"},
        "experiments": {
            "a": {
                "action": "run a",
                "mode": "analyze",
                "outcomes": {"win": "w", "lose": "l"},
                "predicts": {"h1": "win", "h2": "lose"},
            }
        },
    }


class DesignTests(unittest.TestCase):
    def test_templates_are_valid(self) -> None:
        for name in ("memory", "debate", "rag"):
            plan = matched_plan(f"Test {name}?", name)
            validate_plan(plan)
            decision = decide(plan, {})
            self.assertEqual(decision["next"], "base")

    def test_scidocs_protocol_hashes_unchanged(self) -> None:
        expected = {
            "examples/scidocs/plan.json": (
                "1e39c0d8ac1e611d1a5615af36a5b47df95c9ec61e285656b307c39ffe0ab8b7"
            ),
            "examples/scidocs/PROTOCOL.md": (
                "1c355d87d54baee29caff8f1925f2e3fb90509d72d5ca0aaa65b4fb2f8a6d044"
            ),
        }
        for rel, digest in expected.items():
            actual = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
            self.assertEqual(actual, digest, rel)
        validate_plan(json.loads((ROOT / "examples/scidocs/plan.json").read_text(encoding="utf-8")))

    def test_gate_requires_transitive_when_in_validation(self) -> None:
        plan = _base_plan()
        plan["experiments"]["b"] = {
            "action": "b",
            "mode": "read",
            "requires": ["a"],
            "when": {"a": "win"},
            "outcomes": {"ok": "o", "no": "n"},
            "predicts": {"h1": "*", "h2": "*"},
        }
        plan["experiments"]["c"] = {
            "action": "c",
            "mode": "read",
            "requires": ["b"],
            "outcomes": {"ok": "o", "no": "n"},
            "predicts": {"h1": "*", "h2": "*"},
        }
        plan["gate"] = {"need": {"c": "ok"}, "pass": "go", "fail": "stop"}
        with self.assertRaises(ValueError):
            validate_plan(plan)

        # Defense in depth: _gate never stays pending when a required test is skipped.
        self.assertEqual(_gate(plan, {"a": "lose"}, {"b", "c"})["state"], "fail")

        plan["gate"]["need"]["a"] = "win"
        validate_plan(plan)
        res = decide(plan, {"a": "lose"})
        self.assertEqual(res["skipped"], ["b", "c"])
        self.assertEqual(res["gate"]["state"], "fail")

    def test_three_way_band_validation(self) -> None:
        plan = _base_plan()
        plan["experiments"]["a"] = {
            "action": "band",
            "mode": "analyze",
            "outcomes": {"harm": "h", "uncertain": "u", "gain": "g"},
            "predicts": {"h1": ["gain", "uncertain"], "h2": ["harm", "uncertain"]},
            "read": {
                "path": "result.json",
                "pointer": "/delta",
                "low": -5,
                "high": 5,
                "below": "harm",
                "between": "uncertain",
                "above": "gain",
            },
        }
        validate_plan(plan)

        bad_order = json.loads(json.dumps(plan))
        bad_order["experiments"]["a"]["read"]["low"] = 10
        with self.assertRaises(ValueError):
            validate_plan(bad_order)

        bad_mix = json.loads(json.dumps(plan))
        bad_mix["experiments"]["a"]["read"]["threshold"] = 0
        with self.assertRaises(ValueError):
            validate_plan(bad_mix)

        # Degenerate low == high is allowed (exact match falls in between).
        eq_band = json.loads(json.dumps(plan))
        eq_band["experiments"]["a"]["read"]["low"] = 0
        eq_band["experiments"]["a"]["read"]["high"] = 0
        validate_plan(eq_band)

    def test_rejecting_every_rival_does_not_distinguish_them(self) -> None:
        plan = _base_plan()
        outcomes = {"gain": "g", "uncertain": "u", "loss": "l"}
        test = {"action": "compare", "mode": "analyze", "outcomes": outcomes}
        positive = ["gain", "uncertain"]
        negative = ["loss", "uncertain"]
        for left, right in ((positive, negative), (negative, positive)):
            experiments = {
                "bait": {**test, "predicts": {"h1": "gain", "h2": "gain"}},
                "same": {**test, "predicts": {"h1": positive, "h2": positive}},
                "split": {**test, "predicts": {"h1": left, "h2": right}},
            }
            for order in (experiments, reversed(experiments)):
                plan["experiments"] = {k: experiments[k] for k in order}
                result = decide(plan, {})
                self.assertEqual(result["next"], "split")
                self.assertEqual(
                    [r["exclusive_fraction"] for r in result["ranking"]], [2 / 3, 0, 0]
                )
            self.assertEqual(decide(plan, {"same": "loss"})["state"], "reframe")

    def test_ranking_breaks_ties_for_uncertain_outcomes(self) -> None:
        plan = _base_plan()
        plan["experiments"] = {
            "weak": {
                "action": "weak test",
                "mode": "analyze",
                "outcomes": {"ok": "ok", "rare": "rare"},
                "predicts": {"h1": "*", "h2": "ok"},
            },
            "strong_uncertain": {
                "action": "three-way test",
                "mode": "analyze",
                "outcomes": {"gain": "g", "uncertain": "u", "harm": "h"},
                "predicts": {"h1": ["gain", "uncertain"], "h2": ["harm", "uncertain"]},
            },
        }
        decision = decide(plan, {})
        self.assertEqual(decision["next"], "strong_uncertain")


if __name__ == "__main__":
    unittest.main()
