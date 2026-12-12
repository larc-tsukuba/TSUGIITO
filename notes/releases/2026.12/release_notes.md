# TSUGIITO 2026.12

Web application: <https://larc-tsukuba.github.io/TSUGIITO/> (no installation or registration)

TSUGIITO starts from the knockout phenotypes that the International Mouse Phenotyping Consortium (IMPC) has found and the literature curated by Mouse Genome Informatics (MGI) does not report. It links each gene with such a finding (the unknown gene) to a gene whose papers report the same phenotype (the linked known gene), and shows the evidence for the link.

This is the first release since 1.0.0 (2 December 2026). Versions are now named by year and month. The data use IMPC release 25.0.

## At a glance

| | 1.0.0 | 2026.12 |
|---|---:|---:|
| Cards | 2,106 | 49,729 (47,880 shown on the site) |
| Phenotype terms | 153 | 483 |
| Unreported findings with a card | 1,641 | 15,036 |
| Unknown genes / linked known genes | 1,058 / 417 | 4,754 / 5,167 |

Only the first of the five card sets below (2,805 cards over 157 phenotype terms) follows the rule that the paper checks against published double mutants.

## New

- **Start from a gene.** Enter a gene symbol to see its IMPC findings, whether MGI already reports each of them, and the genes linked to it. The search by phenotype remains.
- **Field rank.** The phenotypes of a gene are ordered by how few of its papers deal with the research field of the phenotype, so that findings outside the gene's usual field come first. The share of papers is shown beside the rank: for *Maf*, a bilirubin finding has rank 1 (3%) and a spleen finding rank 5 (62%). In a test that hid the MGI reports of each gene, its other papers recovered the hidden fields better than the overall popularity of the fields did (AUC 0.79 against 0.72). There was no difference for genes with fewer than 10 papers. The rank does not say that a finding is important or more likely to be confirmed.
- **Four more sets of cards.** They add heterozygous knockouts, known genes from other kinds of mutant mice, known genes reported only in MGI papers, and findings in embryos, late adults and hemizygotes.
- **Mouse strains and crosses.** Each card lists the strains of both genes held in the International Mouse Strain Resource (IMSR). Most cards also propose a cross and show the patterns its result could fall into.
- **More of the evidence on the card.** IMPC findings link to the supporting IMPC data. Published phenotypes carry the description written by the MGI curator. Cards can be pinned and compared.

## Changed

- **Linking evidence.** Transcriptional regulation (CollecTRI, TRRUST), shared GO cellular component, protein complexes (CORUM), experimental protein links (STRING) and co-expression (COXPRESdb) are added. The HumanNet functional network and shared ligands or receptors are no longer used. A type of evidence is used when it links published double-mutant pairs more often than comparison pairs in two separate sets of pairs, and links fewer than 5% of the comparison pairs.
- **Ranking.** Cards are ordered by an evidence score in place of the number of relation types. Each type of evidence has a fixed weight, ln(TP/FP), which compares published double-mutant pairs with random pairs. The largest weight counts in full, the second is divided by 3, the third by 9, and so on. Evidence from the same experiments or the same paper counts once.
- **Score threshold.** Cards of the last two sets need a score of at least 2.72, which 0.82% of the comparison pairs reach.
- **Directions.** The direction of a relation is shown as its database records it. Only 26 gene pairs were compared with their cited papers.

## Removed

- **The written hypothesis on each card.** Fixed templates cannot decide which explanation the records support. A card now gives the evidence and leaves the explanation to the reader. The relation statements based on UniProt descriptions are also no longer shown.
- **Gross pathology findings that failed a new test.** 1,556 findings had no statistical test of their own, so we tested them from the records of the single animals. 434 pass and 326 do not; the 1,214 cards of those 326 were removed. The other 796 had too few animals to judge. Their 1,849 cards are in the data files but not on the site.

## Cards by set

| Unknown gene: IMPC finding in | Linked known gene | Cards |
|---|---|---:|
| Adult homozygous knockouts | Homozygous knockouts in MGI papers, also found by IMPC | 2,805 |
| Adult heterozygous knockouts | As above | 807 |
| Adult homozygous or heterozygous knockouts | MGI papers and IMPC, at least one in another kind of mutant | 1,522 |
| Adult homozygous or heterozygous knockouts | MGI papers only | 33,520 |
| Embryos, late adults or hemizygotes | MGI papers on any kind of knockout | 11,075 |

The last set is shown only after a box is ticked on the site.

## If you used 1.0.0

- Card identifiers are stable. Of the 2,106 cards of 1.0.0, 1,407 are still built, with the same identifier and the same pair of genes and phenotype; 15 of them are among the cards not shown on the site. The other 699 are no longer built under the new rules.
- The rank of a card can differ from 1.0.0.
- The data files in `docs/data` have a new layout: one index for each set and one file for each card.
- 1.0.0 stays available under its own DOI, [10.5281/zenodo.24732718](https://doi.org/10.5281/zenodo.24732718).

## Limits

- "Not yet reported in MGI" means that MGI has no matching annotation. A paper that MGI has not curated may exist.
- A relation shows that two genes are connected, not that the connection produces the phenotype.
- Only the first set follows the rule checked in the paper. The published pairs behind the score threshold were also used to choose the types of evidence, so the threshold is not independently confirmed.
- `pipeline/benchmark/` still reproduces the historical test made with the evidence of 1.0.0.
- Lethality and viability are not included.

## Data and documents

Versions, access dates, checksums and licences of the inputs are in [`pipeline/data_manifest.tsv`](https://github.com/larc-tsukuba/TSUGIITO/blob/2026.12/pipeline/data_manifest.tsv). Every change to the cards is recorded in [`notes/PROVENANCE.md`](https://github.com/larc-tsukuba/TSUGIITO/blob/2026.12/notes/PROVENANCE.md). The [Notes](https://larc-tsukuba.github.io/TSUGIITO/notes.html) explain the card, the scores and the field rank.

## Citation

Kuno A. TSUGIITO. Version 2026.12. Zenodo. All versions: [doi:10.5281/zenodo.24732717](https://doi.org/10.5281/zenodo.24732717), which also leads to the DOI of this version.

MIT licence. Third-party data keep their own licences.
