<div align="center">

[![LabPilot · From research questions to decisions](assets/research.svg)](../examples/scidocs/README.md)

### If every ML researcher has a very strong Codex,<br>what is still missing for it to be a truly great research collaborator?

**It has to know what evidence would change our mind.**

LabPilot is a local, zero-dependency project skill for **Codex** and **Claude Code**.<br>
Turn an idea into competing explanations, literature-grounded controls, and a revisable decision that survives across sessions.

<p>
  <a href="https://github.com/hhaotai/LabPilot/releases/download/v0.4.0/labpilot-codex-0.4.0.zip"><img src="assets/codex.svg" width="142" alt="Download the Codex skill"></a>&nbsp;&nbsp;
  <a href="https://github.com/hhaotai/LabPilot/releases/download/v0.4.0/labpilot-claude-0.4.0.zip"><img src="assets/claude.svg" width="178" alt="Download the Claude Code skill"></a>
</p>

<p>
  <a href="../README.md">中文</a> ·
  <a href="research.md">Idea to Experiment</a> ·
  <a href="../examples/scidocs/README.md">Case Study</a> ·
  <a href="clients.md">Install &amp; MCP</a> ·
  <a href="design.md">Design &amp; Bridges</a> ·
  <a href="architecture.md">Architecture</a>
</p>

`v0.4.0` · `Python 3.10+` · `Stdlib only` · `Optional read-only MCP` · `MIT / CC BY 4.0 / CC BY-SA 4.0`

</div>

---

## Quick start

Unzip into a trusted project root so you see `.agents/skills/labpilot/SKILL.md` (Codex) or `.claude/skills/labpilot/SKILL.md` (Claude Code), then open a fresh session. No extra API key, MCP server, or GPU is needed.

```text
Use $labpilot to research long-term memory for coding agents with me.
Check the closest prior work first and design a control that could overturn my intuition.
Do not train yet.
```

In Claude Code, start with `/labpilot`. If you have one paired table already, try this question.

```text
Use $labpilot to compare new and base in scores.csv.
Did we improve by more than 1 percentage point? Show me a gain and a loss.
How sensitive is that decision to individual scores? No reruns.
```

<details>
<summary><strong>Install or upgrade via <code>uvx</code> / <code>pip</code> / CLI</strong></summary>

```bash
# Codex (add --upgrade to update an existing install without touching your own files)
uvx --from git+https://github.com/hhaotai/LabPilot@v0.4.0 labpilot install-skill --portable

# Claude Code
uvx --from git+https://github.com/hhaotai/LabPilot@v0.4.0 labpilot install-skill --portable --client claude

# Or run from a local checkout
git clone --depth 1 --branch v0.4.0 https://github.com/hhaotai/LabPilot.git
cd LabPilot
python -X utf8 -m labpilot demo research --save-to artifacts/studies/search
python -X utf8 -m labpilot next artifacts/studies/search
```

</details>

## What LabPilot does

| Before an experiment | During an experiment | After an experiment |
|---|---|---|
| Record competing explanations, explicit predictions, and a clear adoption gate (including 3-way `below` / `between` / `above` uncertainty bands). | Preview how each outcome changes surviving rivals (`next --if`), spot uninformative tests, and rank checks by worst-case elimination. | Keep append-only SHA-256 revision history, suspend claims whose evidence or upstream inputs drifted, and inspect `plan --diff` when revising designs. |

The host agent still reads papers, proposes hypotheses, writes code, and runs approved commands. LabPilot stores predictions, checks declared evidence, and updates bounded conclusions.

## Codex and Gemini made predictions before scoring

The two sessions independently supplied forecasts for three retrieval changes in a shared project. Removing all but the first 36 abstract tokens lost 35 hits. Both forecasts allowed that result, so it could not settle their disagreement. Repeating the title three times gained six hits, below the [previously specified](https://github.com/hhaotai/LabPilot/commit/1ada2d5a7e72aba36742758c22637de8e7fce5f4) threshold. At +11 both reviewers would still accept the outcome, yet all three proposed explanations would have counterexamples.

```bash
labpilot demo panel --save-to artifacts/title-review
labpilot next artifacts/title-review --if boost=gain
labpilot pair artifacts/title-review/paired.csv --candidate boost --reference original --margin-pp 1
```

The replay is offline. For a new study, the host passes a [scoped request](../.agents/skills/labpilot/references/panel.md) to an authorized peer. The local queue never logs in to another model. It checks reply digests against the study version. Independent access and reviewer identity depend on the host. See the [paired data and controls](../examples/title-study/README.md).

## We ran it on our own paper search

**Should local search pull up to 3 new words from the top-ranked paper and search again?** We locked the adoption rule [before scoring](https://github.com/hhaotai/LabPilot/commit/f9a7ae186aad03c1546c29e8bb61cc06331d0aa8) and evaluated 1,000 BEIR SCIDOCS title queries over 25,657 candidate papers using SQLite FTS5 BM25 (Hit@10).

![SCIDOCS paired retrieval results](assets/scidocs.svg)

| Split | Queries | Original | Top-1 expansion | Displaced-query placebo |
|---|---:|---:|---:|---:|
| First half | 500 | **244** | 229 | 222 |
| Second half (frozen rule) | 500 | **239** | 223 | 203 |
| Total | 1,000 | **483** | 452 | 425 |

**Against the placebo alone, expansion looks +27 better (+69 / −42). Against the original query, it loses 31 hits (+37 / −68).** So LabPilot's local literature search keeps the original query. See [examples/scidocs/README.md](../examples/scidocs/README.md), [result.json](../examples/scidocs/result.json), and [scripts/scidocs.py](../scripts/scidocs.py).

## Other built-in workflows

- **Focused inquiry (`ask` / `plan` / `next` / `observe` / `conclude`)**: Start from `memory`, `debate`, or `rag` templates, or author a custom `plan.json`. Export prediction-free review requests with `plan --blind`, compare draft changes with `plan --diff`, and attach read-only `labpilot_inquiry` MCP with `next --connect`.
- **Upstream artifact bridges (`ask --context`)**: Read local EvoScientist `search_observations` JSON, CORAL `attempts/` directories, autoresearch `results.tsv`, Hugging Face Trainer `trainer_state.json`, and W&B MCP history JSON as design leads ([design.md](design.md)).
- **Manuscript reconciliation (`cite` / `desk`)**: Bind numbers, quotes, or JSON pointers in a draft to live files across projects with SHA-256 drift checks and selective suspension ([desk.md](desk.md)).
- **Paired binary runs (`init` / `record` / `review` / `controls` / `aris`)**: Compare CSV, JSONL, or `lm-eval` logs under micro/macro weights, exact Manski missingness bounds, 2×2 single-factor controls (plus optional RD-Agent `FTTrace` bridge), and optional ARIS Wiki export ([methods.md](methods.md), [architecture.md](architecture.md)).
- **Multi-round debates (`rounds` / `debate`)**: Replay `demo rounds` (8,224 public DebateLedger debates) offline to audit stopping rules, subgroup reversals, and delete-one-question jackknife intervals ([examples/rounds/REPORT.md](../examples/rounds/REPORT.md)).

> [!NOTE]
> **Language & honesty note.** CLI text output and several extended guides are currently in Chinese, while the JSON output, MCP tool names, skill instructions, and SVG charts use English keys and labels. Core commands use only the Python standard library and never launch training, contact remote APIs, or overwrite existing files without `--upgrade`. No independent controlled benchmark yet demonstrates that LabPilot raises generic agent task success rates. See [THIRD_PARTY.md](../THIRD_PARTY.md) for licensing.
