# Turn one question into an inquiry

Use the Skill's local launcher for `labpilot`. Stay in the user's project. For a discussion-only request use the design in chat. The host model does the literature review and scientific reasoning. The CLI checks declared predictions, evidence and revisions.

## Start with no data

```bash
labpilot ask "Does relevant memory help our coding agent?" --template memory --json
```

Use a template only if applicable. `memory` compares relevant history against no extra history and length-matched displaced history. `debate` compares peer discussion against initial voting and matched self-revision. `rag` compares retrieved context against no context and matched unrelated passages. Every template is a proposal. Read and adapt its assumptions to the actual setup. Do not report template references as papers you have read.

- Add `--library papers.jsonl` for titles and abstracts, or `--library notes` to search top-level Markdown and TXT files. This search uses SQLite FTS5 locally. Use `--query "specific terms"` in the corpus language. For explicit remote metadata search, missing combinations, trusted Python execution or paper generation see [workflow.md](workflow.md).
- Add `--memory .labpilot` to look up the direct child inquiries. Check the returned scope, limits and reopening criteria. Read the matched inquiry before applying its lesson. Overlapping words are leads only.
- Optional `--context` arguments accept EvoScientist search_observations result JSON, one CORAL attempts directory, autoresearch results.tsv, trainer_state.json or a W&B get_run_history_tool JSON object. These suggest confounds. Verify conditions and provenance. Use `--metric eval_loss` or the actual metric. Join training steps only for a verified same run. Never treat sampled history as complete.
- For a saved study add `--save-to .labpilot/topic`, using a new folder. Edit the resulting plan.json with native tools. With no template, supply the design yourself. The researcher should not have to operate the CLI.
- If no suitable documents are available, leave prior_work empty and specify the missing literature check. Prefer primary methods, counterevidence and executable baselines. Keep method design distinct from any confirmed novelty claim.

## Write your own plan

Below is an intentionally small example. The effects, threshold and predicted directions are assumptions for design, not data. Replace them with real domain judgments. When an observable is noisy, specify a justified uncertainty region and use categorical outcomes such as `gain`, `uncertain`, `harm`. Let multiple explanations predict `uncertain`. Never decide on a point estimate alone when the user's claim needs uncertainty estimates.

```json
{
  "question": "Will related examples help more than equally long unrelated examples?",
  "scope": "New tasks with the same model, input budget, examples per task and scoring procedure.",
  "decision": "Consider a follow-up only if the predeclared comparison favors related examples.",
  "origin": "Agent proposal. Label data already seen and the source of each assumption.",
  "prior_work": [],
  "hypotheses": {
    "transfer": "Examples convey task-specific information that should change the result.",
    "length": "Extra context is sufficient, so matching its length removes the difference."
  },
  "experiments": {
    "swap": {
      "mode": "analyze",
      "action": "Compare paired success using relevant versus unrelated examples of equal length.",
      "outcomes": {"gain": "Clear gain", "uncertain": "Insufficient resolution", "other": "No gain by the declared criterion"},
      "predicts": {"transfer": ["gain", "uncertain"], "length": ["other", "uncertain"]},
      "read": {"path": "result.json", "pointer": "/contrast"}
    }
  }
}
```

- Use 2–20 hypotheses and 1–32 experiments. Use short lowercase ASCII IDs, beginning with a letter. Keep text fields single-line. Each entry in `prior_work` has `source`, `finding` and `gap`. Use stable URLs or reviewed paths.
- Modes are `read`, `analyze`, `run`. Declare 2–12 outcomes per test. Each prediction is an outcome ID, a list or `"*"` for any. If the same observation undermines all rivals, investigate omissions.
- `requires` lists prerequisite experiment IDs. `when` maps prerequisite IDs to required observed outcomes. `required: true` keeps a check on the agenda even when only one rival remains. Optional top-level `gate` specifies `need` (all named experiment outcomes must match), `pass` and `fail` (action texts). A failed gate can settle an adoption decision while a mechanistic question remains open.
- `read` can bind a categorical JSON pointer as above. For a binary numeric split add `"threshold": 0, "above": "gain", "otherwise": "other"` with exactly two outcomes (above means strictly greater). For a three-way neutral/uncertain band add `"low": -5, "high": 5, "below": "harm", "between": "uncertain", "above": "gain"` with `low <= high` and exactly three outcomes (`value < low`, `low <= value <= high`, `value > high`). For a binary CSV replace `pointer` with `"candidate": "candidate", "reference": "base"` and optionally `"expected": 500`. CSVs need unique IDs and 0/1 scores; the numeric value is the paired net count (`gains - losses`), and the saved metadata also reports `net_pp` and the exact two-sided McNemar p-value (`mcnemar_p`). All paths are relative to the study folder. Retain raw material separately. Never invent an outcome or write a hypothetical result into an evidence file.
- Omit `read` to bind a qualitative judgment to a unique literal quote and an explicit rationale. Do not mistake an author's interpretation for automated verification.

## Work through a decision

Use `DIR` for the chosen local folder. Obtain independent criticism before seeing results when practical. The blind file excludes predictions and evidence fields, but examine the free text for inadvertent hints. Never ask the user to run extra agents by default.

```bash
labpilot plan DIR --json
labpilot plan DIR --diff
labpilot plan DIR --blind DIR/review-request.md
labpilot plan DIR --lock
labpilot next DIR --if swap=uncertain
labpilot next DIR --json
```

The selector considers needed checks, worst-case eliminations, disjoint rival pairs, and required checks. Ties use the mean fraction of outcomes exclusive to one rival in each pair, the number of pairs with exclusive outcomes on both sides, constrained rivals, then lower-cost work. Rejecting all explanations together gives no discrimination between them. This is qualitative. Never report these fractions as probabilities. For independent predictions see [panel.md](panel.md).

After obtaining the agreed result, use the appropriate command.

```bash
labpilot observe DIR swap
labpilot observe DIR qualitative-id --outcome outcome-id --source note.md --quote "unique literal" --because "why it meets the criterion"
labpilot next DIR --json
labpilot conclude DIR "bounded judgment" --limit "where this fails" --reopen "an observation that would change it"
labpilot next DIR --brief DIR/handoff.md
```

For a changed measurement, inspect the new source and use `observe DIR ID --because "reason"`. Revisit affected descendants. For a changed design, edit plan.json then `plan DIR --lock --because "reason"`. This starts a new version without silently carrying earlier measurements forward. Rebinding previously seen observations is retrospective. Current judgments are separate from the historical timeline. Use `next` before relying on any old handoff. Keep inquiry files, raw results and generated connection settings private.

With a matching read-only MCP server use `labpilot_inquiry`, `labpilot_what_if(experiment, outcome)`, and `labpilot_paper_status`. They take no filesystem paths and cannot write observations. A study or desk server has a different role. A preview on a measured experiment temporarily removes dependent observations. For binary paired tables report any `min_score_edits` as the minimum possible count of differing score cells at fixed sample size. Never claim those scores are wrong.
