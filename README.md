<p align="center"><img src="image/tsugiito-logo.svg" alt="TSUGIITO" width="60%"></p>

# TSUGIITO

**Trait Screens Used to Guide Investigations and Identify Targeted research Opportunities**

**Open TSUGIITO: <https://larc-tsukuba.github.io/TSUGIITO/>** (no installation or registration)

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24732717.svg)](https://doi.org/10.5281/zenodo.24732717)

## What TSUGIITO is for

The International Mouse Phenotyping Consortium (IMPC) has found tens of thousands of gene–phenotype associations in single-gene knockout mice. Most of them have no matching annotation in the literature curated by Mouse Genome Informatics (MGI). If your knockout shows such a phenotype, you may have no account of how the gene produces it.

TSUGIITO helps you find one. Start from the gene you study: TSUGIITO lists its IMPC findings, marks which ones are **not yet reported in MGI**, and for those it offers candidate partner genes. Each candidate is shown as a **research card** that pairs two genes for one phenotype:

- the **unknown gene** (orange): IMPC found the phenotype in its knockout, but MGI does not report it for this gene;
- the **linked known gene** (blue): MGI reports the phenotype for this gene, and a recorded molecular relation links it to the unknown gene.

A card holds three things, and nothing beyond them:

- **Phenotype evidence.** What IMPC found in the knockout of the unknown gene, and what papers curated by MGI report for the linked known gene.
- **Linking evidence.** Every recorded molecular relation between the two genes, each with its source, its weight in the ranking, and its direction where one is recorded.
- **Experimental design.** The mice that can be ordered for both genes and, on most cards, a cross that would test whether the relation produces the phenotype, with the patterns its result could fall into.

A card is a starting point for an experiment. It is not a finding, and it does not tell you which explanation to believe: you read the evidence and decide what to test.

## Start from a gene

1. **Choose *Gene* and enter a mouse gene symbol.** Pick a suggestion or press the search button (the magnifier). Capitalization does not matter. Links beside the gene name open all of its phenotypes in IMPC and in MGI.
2. **See how many cards the gene has.** One button counts the cards where your gene is the unknown gene, the other the cards where it is the linked known gene. Each button jumps to its list.
3. **Start with the findings outside the gene's usual field.** The first table lists the IMPC findings that MGI does not report for your gene but has papers on for a linked known gene. *Field rank* puts first the phenotypes whose research field has the fewest papers of your gene, and gives their share of all its papers. For *Maf*, a liver finding comes before a spleen finding, because most *Maf* papers deal with immunity. The table of your gene as the linked known gene is ordered in the same way. The [notes](https://larc-tsukuba.github.io/TSUGIITO/notes.html#field-rank) explain the rank and its limits.
4. **Browse the other IMPC findings.** The *Phenotype reports in MGI* column shows whether MGI already reports each finding; a reported finding lists its papers. A dash (—) means not yet reported in MGI. Findings without a card are listed at the end under *Other IMPC findings of … (no linked gene)*.
5. **Click a gene in the *Linked known gene* column to open the card below the row.** The *Linking evidence* column shows the relation types that link the pair.

## Or start from a phenotype

1. **Choose a resolution.** *Top level (organ system)* lists every card of an organ system, for example all behavioural cards. *Intermediate* narrows this to a group of related terms. *Term* gives one Mammalian Phenotype (MP) term, such as *hyperactivity*.
2. **Choose the phenotype.** Click a term. The number next to each term is its number of cards. Type in *filter by name* to shorten the list.
3. **Optionally, enter a gene in *Linked known gene* and press *Apply*.** Only the cards whose linked known gene is that gene remain. They keep their ranks in the full list.
4. **Read the ranked list.** Each row shows the unknown gene with the conditions of its IMPC finding, the linked known gene, the evidence score that ranks the pair, and a small picture of each relation type. Each phenotype shows its first 10 cards; a button below them shows the rest.
5. **Click a gene in the list to open its card.**

To come back to a card later, pin it with the pin at its top. Pinned cards stay open and are listed in the corner of the window; the browser keeps the list for your next visit.

## Which cards are listed, and in what order

Cards are listed in the order of the table below, and ranks start again at 1 in each row; within a row, homozygous cards come before heterozygous ones, each with its own ranks. The rows differ in where the two genes come from and in how far the rules behind them have been checked.

| Unknown gene: IMPC finding in | Linked known gene: phenotype reported in | Shown | Checked against published double mutants |
|---|---|---|---|
| Adult homozygous knockouts | MGI papers on homozygous knockouts, and also found by IMPC in adult homozygous knockouts | Always | Yes, in the paper |
| Adult heterozygous knockouts | as above | Always | No |
| Adult homozygous or heterozygous knockouts | MGI papers and IMPC, at least one of them in a heterozygote, a hemizygote or a conditional knockout | Always | No: too few published double mutants |
| Adult homozygous or heterozygous knockouts | MGI papers on any kind of knockout, not found by IMPC | Evidence score at least 2.72 | Score threshold only (see below) |
| Embryos, late adults or hemizygotes | MGI papers on any kind of knockout, whether or not IMPC found it | Evidence score at least 2.72, and only after you tick *Show … untested cards from IMPC embryos, late adults and hemizygotes* | No |

Cards of the last two rows that reach 2.72 only with protein-family evidence (a paralog or a shared InterPro domain) are listed after all other cards of a phenotype, with their own ranks. Their large weights would otherwise place them first, although the threshold was not checked on pairs from the same gene family.

Where the known gene comes from a kind of mouse other than the homozygous knockout, the card names it on the line under each published phenotype, as the IMPC finding names its zygosity (for example, *Conditional knockout* under a phenotype of *Chd7*), because a conditional knockout removes the gene only in some tissues or at some times.

### How the list is ranked

Cards are ordered by their **evidence score**, highest first.

- **Each type of linking evidence has a fixed weight, ln(TP/FP).** TP is the share of published double-mutant pairs that carry the evidence and FP the share of comparison pairs that carry it. A weight of 3 means that the evidence is about 20 times as common among published double mutants as among comparison pairs. For example, Ensembl paralogs weigh 6.76, a ligand–receptor pair 4.06, a protein family in InterPro 3.99, a CORUM complex 3.85, a direct relation 2.97 and a shared GO molecular function 1.64.
- **The score is a decayed sum of the weights.** The largest weight counts in full, the second is divided by 3, the third by 9, and so on, as in the yeast functional gene network of Lee et al. (2004, Science 306:1555). Types of evidence are not independent: pairs with one often have others, so a plain sum would count the same support more than once. For example, a shared pathway (2.37) and co-expression (2.46) give 2.46 + 2.37/3 = 3.25.
- **Evidence from the same experiments or the same paper is counted once.** BioGRID, IntAct, CORUM and STRING experiments often record the same binding experiments, and InterPro families and Ensembl paralogs record the same gene family, so only the largest weight of each is counted. When two kinds of evidence cite a common PubMed ID, only the larger weight is counted.
- **Ties are broken by the most specific relation type, then by the card identifier.**

One strong piece of evidence, such as a paralog, can rank above two weak ones. The card shows each weight and whether it was added. The rank reflects only the evidence that links the two genes, not the size or reproducibility of the IMPC finding. At the organ-system and intermediate resolutions, the cards of all terms below the chosen term are ranked together; the scores can be compared across terms because the weights are fixed.

## Read a card

The header shows the unknown gene (orange) and the linked known gene (blue), with links to their MGI pages. The card then shows:

1. *Linking evidence*, across the card.
2. *IMPC finding in the unknown gene* on the left, beside *Published phenotypes in the linked known gene* on the right.
3. *Available mouse strains*, a table for each gene, left and right.
4. *Crosses these strains make possible*, across the card.

On a narrow screen the two columns are stacked, the unknown gene first. The card states no research question: why the pair is on a card is the linking evidence, and what to study with it is yours to decide.

### IMPC finding in the unknown gene

The phenotype IMPC recorded, with the zygosity, sex and life stage of every call behind it. Where available, each condition links to the supporting IMPC data. *Sexes combined* means that IMPC analysed both sexes together; it does not mean that each sex shows the phenotype.

### Published phenotypes in the linked known gene

The MGI annotations of the linked known gene for this phenotype or a more specific one, with links to the papers on PubMed. This is why the linked known gene counts as established for the phenotype. Under each annotation, up to three lines say in the MGI curator's own words what the phenotype looked like in those mice, each with a link to the MGI genotype page that holds it.

### Linking evidence

The molecular relations that link the two genes. The pictogram puts the unknown gene on the left and the linked known gene on the right.

| Relation type | What it means |
|---|---|
| Direct relation | A signed regulation recorded in SIGNOR. The arrow points from the regulating gene; an arrowhead means activation and a bar means inhibition. |
| Transcriptional regulation | A transcription factor and its target gene, recorded in CollecTRI (mouse) or TRRUST (mouse) with the papers they cite. The arrow points from the transcription factor to the target. The sign (activation or repression) is shown when the database gives it. |
| Ligand–receptor | A ligand and its receptor (ConnectomeDB). |
| Protein family | A shared InterPro family of at most 100 mouse genes, or Ensembl paralogs. |
| Shared GO-MF | A shared, specific Gene Ontology molecular function. |
| Shared GO-CC | A shared, specific Gene Ontology cellular component: the place in the cell where both proteins are found. Only annotations that cite a paper and were not made by computer are used, and broader GO terms are included. |
| Shared pathway | A shared leaf-level Reactome pathway of 2 to 200 genes. |
| Protein complex | Both proteins are part of the same complex in CORUM (human or mouse). |
| Physical interaction | The two proteins interact, according to BioGRID or IntAct. The card says whether this was found in mice, in humans, or in both. Human records are used only when BioGRID marks them as low-throughput (small-scale) experiments. |
| Experimental protein links | The STRING v12.0 mouse score from experiments is at least 0.4. |
| Co-expression | The two genes are expressed together across many mouse samples: the COXPRESdb (Mmu-u v22-05) z-score is at least 3.50, which only the top 1% of comparison pairs reach. |

A protein complex, a physical interaction and an experimental protein link are all shown, but **they count as one relation type**, because they record the same kind of evidence: proteins that bind.

"Specific" for GO-MF and GO-CC means that few genes carry the term: a score of at least 0.5, where the score is 1 − ln(number of genes with the term) / ln(number of genes with any term). For 20,000 genes, this means at most about 141 genes.

**How these types were chosen.** We compared mouse double mutants reported in papers with other gene pairs that were matched for how much each gene had been studied. A type was kept when it linked the reported pairs more often than the comparison pairs, both in the pairs used to decide and in a separate set held back to confirm, and when it linked fewer than 5% of the comparison pairs. For databases with older releases, the test used the release from the time of each report. A literature-mining database (PubTator3), shared GO biological processes, shared expression sites (GXD) and an older co-expression data set passed the first condition but linked 5 to 13% of the comparison pairs, so they are not used. The 5% line was our choice; the test did not set it.

**Directions come from the databases.** The direction of a relation is shown as SIGNOR, ConnectomeDB, CollecTRI or TRRUST records it. TSUGIITO does not check each direction against the cited papers, so read them before you plan an experiment on it. The direction does not change the score or the rank. The directions of 26 gene pairs were compared with their cited papers in December 2026 with the help of a language model; a note below the evidence of those cards gives the result and the PubMed IDs, and a direction the papers did not support was removed.

No linking evidence for a pair does not mean that the genes are unrelated. The genes may not have been studied.

### Available mouse strains and crosses

For both genes the card lists the strains that the International Mouse Strain Resource ([IMSR](https://www.findmice.org)) held, by kind of allele (knockout, floxed, point mutation, extra copies of the gene), with the genetic background, the repository stock and whether it is held as live mice or must be recovered from sperm or embryos. Live mice come first. IMSR stock changes, so check the IMSR page linked from the card for what can be ordered now. Most knockouts are held only frozen: of the 6,519 genes on the cards that have a knockout in IMSR, 263 have one as live mice.

Below the strains, each experiment is one sentence: the cross and the IMPC parameter to read in it, with every genotype (such as `Maf +/−` or `Irf4 fl/fl`) linked to the IMSR page of its gene. Each gene enters the cross in the zygosity its phenotype was recorded in: the unknown gene as IMPC tested it, and the known gene as homozygous if any MGI paper used homozygotes, otherwise as heterozygous if a paper used heterozygotes. Where the papers report the known gene only in conditional knockouts, the tissue-limited experiment comes first and the whole-animal cross second. Folded away beside it are the patterns the result could fall into, the same four on every card:

| Possible outcome | Possible interpretations |
|---|---|
| Stronger than both single mutants (↗) | Additivity or synergy |
| Similar to one or both single mutants (≈) | Masking epistasis or a shared functional mechanism |
| Closer to wild type than both single mutants (↩) | Suppression or opposing effects |
| Abnormal only in the double mutant (⊕) | Synthetic phenotype, possibly due to functional redundancy |

The four patterns are examples, not a complete classification, and the interpretations are hypotheses to test, not proof of a pathway. For example, a single knockout already at the limit of the measurement leaves the comparison undecided. The [Notes](https://larc-tsukuba.github.io/TSUGIITO/notes.html#designs) on the site define each word and give the rules that hold for every cross: littermate controls, double heterozygotes where a knockout does not survive, and the controls a tissue-limited knockout needs.

A card carries no cross when its only link is a shared GO term, whose meaning varies from term to term. If a cross has supporting evidence but IMSR lists no usable mouse of the known gene, the card explains why it cannot propose that cross.

## Example: a gene with no phenotype reported in MGI

Choose *Gene* and enter *Mylip*. MGI reports no knockout phenotype of Mylip, and its knockout has seven IMPC findings, all not yet reported in MGI: four behavioural, one haematological and two in circulating alkaline phosphatase. Hyperactivity has two cards in the first row of the table above, the cards checked in the paper.

1. **Mylip and Vldlr (hyperactivity, rank 14 of 234).** The card shows that Mylip ubiquitinates Vldlr and lowers its amount, and that the Vldlr knockout is hyperactive. Losing Mylip should therefore *raise* Vldlr, the opposite of the change in the Vldlr knockout. This pair is worth an experiment only if you have a reason to expect too much Vldlr to act like too little, or another route from Mylip to the trait.
2. **Mylip and Frmd5 (hyperactivity, rank 8 of 234).** Both belong to the ezrin/radixin/moesin-like family, and the Frmd5 knockout shows increased vertical activity. The cross asks whether the two genes cover for each other: a double knockout more severe than both single knockouts would fit redundancy, though additive effects can give the same picture.

Cards whose known gene is reported in MGI papers but not found by IMPC add six more: three for hyperactivity (Ldlr, Myo7a, Usp2), one for increased mean corpuscular hemoglobin (Epb41) and one for each of the two alkaline phosphatase findings (Rdx). Four of these (Myo7a, Epb41 and both Rdx cards) rest only on protein-family evidence, so they are listed at the end of their phenotypes. The other three behavioural findings have no card. Comparing the cards shows what each candidate offers before you choose an experiment.

## What TSUGIITO does not tell you

- **"Not yet reported in MGI" means "not annotated by MGI".** A phenotype may be reported in a paper that MGI has not curated.
- **A relation shows that two genes are connected, not that the connection produces the phenotype.** The cross on the card says how to test it.
- **The card writes no hypothesis.** Release 1.0.0 carried a *Hypothesis* section written from the relation type by fixed templates. It was removed because a template cannot decide which explanation the records support: where one gene inhibits the other and both knockouts share a phenotype, too much and too little activity are both possible. Which explanation is worth testing depends on what you know about the genes, so that is yours to write.
- **Coverage is limited.** Of about 27,000 IMPC findings in adult homozygous knockouts that are not yet reported in MGI, 1,862 have a card of the kind checked in the paper. Phenotype terms for lethality and viability are not included. Most published double-mutant pairs do not reach the score threshold either, so a missing card does not mean that two genes are unrelated.

## Data in this release

The data hold 49,729 cards; the site shows 47,880 of them.

| Cards (rows of the table above) | Number |
|---|---|
| Adult homozygous knockouts; known gene also found by IMPC (checked in the paper) | 2,805 over 157 phenotype terms |
| Adult heterozygous knockouts; known gene also found by IMPC | 807 |
| Known gene from other kinds of mutant mice | 1,522 |
| Known gene from MGI papers only | 33,520 |
| Embryos, late adults or hemizygotes | 11,075 |

**How the score threshold was set.** We compared 1,182 published double-mutant pairs that are not from the same gene family with comparison pairs matched for how much each gene had been studied. 2.72 is the lowest score that at most 1% of the comparison pairs reach (0.82% reach it). Of the published pairs, 199 (16.8%) reach it, 21 times as often as the comparison pairs (95% interval 14 to 34). We chose the 1% level after comparing versions of the site built at 0.1% and at 1%. This check has limits:

- The same published pairs were used to choose the evidence types, so it is not an independent confirmation, and some relations cannot be dated and may come from the double-mutant papers themselves.
- It was not limited to pairs that share a phenotype, and it says nothing about cards from embryos, late adults or hemizygotes, for which only about 30 published pairs are available.
- A single BioGRID interaction weighs 2.80, just above the threshold. 13,276 of the 44,595 cards that need the threshold (30%) rest on such an interaction alone.

**Gross pathology findings were tested again.** Part of IMPC's gross pathology (what is seen when an organ is examined after death) comes without a statistical test for the single finding. We tested each of the 1,556 findings that rest on such records alone from the records of the single animals, against wild-type animals of the same centre, procedure and sex (one-sided Fisher exact test, P < 0.0001). 434 findings pass and keep their 800 cards; 326 do not, and their 1,214 cards were removed. 796 findings had too few animals to judge; their 1,849 cards are not shown on the site but stay in the data files, marked `impc_recheck: "undecided"`. The [Notes](https://larc-tsukuba.github.io/TSUGIITO/notes.html#re-tested) on the site give the details.

**Sources.**

| Source | Version |
|---|---|
| IMPC knockout phenotypes | release 25.0 |
| MGI literature annotations | 2026 |
| Mammalian Phenotype ontology (kept at one version; MGI annotations with newer terms are not read) | 2026-07-22 |
| Molecular relations: SIGNOR, CollecTRI, TRRUST, ConnectomeDB2025, InterPro, Ensembl Compara, Gene Ontology, Reactome, BioGRID, IntAct | 2026 |
| Molecular relations: CORUM, STRING v12.0, COXPRESdb Mmu-u v22-05 | CORUM read 2026-09-05 |
| MGI curator descriptions (MouseMine), IMSR strains | read in December 2026 |
| IMPC single-animal records (IMPC API) | read on 2026-12-07 |

The exact versions, download dates and checksums are in the [data manifest](pipeline/data_manifest.tsv). Each change to the cards is recorded in the [change log](notes/PROVENANCE.md).

## Rebuild the cards locally

Install the [pipeline dependencies](pipeline/requirements.txt) in Python 3.12. Use the [data manifest](pipeline/data_manifest.tsv) to get the pinned public snapshots and prepare the listed manual inputs. Then run these commands from the repository root with your data directory.

```bash
pipeline/fetch_data.sh /path/to/data --check
pipeline/run_all.sh --data-root /path/to/data --out ./card-build
python pipeline/verify.py ./card-build/web
```

The build preserves the published card IDs used in the paper. The [pipeline guide](pipeline/README.md) explains data acquisition, fixed inputs and output files, and the [release comparison](pipeline/VERIFY.md) and [historical benchmark](pipeline/benchmark/README.md) give the verification results. To browse the cards locally, serve `docs/` with a static web server.

## Licence and citation

The [MIT licence](LICENSE) covers what we made: the code, the pages and our own data, such as the card IDs, the scores and the rules. **It does not cover the data of other databases in this repository and on the site. These stay under the terms of each source.** IMSR allows research and educational use only, CORUM is CC BY-NC 4.0, ConnectomeDB gives two different licences, and TRRUST is CC BY-SA 4.0. The [list of licences](https://larc-tsukuba.github.io/TSUGIITO/notes.html#licences) in the Notes gives the terms of every source.

Each version has its own DOI on Zenodo; please cite the version you used. All versions: Kuno A. TSUGIITO. Zenodo. [doi:10.5281/zenodo.24732717](https://doi.org/10.5281/zenodo.24732717). See also [`CITATION.cff`](CITATION.cff).
