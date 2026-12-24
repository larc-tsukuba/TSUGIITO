<p align="center"><img src="image/tsugiito-logo.svg" alt="TSUGIITO" width="60%"></p>

# TSUGIITO

**Trait Screens Used to Guide Investigations and Identify Targeted research Opportunities**

**Open TSUGIITO: <https://larc-tsukuba.github.io/TSUGIITO/>** (no installation or registration)

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24732717.svg)](https://doi.org/10.5281/zenodo.24732717)

## What TSUGIITO is for

The International Mouse Phenotyping Consortium (IMPC) has found tens of thousands of gene–phenotype associations in single-gene knockout mice. Most lack a matching annotation linked to a PubMed record in Mouse Genome Informatics (MGI). If your knockout shows such a phenotype, you may have no account of how the gene produces it.

TSUGIITO helps you find one. Start from the gene you study: TSUGIITO lists its IMPC phenotypes, marks which ones are **without a PMID-linked annotation under the original MGI allele criteria**, and for those it offers candidate partner genes. Each candidate is shown as a **research card** that pairs two genes for one phenotype:

- the **IMPC gene** (orange): IMPC found the phenotype in its knockout, but no matching MGI report meets the original criteria for this gene;
- the **MGI gene** (blue): MGI reports the phenotype for this gene, and a recorded molecular relation links it to the IMPC gene.

The labels refer to a particular phenotype. The same gene can appear in either role. In a gene search, *Linked* identifies the other gene.

A card holds three things, and nothing beyond them:

- **Phenotype evidence.** What IMPC found in the knockout of the IMPC gene, and what papers curated by MGI report for the linked MGI gene.
- **Linking evidence.** Scored molecular relations between the two genes, each with its source, its weight in the evidence score, and its direction where one is recorded.
- **Experimental design.** The mice that IMSR listed for each gene, where it listed any, and, on most cards, a cross that would test whether the relation produces the phenotype, with the patterns its result could fall into.

A card is a starting point for an experiment. It is not an experimental result, and it does not tell you which explanation to believe: you read the evidence and decide what to test.

## Search the development site by gene, phenotype or human disease

The 2026-12-22 build supports human disease searches and requires a PubMed ID for matching in either direction. Serve `docs/` over HTTP. Start with a mouse phenotype, human disease or mouse gene. Refine the results with filters or use Advanced search to combine terms. For example, *Maf* and *cataract* (MP:0001304) show cataract results for *Maf* in either role.

Choose **Glucose-galactose malabsorption** (CGGM, ORPHA:35710) to see a match on the MGI side only. The human association belongs to **SLC5A1**. The card links mouse *Slc5a1* to an IMPC gene–phenotype association for *Aqp1*. It does not establish a disease model. The filters determine which cards contribute to the order of grouped results. The underlying card set and evidence scores are unchanged. See the [data sources, licences and rebuild checks](pipeline/human_disease.md). The 2026-12-20 card downloads do not include the disease index.

To reproduce Fig. 4, open the [Gene table for *Cyp7a1*](https://larc-tsukuba.github.io/TSUGIITO/#gene=Cyp7a1). Phenotypes are ordered by increasing MeSH similarity. Select a research topic or its count to open the matching papers for that gene in PubMed. Topics with no matching papers have no link.

### Start from a gene

1. **Enter a mouse gene symbol in *Gene*.** Pick a suggestion or press the search button (the magnifier). Capitalization does not matter. Links beside the gene name open all of its phenotypes in IMPC and in MGI.
2. **See how many cards the gene has.** One button counts the cards where your gene is the IMPC gene, the other the cards where it is the linked MGI gene. Each button jumps to its list.
3. **Start with the phenotypes furthest from what has been written about the gene.** The first table lists IMPC phenotypes that have a published match for a linked gene. For the gene you entered, no matching report meets the original MGI allele criteria. The table puts first the phenotypes whose MGI papers are least like the papers of your gene in their MeSH terms; *Research topics* names three MeSH terms of each phenotype with the number of your gene's papers that carry each. For *Cyp7a1*, a gene of bile acid synthesis, eye phenotypes such as cataract and abnormal retina morphology come first, because hardly any of its papers carry eye topics. On the MGI reports tab, each IMPC gene and phenotype has its own rank. The queried gene is the linked MGI gene. The [notes](https://larc-tsukuba.github.io/TSUGIITO/notes.html#research-topics) explain the research topics, the order and its limits.
4. **Browse the other IMPC phenotypes.** The *Phenotype reports in MGI* column shows whether MGI already reports each phenotype; a reported phenotype lists its papers. A dash (—) means no matching MGI report under the original allele criteria. Findings without a card are listed at the end under *Other IMPC phenotypes for … (no linked gene shown)*.
5. **Click a row with a linked gene to open its card below the row. Click the same row again to close it.** The *Linking evidence* column shows the relation types that link the pair.

### Or start from a phenotype

1. **Enter a name or MP ID in *Phenotype*.** Pick a suggestion or press Enter for an exact match.
2. **Alternatively, browse the grid.** Choose an organ system, an intermediate phenotype or a specific MP term. Select one or more items to see their cards together.
3. **To narrow the results to one gene, enter its symbol in *Gene*.** The gene tables include only the selected phenotypes.
4. **For a phenotype-only search, read the ranked list.** Each row shows the IMPC gene with the conditions of its IMPC phenotype, the linked MGI gene, the number of distinct papers of the MGI gene on the displayed topics, and a small picture of each relation type. The results show 10 cards per page by default. Use the page numbers or arrows above or below the table, or choose 10, 20, 30, 50 or 100 cards per page.
5. **Click a row in the list to open its card.**

To come back to a card later, pin it with the pin at its top. Pinned cards stay open and are listed in the corner of the window; the browser keeps the list for your next visit.

## Which cards are listed, and in what order

The table below describes the card sets and their eligibility rules. The search results rank all visible sets together.

| IMPC gene: phenotype detected in | Linked MGI gene: phenotype reported in | Shown | Checked against published double mutants |
|---|---|---|---|
| Adult homozygous knockouts | MGI papers on homozygous knockouts, and also found by IMPC in adult homozygous knockouts | Score ≥ 1.461706 | Yes, in the paper |
| Adult heterozygous knockouts | as above | Score ≥ 1.461706 | No |
| Adult homozygous or heterozygous knockouts | MGI and IMPC, including additional MGI alleles or other genotypes | Score ≥ 1.461706 | No: too few published double mutants |
| Adult homozygous or heterozygous knockouts | MGI papers on eligible mouse models, not found by IMPC | Score ≥ 1.461706 | Score threshold only (see below) |
| Embryos, late adults or hemizygotes | MGI papers on eligible mouse models, whether or not IMPC found it | Score ≥ 1.461706, and only after you choose *Show* under *Untested cards* in More filters | No |

Cards that reach 1.461706 only with protein-family evidence (a paralog or a shared InterPro domain) follow the same ranking rules as the other cards.

Use **Linked MGI gene · mouse model** to filter either search view. In the IMSR table, allele names with an MGI ID link to their MGI records. The download includes the reported genotypes and IMSR stocks matched by allele ID for additional models. A transgene is mapped by the expressed gene, including a unique mouse ortholog of a human gene. Its effect need not be overexpression. The filter matches any supporting report. The card preserves all its evidence. These additional models are outside the double-mutant validation and do not imply a knockout cross. Reports in a different model may exist for the IMPC gene.

Where the MGI gene comes from a kind of mouse other than the homozygous knockout, the card names it on the line under each published phenotype, as the IMPC phenotype names its zygosity (for example, *Conditional knockout* under a phenotype of *Chd7*), because a conditional knockout removes the gene only in some tissues or at some times.

### How the list is ranked

**[Rank](docs/notes.html#rank)** is the position of an IMPC gene–phenotype pair among the filtered results. Disease searches prioritize direct human phenotype matches for the IMPC gene. Within each priority group, all searches use increasing IMPC MeSH similarity, then decreasing best remaining MGI MeSH similarity, then phenotype hierarchy and gene name. Linked MGI genes within a pair are ordered by decreasing similarity, then name. Missing values follow measured values. The evidence score determines eligibility only. The MGI reports tab also offers an optional paper-count order.

- **Source weights** are the natural logarithms of the frequencies in published double-mutant pairs divided by the matched control frequencies.
- **The evidence score** is the sum of the full weights of the evidence groups after merging overlapping records.
- **Evidence from the same experiments or the same paper is counted once.** BioGRID, IntAct, CORUM and STRING experiments often record the same binding experiments, and InterPro families and Ensembl paralogs record the same gene family, so only the largest weight of each is counted. When two kinds of evidence cite a common PubMed ID, only the larger weight is counted.
- **Remaining ties follow the original relation order and card identifier.**

The card shows each weight and whether it was added. The paper count helps locate background reading. It does not measure how often the phenotype itself was reported. At broader resolutions, each pair is ranked using its own phenotype.

## Read a card

The header shows the IMPC gene (orange) and the linked MGI gene (blue), with links to their MGI pages. The card then shows:

1. *Linking evidence*, across the card.
2. *IMPC phenotype in the screened mutant* on the left, beside *Published phenotypes in the linked MGI gene* on the right.
3. *Mouse strains and contacts*, with IMPC links and IMSR records for each gene.
4. *Crosses these strains make possible*, across the card.

On a narrow screen the two columns are stacked, the IMPC gene first. The card states no research question: why the pair is on a card is the linking evidence, and what to study with it is yours to decide.

### IMPC phenotype in the screened mutant

The phenotype IMPC recorded, with the zygosity, sex and life stage of every call behind it. Where available, each condition links to the supporting IMPC data. *Sexes combined* means that IMPC analysed both sexes together; it does not mean that each sex shows the phenotype.

### Published phenotypes in the linked MGI gene

The MGI annotations of the linked MGI gene for this phenotype or a more specific one, with links to the papers on PubMed. This is why the linked MGI gene counts as established for the phenotype. Under each annotation, up to three lines say in the MGI curator's own words what the phenotype looked like in those mice, each with a link to the MGI genotype page that holds it.

### Linking evidence

The molecular relations that link the two genes. The pictogram puts the IMPC gene on the left and the linked MGI gene on the right.

| Relation type | What it means |
|---|---|
| Direct relation | A signed regulation recorded in SIGNOR. The arrow points from the regulating gene; an arrowhead means activation and a bar means inhibition. |
| Transcriptional regulation | A transcription factor and its target gene, recorded in CollecTRI (mouse) or TRRUST (mouse) with the papers they cite. The arrow points from the transcription factor to the target. The sign (activation or repression) is shown when the database gives it. |
| Ligand–receptor | A ligand and its receptor (ConnectomeDB). |
| Protein family | A shared InterPro family of at most 100 mouse genes, or Ensembl paralogs. |
| Shared GO-MF | A shared, specific Gene Ontology molecular function. |
| Shared GO-CC | A shared, specific Gene Ontology cellular component: the place in the cell where both proteins are found. Only annotations that cite a paper and were not made by computer are used, and broader GO terms are included. |
| Protein complex | Both proteins are part of the same complex in CORUM (human or mouse). |
| Physical interaction | The two proteins interact, according to BioGRID or IntAct. The card says whether this was found in mice, in humans, or in both. Human records are used only when BioGRID marks them as low-throughput (small-scale) experiments. |
| Experimental protein links | The STRING v12.5 mouse score from experiments is at least 0.4. |
| Co-expression | The two genes are expressed together across many mouse samples: the COXPRESdb (Mmu-u v22-05) z-score is at least 3.50, which only the top 1% of comparison pairs reach. |

A protein complex, a physical interaction and an experimental protein link are all shown, but **they count as one relation type**, because they record the same kind of evidence: proteins that bind.

"Specific" for GO-MF and GO-CC means that few genes carry the term: a score of at least 0.5, where the score is 1 − ln(number of genes with the term) / ln(number of genes with any term). For 20,000 genes, this means at most about 141 genes.

We compared 705 pairs reported in double mutants with alternatives matched for the partner’s phenotype and prior publication count. For each source we used only the comparisons that could be assessed. We kept sources with a matched control frequency strictly below 5%.

### Supportive evidence

Shared Reactome pathways, GO biological processes, GXD expression sites and stages, and relationships extracted from papers by PubTator3 are shown as supportive evidence when available. They do not add points or affect the order of cards.

These observations can come from other tissues or conditions. For GO and GXD we show up to three specific shared terms or site?stage combinations, starting with those recorded for the fewest genes. PubTator3 links up to five papers and includes human genes mapped to mouse homologs.

**Directions come from the databases.** The direction of a relation is shown as SIGNOR, ConnectomeDB, CollecTRI or TRRUST records it. TSUGIITO does not check each direction against the cited papers, so read them before you plan an experiment on it. The direction does not change the score or the rank. The directions of 26 gene pairs were compared with their cited papers in December 2026 with the help of a language model; a note below the evidence of those cards gives the result and the PubMed IDs, and a direction the papers did not support was removed.

No linking evidence for a pair does not mean that the genes are unrelated. The genes may not have been studied.

### Mouse strains, contacts and crosses

**Order / Contact** opens the IMPC mouse page for an allele. Confirm with the centre which allele and material it can supply. **Allele tested by IMPC for this phenotype** identifies the measured allele. The MGI gene column marks alleles used in the cited papers. Select the IMPC heading for the full product list, including ES cells and targeting vectors.

For both genes the card lists the strains that the International Mouse Strain Resource ([IMSR](https://www.findmice.org)) held, by kind of allele (knockout, floxed, point mutation, extra copies of the gene), with the genetic background, the repository stock and whether it is held as live mice or must be recovered from sperm or embryos. Measured or cited alleles come first. Stocks for the same matching allele share a row. The paper link refers to the allele and does not establish which stock the researchers used. Select **more at IMSR** to expand the list. IMSR stock changes, so check the IMSR page linked from the card for what can be ordered now. Most knockouts are held only frozen: of the 6,679 genes on the cards that have a knockout in IMSR, 277 have one as live mice.

Below the strains, each experiment is one sentence: the cross and the IMPC parameter to read in it, with every genotype (such as `Maf +/−` or `Irf4 fl/fl`) linked to the IMSR page of its gene. Each gene enters the cross in the zygosity its phenotype was recorded in: the IMPC gene as IMPC tested it, and the MGI gene as homozygous if any MGI paper used homozygotes, otherwise as heterozygous if a paper used heterozygotes. Where the papers report the MGI gene only in conditional knockouts, the tissue-limited experiment comes first and the whole-animal cross second. Folded away beside it are the patterns the result could fall into, the same four on every card:

| Possible outcome | Possible interpretations |
|---|---|
| Stronger than both single mutants (↗) | Additivity or synergy |
| Similar to one or both single mutants (≈) | Masking epistasis or a shared functional mechanism |
| Closer to wild type than both single mutants (↩) | Suppression or opposing effects |
| Abnormal only in the double mutant (⊕) | Synthetic phenotype, possibly due to functional redundancy |

The four patterns are examples, not a complete classification, and the interpretations are hypotheses to test, not proof of a pathway. For example, a single knockout already at the limit of the measurement leaves the comparison undecided. The [Notes](https://larc-tsukuba.github.io/TSUGIITO/notes.html#designs) on the site define each word and give the rules that hold for every cross: littermate controls, double heterozygotes where a knockout does not survive, and the controls a tissue-limited knockout needs.

A card carries no cross when its only link is a shared GO term, whose meaning varies from term to term. If a cross has supporting evidence but IMSR lists no usable mouse of the MGI gene, the card explains why it cannot propose that cross.

## Example: a gene with no phenotype reported in MGI

Choose *Gene* and enter *Mylip*. MGI reports no knockout phenotype of Mylip, and its knockout has seven IMPC gene–phenotype pairs, all without an eligible PMID-linked MGI annotation: four behavioural, one haematological and two in circulating alkaline phosphatase. Hyperactivity has two cards in the first row of the table above, the set whose rules were checked in the paper. Neither pair was tested on its own.

1. **Mylip and Vldlr (hyperactivity).** The card shows that Mylip ubiquitinates Vldlr and lowers its amount, and that the Vldlr knockout is hyperactive. Losing Mylip should therefore *raise* Vldlr, the opposite of the change in the Vldlr knockout. This pair is worth an experiment only if you have a reason to expect too much Vldlr to act like too little, or another route from Mylip to the trait.
2. **Mylip and Frmd5 (hyperactivity).** Both belong to the ezrin/radixin/moesin-like family, and the Frmd5 knockout shows increased vertical activity. The cross asks whether the two genes cover for each other: a double knockout more severe than both single knockouts would fit redundancy, though additive effects can give the same picture.

Cards whose MGI gene is reported in MGI papers but not found by IMPC add six more: three for hyperactivity (Ldlr, Myo7a, Usp2), one for increased mean corpuscular hemoglobin (Epb41) and one for each of the two alkaline phosphatase phenotypes (Rdx). Four of these (Myo7a, Epb41 and both Rdx cards) rest only on protein-family evidence, so they are listed at the end of their phenotypes. The other three behavioural phenotypes have no card. Comparing the cards shows what each candidate offers before you choose an experiment.

## What TSUGIITO does not tell you

- **Matching requires a PubMed ID.** MGI annotations without one appear separately as context. They do not determine matches in either direction. A phenotype may be reported in a paper that MGI has not curated.
- **A relation shows that two genes are connected, not that the connection produces the phenotype.** The cross on the card says how to test it.
- **The card writes no hypothesis.** Release 1.0.0 carried a *Hypothesis* section written from the relation type by fixed templates. It was removed because a template cannot decide which explanation the records support: where one gene inhibits the other and both knockouts share a phenotype, too much and too little activity are both possible. Which explanation is worth testing depends on what you know about the genes, so that is yours to write.
- **Coverage is limited.** Of about 27,000 IMPC gene–phenotype pairs in adult homozygous knockouts that are without an eligible PMID-linked MGI annotation, 698 have a card of the kind checked in the paper. Phenotype terms for lethality and viability are not included. Most published double-mutant pairs do not reach the score threshold either, so a missing card does not mean that two genes are unrelated.

## Data in this release

The data hold 52,918 cards; the site shows 50,927 of them.

| Cards (rows of the table above) | Number |
|---|---|
| Adult homozygous knockouts; MGI gene also found by IMPC (checked in the paper) | 880 over 112 phenotype terms |
| Adult heterozygous knockouts; MGI gene also found by IMPC | 292 |
| MGI gene from other kinds of mutant mice | 652 |
| MGI gene from MGI papers only | 39,102 |
| Embryos, late adults or hemizygotes | 11,992 |

The same minimum evidence score of 1.461706 applies to every set. With the current data, among 42,777 distinct phenotype-matched control pairs, 1,766 (4.13%) passed. At the next lower observed score, 1.147623, 2,448 (5.72%) passed. We chose the lowest observed positive score at which at most 5% passed, keeping ties together.

Control pairs may be biologically related. The control pass rate does not estimate the error rate among cards. Evaluation on independent pairs is still needed.

**Gross pathology records were tested again.** Part of IMPC's gross pathology (what is seen when an organ is examined after death) comes without a statistical test for the single phenotype. We tested each of the 1,556 zygosity-specific records based on such calls from the records of the single animals, against wild-type animals of the same centre, procedure and sex (one-sided Fisher exact test, P < 0.0001). 434 records pass and keep their 800 cards; 326 do not, and their 1,214 cards were removed. 796 records had too few animals to judge; their 1,991 cards are not shown on the site but stay in the data files, marked `impc_recheck: "undecided"`. The [Notes](https://larc-tsukuba.github.io/TSUGIITO/notes.html#re-tested) on the site give the details.

**Sources.**

| Source | Version |
|---|---|
| IMPC knockout phenotypes | release 25.0 |
| MGI literature annotations | December 2026 |
| Mammalian Phenotype ontology (kept at one version; MGI annotations with newer terms are not read) | 2026-07-22 |
| Molecular relations: SIGNOR, CollecTRI, TRRUST, ConnectomeDB2025, InterPro, Ensembl Compara, Gene Ontology, Reactome, BioGRID, IntAct | December 2026 |
| Molecular relations: CORUM, STRING v12.5, COXPRESdb Mmu-u v22-05 | CORUM read 2026-09-05 |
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

The [MIT licence](LICENSE) covers what we made: the code, the pages and our own data, such as the card IDs, the scores and the rules. **It does not cover the data of other databases in this repository and on the site. These stay under the terms of each source.** IMSR allows research and educational use only, CORUM and ConnectomeDB are CC BY-NC 4.0, and TRRUST is CC BY-SA 4.0. The [list of licences](https://larc-tsukuba.github.io/TSUGIITO/notes.html#licences) in the Notes gives the terms of every source.

Each version has its own DOI on Zenodo; please cite the version you used. All versions: Kuno A. TSUGIITO. Zenodo. [doi:10.5281/zenodo.24732717](https://doi.org/10.5281/zenodo.24732717). See also [`CITATION.cff`](CITATION.cff).
