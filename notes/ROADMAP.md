# Card generation in this repository

Run [`pipeline/run_all.sh`](../pipeline/run_all.sh) to build the cards from the pinned input snapshots. The [pipeline guide](../pipeline/README.md) covers the input manifest, stable card IDs and output verification. The table below records the experiment scripts that supplied the original processing rules.

| Entry script | Inputs and role |
| --- | --- |
| `20261128-03-hypothesis-cards-all/scripts/evoke.py` | Loads IMPC phenotype evidence and candidate pairs from the gap-pair experiments, MGI phenotype annotations and identifiers, MP and GO ontologies, curated interactions, ConnectomeDB ligand–receptor pairs, Ensembl paralogs, InterPro domains and Reactome pathways. Builds the evidence and hypotheses for pairs. |
| `20261128-03-hypothesis-cards-all/scripts/02_all.py` | Reads the corrected candidate ledger and the evidence context from `evoke.py` to generate the full card table. |
| `20261129-04-known-side-descendants/rebuild_cards.py` | Uses the distribution and A14 candidate ledger and evidence context to rebuild the v1 cards. Known-gene literature evidence must annotate the selected MP term or one of its descendants. |
| `20261129-04-known-side-descendants/run_desc.py` | Uses A14 historical cases and their phenotype, literature and relation context to validate the revised known-side rule. |
| `20261130-05-g3-entry/02_cards_g3.py` | Uses the G2 candidate ledger, revised gap groups and the preceding term-specific evidence rules. Adds G3 candidates and generates the v2 release and its source TSV. |
| `20261130-12-evidence-strength/01_strength.py` | Uses v2 cards, frozen A15 molecular context, MGI GO annotations, IntAct and dated publication tables. Generates the per-card, per-relation strength table. |
| `20261130-12-evidence-strength/02_cards.py` | Uses the original TSV, v2 release membership, MP ontology and the strength table to convert and rerank the v3 release cards. |
| `20261130-12-evidence-strength/verify.py` | Uses the v2 and v3 release artifacts, source TSV and demo input to verify release membership, rank and data consistency. |

The [verification report](../pipeline/VERIFY.md) lists the differences between the rebuilt cards and the current Web release.
