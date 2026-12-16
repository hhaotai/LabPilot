# LabPilot · Which conclusion survives a change of protocol?

A research companion for Codex and Claude Code. Preserve the original question, revisit evidence by item ID and suggest the smallest observation that can change a decision. The host agent keeps its own tools for reading code, reasoning and acting.

## Run locally

```bash
git clone https://github.com/hhaotai/LabPilot.git
cd LabPilot
python -m labpilot cite examples/debate/notes.md examples/debate/results.json --number "共有 {number} 题起始选项逐槽相同" --pointer /on/endpoints/r3_alpha/aligned/n
python -m labpilot desk examples/debate/desk.json --only starting-point
python -m labpilot demo --save-to artifacts/verified
python -m labpilot review artifacts/verified/study.json --weight macro --json
python -m labpilot inspect artifacts/verified/study.json --group mwaskom__seaborn --all
```

The first two LabPilot commands reconcile a [short research note](../examples/debate/notes.md) with [DebateLedger aggregates](../examples/debate/results.json). Use `cite` to check one number with no setup, or `desk` for previously declared questions. In two thinking-enabled Qwen3-8B logs, 124 of 200 questions had matching initial choices in all three slots. The arms agreed on correctness on 121 of those 124. The other three included two peer-only successes and one self-only success. Identical choices cannot establish identical drafts. Run `python scripts/debateledger.py --fetch` to verify four public logs against pinned checksums, compare recorded scores with Round 3 alphabetical ties and read the linked raw lines locally.

The other commands compare two selected [SWE-bench Verified submissions](../examples/verified/README.md). Across the same 500 issues, run A leads by 1.40 percentage points under equal issue weights. Under equal repository weights, B leads by 3.76 points. One particularly sensitive group has just two issues. A leave-one-group-out diagnostic changes the direction again. Choose the target population before generalizing. These are descriptive, post-hoc comparisons.

Use Python 3.10 or newer. Core commands use only the standard library. Human-readable reports are in Chinese. The JSON interface has English keys and status codes. The separate noncommercial example data is in the source checkout. An installed wheel can run the synthetic `labpilot demo votes` without external data.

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
