# Research card reference

[Search TSUGIITO](https://larc-tsukuba.github.io/TSUGIITO/) · [How to read a card](https://larc-tsukuba.github.io/TSUGIITO/guide.html#reading) · [Ranking](https://larc-tsukuba.github.io/TSUGIITO/notes.html#rank)

## Evidence linking two genes

Each card links a mouse phenotype from the International Mouse Phenotyping Consortium (IMPC) to a published observation for another gene in Mouse Genome Informatics (MGI). Candidate pairs must meet a minimum evidence score. The table describes the molecular links. A link alone cannot tell us whether the genes act through the same mechanism.

| Relation type | What it means |
|---|---|
| Direct relation | A signed regulation recorded in SIGNOR. The arrow points from the regulating gene. An arrowhead means activation and a bar means inhibition. |
| Transcriptional regulation | A transcription factor and its target gene, recorded in CollecTRI (mouse) or TRRUST (mouse) with the papers they cite. The arrow points from the transcription factor to the target. The sign (activation or repression) is shown when the database gives it. |
| Ligand–receptor | A ligand and its receptor (ConnectomeDB). |
| Protein family | A shared InterPro family of at most 100 mouse genes, or Ensembl paralogs. |
| Shared GO-MF | A shared, specific Gene Ontology molecular function. |
| Shared GO-CC | A shared, specific Gene Ontology cellular component: the place in the cell where both proteins are found. Only annotations that cite a paper and were not made by computer are used, and broader GO terms are included. |
| Protein complex | Both proteins are part of the same complex in CORUM (human or mouse). |
| Physical interaction | The two proteins interact, according to BioGRID or IntAct. The card says whether this was found in mice, in humans, or in both. Human records are used only when BioGRID marks them as low-throughput (small-scale) experiments. |
| Experimental protein links | The STRING v12.5 mouse score from experiments is at least 0.4. |
| Co-expression | The two genes are expressed together across many mouse samples: the COXPRESdb (Mmu-u v22-05) z-score is at least 3.50, which only the top 1% of comparison pairs reach. |

## Coverage and mouse strains

The first row of the table below includes adult homozygous knockouts and covers 698 distinct IMPC gene–phenotype pairs after exclusions. Several comparison genes can give rise to separate cards for one pair.

Of the 6,679 genes on the cards that have a knockout in IMSR, 277 have one as live mice. Check the [International Mouse Strain Resource](https://www.findmice.org/) for current availability.

## Data in this release

The data contain 52,918 cards. Of these, 50,927 are eligible for display.

| Cards by group | Number |
|---|---|
| Adult homozygous knockouts, MGI gene also found by IMPC | 880 over 112 phenotype terms |
| Adult heterozygous knockouts, MGI gene also found by IMPC | 292 |
| MGI gene from other kinds of mutant mice | 652 |
| MGI gene from MGI papers only | 39,102 |
| Embryos, late adults or hemizygotes | 11,992 |

The same minimum evidence score of 1.461706 applies to every set. With the current data, among 42,777 distinct phenotype-matched control pairs, 1,766 (4.13%) passed. At the next lower observed score, 1.147623, 2,448 (5.72%) passed. We chose the lowest observed positive score at which at most 5% passed, keeping ties together.

Control pairs may be biologically related. The control pass rate does not estimate the error rate among cards. Evaluation on independent pairs is still needed.

**Gross pathology records were tested again.** Part of IMPC's gross pathology (what is seen when an organ is examined after death) comes without a statistical test for the single phenotype. We tested each of the 1,556 zygosity-specific records based on such calls from the records of the single animals, against wild-type animals of the same centre, procedure and sex (one-sided Fisher exact test, P < 0.0001). Of these, 434 records passed (800 cards) and 326 failed (1,214 cards removed). 796 records had too few animals to judge; their 1,991 cards are not shown on the site but stay in the data files, marked `impc_recheck: "undecided"`. The [reassessment criteria](https://larc-tsukuba.github.io/TSUGIITO/notes.html#re-tested) are available on the website.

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

The exact versions, download dates and checksums are in the [data manifest](../pipeline/data_manifest.tsv). Each change to the cards is recorded in the [change log](PROVENANCE.md).

## Rebuild the cards locally

Install the [pipeline dependencies](../pipeline/requirements.txt) in Python 3.12. Use the [data manifest](../pipeline/data_manifest.tsv) to get the pinned public snapshots and prepare the listed manual inputs. Then run these commands from the repository root with your data directory.

```bash
pipeline/fetch_data.sh /path/to/data --check
pipeline/run_all.sh --data-root /path/to/data --out ./card-build
python pipeline/verify.py ./card-build/web
```

The build preserves the published card IDs. The [pipeline guide](../pipeline/README.md) explains data acquisition, fixed inputs and output files, and the [release comparison](../pipeline/VERIFY.md) and [historical benchmark](../pipeline/benchmark/README.md) give the verification results. To browse the cards locally, serve `docs/` with a static web server.

## Reuse

The [MIT licence](../LICENSE) applies to TSUGIITO's own software and original content. Source data retain their [individual terms](https://larc-tsukuba.github.io/TSUGIITO/notes.html#licences). IMSR permits research and educational use only. CORUM and ConnectomeDB are CC BY-NC 4.0, and TRRUST is CC BY-SA 4.0.
