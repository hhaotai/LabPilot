# LabPilot · Which conclusion survives a change of protocol?

A research companion for Codex and Claude Code. Preserve the original question, revisit evidence by item ID and suggest the smallest observation that can change a decision. The host agent keeps its own tools for reading code, reasoning and acting.

## Run locally

```bash
git clone https://github.com/hhaotai/LabPilot.git
cd LabPilot
python -m labpilot demo --save-to artifacts/verified
python -m labpilot review artifacts/verified/study.json --weight macro --json
python -m labpilot inspect artifacts/verified/study.json --group mwaskom__seaborn --all
```

The example compares two selected [SWE-bench Verified submissions](../examples/verified/README.md). Across the same 500 issues, run A leads by 1.40 percentage points under equal issue weights. Under equal repository weights, B leads by 3.76 points. One particularly sensitive group has just two issues. A leave-one-group-out diagnostic changes the direction again. Choose the target population before generalizing. These are descriptive, post-hoc comparisons.

Use Python 3.10 or newer. Core commands use only the standard library. Human-readable reports are in Chinese. The JSON interface has English keys and status codes. The separate noncommercial example data is in the source checkout. An installed wheel can run the synthetic `labpilot demo votes` without external data.

## Connect a research project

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
