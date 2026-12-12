# TSUGIITO v1.0.1

This version was not released. Its changes are part of 2026.12 (`notes/releases/2026.12/release_notes.md`), which changed several of them again.

Web application: <https://larc-tsukuba.github.io/TSUGIITO/>

This release changes the evidence that links two genes. The types were chosen with a test on published double-mutant mice: for each type, we compared reported double-mutant pairs with paper-matched comparison pairs, using information from before each report where possible (TSUGIITO-experiments, 20261203-03). A type is used when it links reported pairs more often than comparison pairs in two independent sets of pairs, and links fewer than 5% of the comparison pairs.

## Linking evidence (nine types)

| Relation type | Source | Change |
|---|---|---|
| Direct relation | SIGNOR | unchanged |
| Transcriptional regulation | CollecTRI, TRRUST (mouse) | new; directed from the transcription factor to the target |
| Ligand–receptor | ConnectomeDB2025 | unchanged |
| Protein family | InterPro, Ensembl paralogs | unchanged |
| Shared GO-MF | Gene Ontology | unchanged |
| Shared GO-CC | Gene Ontology | new |
| Shared pathway | Reactome | unchanged |
| Physical interaction, protein complex, experimental protein links | BioGRID (mouse; human low-throughput), IntAct, CORUM, STRING v12.0 | STRING added; the three count as one type |
| Co-expression | COXPRESdb Mmu-u v22-05 | new; replaces GSE10246 |

Removed: the HumanNet-FN functional network, shared ligand or receptor, and the "Other evidence" section (PubTator3, GO biological process, GXD, GSE10246).

## Cards

| Set | Previous build (2026-12-04) | v1.0.1 |
|---|---:|---:|
| Group 1 (A) | 2,155 | 2,833 |
| Group 2 (H) | 799 | 824 |
| Group 3 (K, L) | 1,229 | 1,550 |
| Group 4 (M, N) | 5,136 | 3,252 |
| Group 5 (P) | 1,572 | 1,065 |
| Total | 10,891 | 9,524 |

Card identifiers stay stable (`pipeline/frozen/card_ids.tsv`); 3,169 identifiers are new, and 4,536 earlier cards are not built from the new evidence. Cards linked only by co-expression show the evidence without a hypothesis.

## Ranking

Cards are now ordered within each phenotype by an evidence score: the sum of fixed weights ln(TP/FP), where TP/FP compares how often published double-mutant pairs and random pairs carry each kind of evidence (`src/tsugiito/data/evidence_folds.tsv`; TSUGIITO-experiments, 20261203-03). Evidence from the same experiments (BioGRID, IntAct, CORUM and STRING; InterPro and Ensembl paralogs) or citing the same paper is added once. Ties are broken by the most specific relation type and then by the card identifier. The number of relation types and the directed-relation-first rule no longer set the order. The list shows the score, and each card shows the weight of each piece of evidence. The published cards are the same; 7,972 of 9,524 cards change rank.

## Notes

- The historical double-mutant numbers in `pipeline/benchmark/` and in the manuscript were computed with the earlier evidence and are being recomputed.
- Details of each change are in `notes/PROVENANCE.md`.

## Citation

Please cite the archived release: Kuno A. TSUGIITO. Zenodo. https://doi.org/10.5281/zenodo.24732718.
