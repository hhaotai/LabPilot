# Citation and data use

The research question, comparison protocol and implementation are by LabPilot. We used [BEIR](https://openreview.net/forum?id=wCu6T5xFjeJ) (Nandan Thakur et al., 2021) and the SciDocs data introduced with [SPECTER](https://aclanthology.org/2020.acl-main.207/) (Arman Cohan et al., 2020). The public benchmark tests retrieval of cited papers from scientific titles.

The [corpus and queries](https://huggingface.co/datasets/BeIR/scidocs/tree/acebceec772628c6679d76d6cff30ad517d17f4e) and [relevance judgments](https://huggingface.co/datasets/BeIR/scidocs-qrels/tree/735ea1048e37b1ebce14c6dc3d33a5edaf66d3dc) are marked [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) by the BEIR dataset cards. Original paper text remains subject to its respective rights.

LabPilot split the queries by hashed ID, ran three lexical retrieval strategies and calculated paired changes in Hit@10. The distributed result.json contains aggregate counts, a few query identifiers and digests of the paired results. We license this result file under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). No original abstracts, titles, full relevance judgments or per-query rankings are packaged. The authors of the source material do not endorse the analysis.
