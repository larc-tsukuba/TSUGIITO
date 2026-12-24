# TSUGIITO {release}: data for analysis and for AI chats

The data behind <{url}> (IMPC release {impc}), packed as tables. UTF-8, comma-separated, one header line.

## What a card is

A card pairs two genes for one phenotype. IMPC found the phenotype in the knockout of the **IMPC gene**, and no MGI report with a PMID matches that gene under the original allele criteria. MGI papers report the phenotype for the **linked MGI gene**, and a recorded molecular relation links the two genes. A card is a proposal for an experiment. It is not an experimental result, a prediction or evidence that the relation produces the phenotype.

The IMPC gene is stored in `unknown_gene` and the MGI gene in `linked_known_gene` in the card tables. These roles refer to the phenotype on that card. In the reverse search, the MGI gene is the query and the linked gene is the IMPC gene.

## Files

| File | One row is |
|---|---|
| cards.csv | a card shown on the site ({cards} cards) |
| findings.csv | one IMPC gene–phenotype pair, with or without a card, and whether MGI reports it |
| crosses.csv | a cross proposed on a card, with the results it could give |
| strains.csv | a mouse strain listed by IMSR for a gene on a card (a few per kind of allele; the total is given), with the number of papers MGI links to its allele, blank where MGI does not record the allele |
| cre_lines.csv | a Cre line in MGI genotypes annotated to a card phenotype or a more specific term, in display order |
| cre_evidence.csv | one card phenotype, Cre line, PMID and annotated MGI genotype, with candidate gene symbols |
| mgi_descriptions.csv | the MGI curator's description of a phenotype of a linked MGI gene in one paper |
| sources.csv | a source database, its version and its licence |

The separate file `tsugiito_{release}_cards.csv` is made for upload to an AI chat. It holds the {light} cards that the site lists when it is opened, without the {hidden} cards marked `shown_by_default` = no.

`card_id` joins cards.csv and crosses.csv. MGI gene IDs join all tables.

## Rules for reading cards.csv

1. **Ranks restart in every list.** `rank_in_list` orders the cards of one phenotype within one `list_number`. Never compare ranks between phenotypes or between lists; name the list with the rank. Lists are read in the order 1 to 8.
2. **Within a phenotype and card set, more `known_topic_papers` come first.** Each paper of the linked MGI gene carrying any of the phenotype's MeSH topics or a narrower term counts once. Zero precedes a missing count. List 8 preserves the original set order before comparing counts. The `evidence_score` filters cards and breaks ties. It is the sum of nonoverlapping evidence weights ln(TP/FP). It does not measure the strength of the IMPC gene–phenotype association or the probability that a card is right.
3. **List 8 holds cards that reach the score threshold (1.461706) only with protein-family evidence.** They can carry other links too. Their scores are high, but the threshold was not checked on pairs of the same family, so they come last.
4. **`shown_by_default` = no** marks phenotypes in embryos, late adults and hemizygotes. The site hides them until a box is ticked, and they have not been checked.
5. **A match requires a PubMed ID.** MGI annotations without one are contextual records only. A paper may report it all the same.
6. **A gene can have IMPC gene–phenotype pairs without a card.** They are in findings.csv only.
7. `phenotype_similarity_to_unknown_gene_papers` compares the MeSH terms of the MGI papers that report the phenotype with those of the IMPC gene's `unknown_gene_papers` papers (cosine, 0 to 1). A low value marks a phenotype far from what has been written about the gene. `phenotype_research_topics` names the three MeSH terms that most set the phenotype's papers apart, each with the number of the gene's papers that carry it. An empty cell means that there is no value: the phenotype has fewer than 5 MGI papers with MeSH terms, or the gene has no paper.
8. `known_gene_models` names the original genotypes or additional mutation classes. `additional_allele_records` is a JSON array for additional models, otherwise blank. Each record pairs an MGI allele and genotype with its MP term, PMIDs and IMSR stocks [repository, stock, states, URL] matched by allele ID on 8 December 2026. An unassigned effect is not evidence for loss or gain of function. A transgene need not overexpress the linked gene. These cards have no inferred knockout cross.

   `known_gene_pmids` are the papers on the linked MGI gene. `linking_pmids` are the papers on the relation between the genes.

| list_number | list_name | Cards |
|---|---|---|
{lists}

## Terms of use

Use these files for non-commercial research and education. The MIT licence of TSUGIITO does not cover the data of other databases in them; these stay under the terms of each source (sources.csv, <https://larc-tsukuba.github.io/TSUGIITO/notes.html#licences>):

- IMSR allows research and educational use only (strains.csv).
- In cre_lines.csv, lines are sorted by `papers_using_this_line_for_phenotype` (distinct papers, most first), then IMSR availability and allele symbol. `total_phenotype_papers` counts each paper once across all Cre lines for the phenotype and its descendants. A paper can include multiple lines or genotypes. Join cre_evidence.csv on `mp_id` and `cre_line`. The candidate genes are other gene symbols in that genotype, excluding recombinases, transgene and rearrangement symbols, and reporter alleles without a null or hypomorphic annotation. A blank means no candidate was identified. Check the PMID and genotype before attributing a gene alteration to Cre. Presence in a reported genotype does not imply suitability for a proposed cross.
- CORUM is CC BY-NC 4.0: no commercial use (`Protein complex` evidence).
- ConnectomeDB is CC BY-NC 4.0: no commercial use (`Ligand–receptor` evidence).
- TRRUST is CC BY-SA 4.0: material adapted from it is shared under the same licence (`Transcriptional regulation` evidence marked TRRUST).

## Citation

Kuno A. TSUGIITO, version {release}. Zenodo. <https://doi.org/10.5281/zenodo.24732717>. Please cite the sources you use as well.

The supportive_evidence column gives context only. It does not affect the score or rank.
