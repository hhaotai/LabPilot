[![LabPilot · Two models change in opposite directions on the same question](assets/labpilot.svg)](../examples/rounds/REPORT.md#证据回查)

<p align="center">
  <strong>You reran the experiment. Which sentence in the paper needs to change?</strong><br>
  Trace a number, find a counterexample and bring the evidence into your next session.
</p>
<p align="center">
  <a href="https://github.com/hhaotai/LabPilot/releases/download/v0.3.0/labpilot-codex-0.3.0.zip"><img src="assets/codex.svg" width="142" alt="Download the Codex skill"></a>&nbsp;
  <a href="https://github.com/hhaotai/LabPilot/releases/download/v0.3.0/labpilot-claude-0.3.0.zip"><img src="assets/claude.svg" width="178" alt="Download the Claude Code skill"></a>
</p>
<p align="center">
  <a href="../README.md">中文</a> ·
  <a href="../examples/rounds/REPORT.md">Case study</a> ·
  <a href="../examples/rounds/protocol.json">Protocol</a> ·
  <a href="../examples/rounds/NOTICE.md">Attribution</a>
</p>

Extract the ZIP into a trusted project root. Look for `.agents/skills/labpilot/SKILL.md` in Codex or `.claude/skills/labpilot/SKILL.md` in Claude Code. Keep any local edits to an existing skill. Open a fresh session. The portable skill needs Python 3.10+ and includes the data and source code for an offline example. No additional model key, MCP setup or training job is needed.

```text
Use $labpilot to review the bundled draft. Cite the lines and rewrite the two claims.
```

In Claude Code, start with `/labpilot`. To try your own work, ask the agent to check a particular result in your manuscript against the corresponding field in a JSON file and name the denominator. The agent picks the relevant fields. LabPilot reconciles the numbers and can save references for future review.

## What an evidence check catches

The [practice draft](../examples/rounds/draft.md) was written for this demo. Its two checks are specified in advance. The [DebateLedger](https://huggingface.co/datasets/XINLI1997/DebateLedger) records are public research data.

- **A count changed.** The plan called for 900 GSM8K debates. The [data receipt](../examples/rounds/data/receipt.json#L98) lists 899. The Qwen3-4B group lacks `gsm8k_494` relative to the other two groups. The reason is unknown.
- **A subgroup contradicts the claim.** Stop when all three round-two votes are present and agree. Compared with always taking round three, the rule gains nine correct outcomes overall on the main MMLU-Pro panel but loses four on Qwen3-4B. Compare a [missed correction](../examples/rounds/data/mmlu-pro.csv#L4611) with an [avoided error](../examples/rounds/data/mmlu-pro.csv#L4706).

[![Corrections versus regressions, by round](assets/rounds.svg)](../examples/rounds/REPORT.md)

The six-model panel has 6,925 debates across 2,161 question IDs. The final round added 153 corrections and 131 regressions. The net gain is 0.32 percentage points with an approximate 95% interval of −0.15 to +0.79, using a delete-one-question jackknife. One model accounts for 32 net additional correct answers. The other five together lose ten.

The stopping rule would skip 4,831 third rounds (69.76%) on this panel. The change in accuracy is +0.13 percentage points, with an approximate 95% interval of −0.03 to +0.29. Another 400 MMLU-Pro and 899 GSM8K debates show no correctness changes, with 200 overlapping MMLU-Pro IDs and one planned GSM8K debate missing. This exploratory replay does not establish online savings, generalization or an improvement in agent performance.

```bash
git clone --depth 1 --branch v0.3.0 https://github.com/hhaotai/LabPilot.git
cd LabPilot
python -X utf8 -m labpilot demo rounds --save-to artifacts/rounds
python -X utf8 -m labpilot desk artifacts/rounds/desk.json --roots artifacts/rounds/roots.json --against artifacts/rounds/baseline.json --only early-stop
```

Use `--json` for structured results. To rebuild from 13 pinned upstream files, run `python scripts/reproduce_rounds.py --fetch` and `python scripts/render_rounds.py --check`. The reconstruction matches all 6,925 feature rows and 30 aggregate fields from the same logs. For your own rounds, supply a [CSV](../examples/rounds/README.md#使用自己的记录) to `labpilot rounds traces.csv`.

## Other examples from the checkout

```bash
python -m labpilot cite examples/debate/notes.md examples/debate/results.json --number "共有 {number} 题起始选项逐槽相同" --pointer /on/endpoints/r3_alpha/aligned/n
python -m labpilot desk examples/debate/desk.json --only starting-point
python -m labpilot demo --save-to artifacts/verified
python -m labpilot review artifacts/verified/study.json --weight macro --json
python -m labpilot inspect artifacts/verified/study.json --group mwaskom__seaborn --all
```

The first two LabPilot commands reconcile a [short research note](../examples/debate/notes.md) with [DebateLedger aggregates](../examples/debate/results.json). Use `cite` to check one number with no setup, or `desk` for previously declared questions. In two thinking-enabled Qwen3-8B logs, 124 of 200 questions had matching initial choices in all three slots. The arms agreed on correctness on 121 of those 124. The other three included two peer-only successes and one self-only success. Identical choices cannot establish identical drafts. Run `python scripts/debateledger.py --fetch` to verify four public logs against pinned checksums, compare recorded scores with Round 3 alphabetical ties and read the linked raw lines locally.

The other commands compare two selected [SWE-bench Verified submissions](../examples/verified/README.md). Across the same 500 issues, run A leads by 1.40 percentage points under equal issue weights. Under equal repository weights, B leads by 3.76 points. One particularly sensitive group has just two issues. A leave-one-group-out diagnostic changes the direction again. Choose the target population before generalizing. These are descriptive, post-hoc comparisons.

Core commands use the Python standard library. Human-readable reports are in Chinese. The JSON interface has English keys and status codes. The separate noncommercial SWE-bench example data stays in the source checkout. An installed wheel includes `labpilot demo rounds` and the synthetic `labpilot demo votes`.

## Connect a research project

For manuscript review across folders, create a [desk manifest](desk.md) and a separate trusted map of local roots. Bind JSON pointers, literal number patterns, quotes or file hashes. Use `labpilot desk desk.json --roots roots.json --pin baseline.json`, then substitute `--against baseline.json` on subsequent reviews. Add `--connect codex` or `--connect claude` to the review command to create a scoped read-only MCP connection. The host can call `labpilot_questions` and `labpilot_claim`. Claims are authored interpretations. The software checks only their declared evidence. Keep all private records and generated client settings outside public source control.

For a paired binary evaluation, use a study manifest.

```bash
python -m pip install -e ".[mcp]"
labpilot install-skill /path/to/project
cd /path/to/project
labpilot init a.csv b.csv --metric resolved --expected 500
# Set the real question, scope, margin and dependencies in study.json.
labpilot record study.json
labpilot connect study.json
```

Use `--client claude` on both setup commands for Claude Code. The MCP service is read-only and bound to one study. Restart your trusted project session. Try this question.

> Use $labpilot to check whether our original comparison still holds under equal group weights. Cite the original rows, separate the observation from the proposed explanation and tell me what would change your recommendation. Do not run inference.

The paired analyzer expects a binary score, a unique ID per arm, and optional groups. The controls planner handles two changed factors under declared, matched validation conditions. Neither estimates a causal effect. See the [method notes](methods.md), [integration guide](clients.md) and [third-party terms](../THIRD_PARTY.md).
