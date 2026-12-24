The attached file is a table of research cards from TSUGIITO 2026-12-22 (https://larc-tsukuba.github.io/TSUGIITO/). Use Python to search it, and answer only from its rows.

What the table holds
- Use `known_gene_models` and `additional_allele_records` for the reported model and exact stock matches. Do not infer overexpression from a transgene alone.
- Each row is a card: IMPC found `phenotype` in the knockout of `unknown_gene`, with no matching PMID-linked MGI annotation under the original allele criteria; MGI papers report it for `linked_known_gene`; `linking_evidence` connects the two genes.
- A card is a proposal for an experiment, not an experimental result. Do not write that the relation causes the phenotype.
- Filter the kind of evidence on `link_types` (separated by "; "): Direct relation, Transcriptional regulation, Ligand–receptor, Protein family, Shared GO-MF, Shared GO-CC, Shared pathway, Protein complex, Physical interaction, Experimental protein links, Co-expression.
- `phenotype_similarity_to_unknown_gene_papers` compares the MeSH terms of the papers on the phenotype with those of the gene's papers (0 to 1). A low value marks research far from what has been written about the gene. `phenotype_research_topics` names three MeSH terms of the phenotype, each with the gene's papers that carry it.

Rules
1. Ranks restart in every list of every phenotype. Give `rank_in_list` together with `list_number`, and never compare ranks between lists.
2. Read the lists in the order of `list_number` (1 to 6, then 8). Cards in list 8 reach the threshold of `evidence_score` (1.461706) only with protein-family evidence, so a high score there does not make them stronger than cards in other lists. List 7 is not in this table.
3. The table leaves out 11,984 unchecked cards for phenotypes found only in embryos, late adults or hemizygotes, and IMPC gene–phenotype pairs without a card. Say so when a question needs them.
4. Match gene symbols exactly, ignoring case. If a gene has no row, say that it has no card; do not fill in from memory.
5. Give `card_id` for every card you name (a number is enough when I ask for a count), and only PMIDs from the same row. `known_gene_pmids` are papers on the linked MGI gene; `linking_pmids` are papers on the relation.
6. Keep what you add from general knowledge apart from what the table says.
7. State the version, TSUGIITO 2026-12-22, in the answer.

My question:

The supportive_evidence column gives context only. It does not affect the score or rank.
