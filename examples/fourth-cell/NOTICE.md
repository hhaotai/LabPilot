# Data attribution

The paired table and derived findings use [BEIR](https://arxiv.org/abs/2104.08663) by Nandan Thakur et al. and [SciDocs](https://aclanthology.org/2020.acl-main.207/) by Arman Cohan et al. Inputs are the [SCIDOCS documents and queries](https://huggingface.co/datasets/BeIR/scidocs/tree/acebceec772628c6679d76d6cff30ad517d17f4e) and [relevance labels](https://huggingface.co/datasets/BeIR/scidocs-qrels/tree/735ea1048e37b1ebce14c6dc3d33a5edaf66d3dc).

LabPilot combined three previously published Hit@10 columns with a fourth lexical index using three title repetitions and up to 36 abstract tokens. The package includes public query IDs, derived scores, reader notes, snapshots and example text. It does not include the original corpus or full judgments. See the [study and reproduction instructions](https://github.com/hhaotai/LabPilot/tree/v0.5.0/examples/fourth-cell).

Derived data, research records and the example manuscript are shared under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Python code is MIT licensed. No endorsement is implied.
