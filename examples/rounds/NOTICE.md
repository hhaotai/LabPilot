# DebateLedger attribution

Xin Li, Mengbing Liu and Chau Yuen. [Measuring Collapse and Correction in Homogeneous-Panel LLM Debate](https://arxiv.org/abs/2609.35279). NeurIPS 2026, Evaluations and Datasets Track.

[Open dataset](https://huggingface.co/datasets/XINLI1997/DebateLedger/tree/6ec187b1f2cddfd6e129b444a2e6ea9c17385f4f) · [Reproduction notes](https://huggingface.co/datasets/XINLI1997/DebateLedger/blob/6ec187b1f2cddfd6e129b444a2e6ea9c17385f4f/README_REPRO.md) · [Upstream code](https://github.com/LiXin97/DebateLedger) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

LabPilot independently processed 11 open trace files and two published comparison tables. Changes include recomputing votes through round three with alphabetical tie breaks, retaining correctness rather than answers, extracting second-round agreement, retaining source line numbers, and producing summaries, figures and an exploratory policy replay. The input checksums are in `sources.json`. The resulting tables, case report and data figures are shared under CC BY 4.0. The example ships no question text, model reasoning, or raw traces. The underlying benchmarks retain their own terms. The authors have not endorsed LabPilot.

The algorithm, implementation and conclusions of the early-stopping case are LabPilot's. This is a secondary analysis of public data. It does not reproduce the full paper or its primary family-level claim.
