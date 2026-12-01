# TSUGIITO v1.0.0

**Trait Screens Used to Generate hypotheses by Integrating Inter-gene evidence Through Ontologies**

Web application: <https://larc-tsukuba.github.io/TSUGIITO/> (no installation or registration)

This is the first versioned release of TSUGIITO. It is the release described in the manuscript "TSUGIITO: knowledge-guided interpretation of underexplored phenotypes in knockout mice" (PLOS Computational Biology, Software; submitted).

## What TSUGIITO does

Most gene–phenotype associations found by the International Mouse Phenotyping Consortium (IMPC) have no matching annotation in the literature curated by Mouse Genome Informatics (MGI). For a Mammalian Phenotype term chosen by the user, TSUGIITO pairs each gene with such an underexplored association with a gene annotated for the same phenotype in MGI, keeps the pairs that a recorded molecular relation links, and shows ranked hypothesis cards. Each card gives the evidence, and most cards also give a candidate explanation of the underexplored finding and, for some relation types, an experiment that would test it.

## Contents of this release

| Item | Count |
|---|---:|
| Hypothesis cards | 2,106 |
| Phenotype terms | 153 |
| Underexplored gene–phenotype associations covered (of 26,810) | 1,641 |
| Genes with an underexplored association / literature genes | 1,058 / 417 |
| Cards with a candidate explanation (associations) | 1,299 (1,064) |
| Cards with an experimental reading: double knockout / interaction-disrupting mutation | 345 / 78 |
| Cards with a checked direction and sign | 27 |

Relation statements from the UniProt function descriptions grade the link between the two genes as a shared molecule or pathway (351 cards), the same kind of molecule (425), the same broad process (333) or no link in the descriptions (887); for 110 cards one description is missing.

## Highlights

- **Phenotype-first browsing.** Choose an organ system, an intermediate term or a specific term; cards are ranked by the number of linking relation types, then by directed relations, then by evidence strength.
- **Eight relation types** admit a pair: signed direct relation (SIGNOR), ligand–receptor (ConnectomeDB2025), shared ligand or receptor, protein family (InterPro, Ensembl paralogs), GO molecular function, Reactome pathway, HumanNet-FN functional network, and physical interaction (BioGRID, IntAct).
- **Explanations about the underexplored gene.** Every hypothesis explains the finding in the gene with the underexplored association, from the knockout phenotype of the literature gene and the relation that links the two.
- **Conditional experimental readings.** Readings name the comparison (wild type, both single knockouts and the double knockout, same age and sex), state outcomes as consistent or not with one simple model, and say when the comparison cannot decide or does not cover an outcome such as suppression.
- **Checked directions.** The 26 gene pairs behind the 33 directed cards were checked against their cited papers; six lost their direction, and the cards show the check with PubMed links (`notes/directed_audit.json`).
- **Relation statements** written once under a fixed protocol that requires verbatim quotes from UniProt (`notes/relation_protocol.md`, version 0.2.1), stored with the release.

## Reproducibility

- `pipeline/` builds the cards from public data. `pipeline/data_manifest.tsv` lists every input with its source, version or access date, URL, SHA-256 and licence; `pipeline/fetch_data.sh` retrieves and checks the inputs.
- A rebuild reproduces `docs/data/cards.json` byte for byte (`pipeline/VERIFY.md`).
- Card identifiers are stable across releases (`pipeline/frozen/card_ids.tsv`); identifiers cited in the manuscript do not change.
- Language-model outputs (relation statements, the direction check) are shipped as frozen data and are not regenerated.
- `pipeline/benchmark/` reproduces the primary historical numbers of the manuscript from frozen tables (51 of 107 published double-mutant pairs proposed, 7.0 times random partners; 28 of 84 without a shared protein family, 5.1 times).
- KEGG is not used.

## Data versions

| Source | Version |
|---|---|
| IMPC genotype–phenotype assertions | release 25.0 |
| Mammalian Phenotype Ontology | 2026-07-22 |
| MGI reports | downloaded 2026-06-26 to 2026-11-24 (dates per file in the manifest) |
| SIGNOR | downloaded 2026-11-25 |
| ConnectomeDB | ConnectomeDB2025 (mouse) |
| InterPro (via MGI) / Ensembl Compara | MGI report 2026-06-26 / release 116 |
| Gene Ontology | GAF 2026-05-21; go-basic 2026-05-19 |
| Reactome | downloaded 2026-06-26 |
| HumanNet | v3 |
| BioGRID / IntAct | 5.0.261 / mouse.txt 2026-01-10 |
| UniProt function descriptions | 2026_04 |

## Limitations

- "Underexplored" means without a matching eligible MGI annotation, not unknown to the literature.
- A relation shows that two genes are connected, not that the connection produces the phenotype. Cards are hypotheses to be tested.
- Cards cover 6% of the underexplored associations; lethality and viability terms are excluded.
- Cards linked only by the functional network show the relations without a hypothesis.

## Citation

Please cite the archived release: Kuno A. TSUGIITO v1.0.0. Zenodo. https://doi.org/10.5281/zenodo.24732718. Manuscript citation to be added on publication.

## Licence

MIT. Third-party data keep their own licences, listed in `pipeline/data_manifest.tsv`.
