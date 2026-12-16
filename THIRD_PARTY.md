# Third-party materials

The LabPilot source is distributed under [MIT](LICENSE). Separate terms apply to the following materials.

| Material | Credit and changes | Terms |
|---|---|---|
| [Verified example CSVs](examples/verified) | [SWE-bench leaderboard](https://github.com/SWE-bench/swe-bench.github.io/blob/193160a463a435d05cf44a1fa9dc5eac832113c3/data/leaderboards.json), SWE-bench and the respective submitters. Retained IDs and binary outcomes for two submissions, derived groups from ID prefixes, sorted, converted to CSV. No task text, solutions or trajectories. No endorsement implied. | [CC BY-NC 4.0](examples/verified/LICENSE.txt) for these files. Noncommercial use. Not included in the wheel. |
| [MMLU exposure table](examples/mmlu/mmlu-review.csv) | [Eli Saul Florez Perez, 2026](https://github.com/elisaul77/lmeval-mcq-collision-census/tree/fdc60cea27d70f09cec93d6aa59d1965bc64d0e8/results). Derived counts and local row numbers for the test split. | [MIT notice](examples/mmlu/NOTICE.txt) |
| [GSM8K vote replay](labpilot/votes.py) | Uses the extraction regex and matching conventions from [EleutherAI lm-evaluation-harness](https://github.com/EleutherAI/lm-evaluation-harness/tree/9da15d3c8b63e9558c30623c84eded26d27d6fb2/lm_eval/tasks/gsm8k), with a narrow implementation of the counterfactual and constructed counts inspired by [issue 4678](https://github.com/EleutherAI/lm-evaluation-harness/issues/4678). | [EleutherAI MIT notice](LICENSES/EleutherAI-MIT.txt) |

The optional [ARIS](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep) command invokes a separately obtained trusted checkout. The [RD-Agent](https://github.com/microsoft/RD-Agent) adapter uses a public trace interface. Neither upstream repository is bundled. The optional [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) is installed separately when requested.
