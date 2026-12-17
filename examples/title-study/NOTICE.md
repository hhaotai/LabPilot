# Attribution and license

The public SciDocs retrieval benchmark was introduced with [SPECTER](https://aclanthology.org/2020.acl-main.207/) by Arman Cohan et al. (2020), and included in [BEIR](https://openreview.net/forum?id=wCu6T5xFjeJ) by Nandan Thakur et al. (2021).

We used the BEIR [SCIDOCS corpus and queries](https://huggingface.co/datasets/BeIR/scidocs/tree/acebceec772628c6679d76d6cff30ad517d17f4e) and [relevance judgments](https://huggingface.co/datasets/BeIR/scidocs-qrels/tree/735ea1048e37b1ebce14c6dc3d33a5edaf66d3dc). The dataset cards list CC BY-SA 4.0. LabPilot ranked the corpus using seven lexical indexes and retained the public query IDs, binary Hit@10 results, and paired statistics. No paper text or full relevance judgments are distributed here.

The derived `paired.csv` and derived benchmark evidence in the research history are shared under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). LabPilot code is covered by the project MIT license. No endorsement by the dataset authors or model providers is implied. The reviewer predictions are generated opinions, with no guarantee of correctness.
