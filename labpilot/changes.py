"""Separate evidence changes, rule changes and unverified environmental drift."""

from __future__ import annotations

from collections import Counter

from .analysis import analyze
from .study import fingerprint

SIGNALS = ("doc", "target", "prompt", "request", "response")


def watch_changes(before: list[dict], after: list[dict]) -> list[dict]:
    left = {fingerprint(row["spec"]): row for row in before}
    right = {fingerprint(row["spec"]): row for row in after}
    changes = []
    for key in sorted(left.keys() | right.keys()):
        old, new = left.get(key), right.get(key)
        spec = (old or new)["spec"]
        if not old or not new:
            status = "watch_added" if new else "watch_removed"
        elif new.get("error") or old.get("error"):
            status = "unavailable"
        elif new["active"] != old["active"]:
            status = "branch_switched"
        elif new == old:
            continue
        elif not new["active"]:
            status = "inactive_branch"
        elif "pointer" in spec and new["selected_sha256"] == old["selected_sha256"]:
            status = "outside_pointer"
        else:
            status = "changed"
        changes.append(
            {
                "spec": spec,
                "status": status,
                "blocks": status not in ("inactive_branch", "outside_pointer"),
                "old": old,
                "new": new,
            }
        )
    return changes


def run_changes(old: dict, new: dict) -> dict:
    """Count all deltas, retaining a bounded witness list. IDs are unique per run."""
    counts = Counter()
    unknown = Counter()
    witnesses = []
    changed_files = []
    for side, left, right in zip(("a", "b"), old["runs"], new["runs"]):
        if left["sha256"] != right["sha256"]:
            changed_files.append(side)
        before, after = left["items"], right["items"]
        for key in sorted(before.keys() | after.keys()):
            a, b = before.get(key), after.get(key)
            if a is None or b is None:
                changes = ["added" if b else "removed"]
            else:
                changes = []
                for name in (*SIGNALS, "score", "group"):
                    if a.get(name) != b.get(name):
                        changes.append(name)
                    if a.get(name) is None or b.get(name) is None:
                        unknown[name] += 1
            counts.update(changes)
            if changes and len(witnesses) < 8:
                witnesses.append(
                    {
                        "id": key,
                        "side": side,
                        "changed": changes,
                        "old_line": a and a["line"],
                        "line": b and b["line"],
                        "old_score": a and a["score"],
                        "score": b and b["score"],
                    }
                )

    fixed = not any(counts[k] for k in ("added", "removed", *SIGNALS))
    return {
        "changed_files": changed_files,
        "counts": dict(counts),
        "unknown": dict(unknown),
        "examples": witnesses,
        "fixed_outputs_verified": fixed and not unknown,
    }


def compare(old: dict, new: dict, current: dict) -> dict:
    prior = old["evidence"]
    old_spec = prior["spec"]
    spec = new["spec"]
    fields = ("question", "scope", "hypothesis", "alternative", "falsifier", "rule")
    changed = [k for k in fields if old_spec.get(k) != spec.get(k)]
    if old_spec["measure"].get("replay") != spec["measure"].get("replay"):
        changed.append("replay")
    if any(
        old_spec["measure"].get(k) != spec["measure"].get(k)
        for k in (old_spec["measure"].keys() | spec["measure"].keys()) - {"replay"}
    ):
        changed.append("measure")
    for k in ("name", "path"):
        if [r[k] for r in old_spec["runs"]] != [r[k] for r in spec["runs"]]:
            changed.append("runs." + k)

    # Two-by-two counterfactual. Holding each set of observations fixed makes a
    # change in the reporting rule distinguishable from a change in observations.
    baseline = old["assessment"]
    held = analyze(prior, spec["rule"])
    original_rule_now = analyze(new, old_spec["rule"])

    def cell(report):
        view = report[report["weight"]]
        return {
            "gap_pp": view["gap_pp"],
            "status": report["status"],
            "bounds_pp": view["bounds_pp"],
        }

    table = {
        "old_old": cell(baseline),
        "old_new": cell(held),
        "new_old": cell(original_rule_now),
        "new_new": cell(current),
    }
    return {
        "spec_fields": changed,
        "watch": watch_changes(prior["watch"], new["watch"]),
        "runs": run_changes(prior, new),
        "matrix": table,
        "rule_changes_old_decision": baseline["status"] != held["status"],
        "observations_change_new_decision": held["status"] != current["status"],
        "decision_changed": baseline["status"] != current["status"],
    }
