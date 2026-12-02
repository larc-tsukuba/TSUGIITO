<p align="center"><img src="image/tsugiito-logo.svg" alt="TSUGIITO" width="60%"></p>

# TSUGIITO

**Trait Screens Used to Generate hypotheses by Integrating Inter-gene evidence Through Ontologies**

**Open TSUGIITO: <https://larc-tsukuba.github.io/TSUGIITO/>** (no installation or registration)

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24732718.svg)](https://doi.org/10.5281/zenodo.24732718)

## What TSUGIITO is for

The International Mouse Phenotyping Consortium (IMPC) has found tens of thousands of gene–phenotype associations in single-gene knockout mice. Most of them have no matching annotation in the literature curated by Mouse Genome Informatics (MGI). If your knockout shows such a phenotype, you may have no account of how the gene produces it.

TSUGIITO helps you find one. Start from the gene you study: TSUGIITO lists its IMPC findings, marks which ones are **not yet reported in MGI**, and for those it offers candidate partner genes. For each phenotype, it pairs each **IMPC gene** (an IMPC finding for the phenotype that is not yet reported in MGI) with a **linked known gene** (reported in MGI for the phenotype and linked to the IMPC gene by a recorded molecular relation). Each pair is shown as a **hypothesis card**:

- the evidence for the pair,
- a candidate explanation of the IMPC finding,
- for some relation types, how a double knockout would test the explanation.

A card is a starting point for an experiment. It is not a finding.

## Start from a gene

1. **Choose *Gene* and enter a mouse gene symbol.** Pick a suggestion or press *Show findings*. Capitalization does not matter.
2. **Browse the IMPC findings by organ system.** The page lists IMPC findings only; the link next to the gene name opens all phenotypes reported in MGI, including those from the literature that IMPC did not find. The status shows whether each finding is already reported in MGI. *Not yet reported in MGI* means that no knockout study curated by MGI reports the phenotype for this gene; the note in brackets says whether other phenotypes of the gene are reported.
3. **Click a gene in the *Linked known gene* column to open its card below the row.** The *Linking evidence* column shows the relation types that link the pair. The gene you searched for is the IMPC gene on that card. The list below the findings shows pairs where your gene is the linked known gene.

## Or start from a phenotype

1. **Choose a resolution.** *Top level (organ system)* lists every card of an organ system, for example all behavioural cards. *Intermediate* narrows this to a group of related terms. *Term* gives one Mammalian Phenotype term, such as *hyperactivity*.
2. **Choose the phenotype.** Click a term. The number next to each term is its number of cards. Type in *filter by name* to shorten the list.
3. **Optionally, enter a gene in *Linked known gene* and press *Apply*.** Only the cards whose linked known gene is that gene remain.
4. **Read the ranked list.** Each row shows the IMPC gene, the linked known gene, the number of relation types that link them, and a small picture of each relation type.
5. **Click a gene in the list to open its card.**

### How the list is ranked

- **More relation types rank higher.** A pair linked in several ways is a better first candidate than a pair linked in one way. The types are not fully independent evidence, because two types can rest on the same paper.
- **Among pairs with the same number of types, a directed relation ranks first.** This is a signed regulation, or a ligand acting on its receptor, because it gives the most specific explanation.
- **Remaining ties are broken by evidence strength.** A pair's evidence strength is how high it stands among all cards carrying the same relation type.

At the organ-system and intermediate resolutions, the cards of all terms below the chosen term are ranked together.

## Read a card

The header shows the IMPC gene (orange) and the linked known gene (blue, MGI), with links to their MGI pages, and the phenotype with the card's rank. The sections below appear in this order.

### Known evidence for the linked known gene

The MGI annotations of the linked known gene for this phenotype or a more specific one, with links to the papers on PubMed. This is why the linked known gene counts as established for the phenotype.

### Linking evidence

The molecular relations that link the two genes. The pictogram puts the IMPC gene on the left and the linked known gene on the right.

| Relation type | What it means |
|---|---|
| Direct relation | A signed regulation recorded in SIGNOR. The arrow points from the regulating gene; an arrowhead means activation and a bar means inhibition. |
| Ligand–receptor | A ligand and its receptor (ConnectomeDB). |
| Shared ligand or receptor | Two receptors for the same ligand, or two ligands of the same receptor. |
| Protein family | A shared InterPro family of at most 100 mouse genes, or Ensembl paralogs. |
| Shared GO-MF | A shared, specific Gene Ontology molecular function. |
| Shared pathway | A shared leaf-level Reactome pathway of 2 to 200 genes. |
| Functional network | An edge in HumanNet-FN, a functional gene network that excludes literature co-citation. |
| Physical interaction | A physical interaction recorded in BioGRID or IntAct. |

**Directed relations were checked by hand.** The directed relations behind the signed cards were checked against the papers they cite. A note below the evidence says whether the direction was confirmed, with the PubMed IDs. Where the papers did not support a direction, it was removed, and the card is treated as undirected.

### Regulatory structure

This section appears only when a relation has a single direction and sign. It asks whether that direction fits the shared phenotype:

- **Consistent:** both knockouts would be expected to change the phenotype in the same direction, and they do.
- **Inconsistent:** the relation predicts opposite changes, yet both knockouts show the same change. The card's explanation then points to another pathway.
- **Not testable:** the phenotype term has no direction, for example *abnormal behavior*.

### How the two genes may relate

This section has three short statements. The first two say what UniProt reports about the function of each protein. The third says what the two descriptions have in common. A label grades the overlap:

| Label | Meaning |
|---|---|
| Shared molecule or pathway | Both descriptions name the same molecule, complex or defined pathway. |
| Same kind of molecule | Both are the same kind of protein, for example two ion channels. |
| Same broad process | Both act in the same broad process, for example lipid metabolism. |
| No link in the descriptions | The descriptions name nothing in common. This does not mean the genes are unrelated. |
| No UniProt description for one gene | UniProt has no function description for one of the two proteins, so no comparison was possible. |

The statements were written once by a language model under a fixed protocol that requires verbatim quotes ([protocol](notes/relation_protocol.md)). They are stored with the release, so every visit shows the same text.

### Hypothesis

This is a candidate explanation of the IMPC finding. The explanation is always about the IMPC gene. It starts from the knockout phenotype of the linked known gene and runs through the relation that links the two genes:

- **Directed relation:** losing the IMPC gene changes the linked known gene, whose knockout phenotype is known.
- **Shared element** (pathway, function, family, interaction): the finding follows if losing the IMPC gene disturbs the same element.
- **Paralogs:** the linked known gene is still present but does not fully take over the role.

Cards linked only by the functional network have no hypothesis, because the network names no shared element to reason from.

### Double-knockout design

This section appears for relation types that imply a specific reading: direct relation, ligand–receptor, shared ligand or receptor, protein family and physical interaction. It says:

- which mice to compare: wild type, both single knockouts and the double knockout, at the same age and sex;
- which outcomes would be consistent with one simple model;
- when the comparison cannot decide.

These readings are not proof of a pathway. For example, a single knockout already at the limit of the measurement leaves the comparison undecided.

## Example: a gene with no phenotype reported in MGI

Choose *Gene* and enter *Mylip*. No knockout phenotype of Mylip is reported in MGI, and its knockout has seven IMPC findings, all not yet reported in MGI: four behavioural, one haematological and two in circulating alkaline phosphatase. One of them, hyperactivity, has two cards.

1. **Mylip and Vldlr (hyperactivity, rank 1 of 163 for this phenotype).** Mylip ubiquitinates Vldlr and lowers its amount, so losing Mylip should *raise* Vldlr. That is the opposite of the hyperactive Vldlr knockout, so the card marks the direction as **inconsistent** and suggests that the Mylip finding arises through another pathway.
2. **Mylip and Frmd5 (hyperactivity).** Both belong to the ezrin/radixin/moesin-like family, and the Frmd5 knockout shows increased vertical activity. The card asks whether the two share a role; a double knockout more severe than either single knockout would say yes.

The other six findings have no card: no recorded molecular relation links Mylip to a gene established for those phenotypes. Comparing the two cards shows what each candidate offers before you choose an experiment.

## What TSUGIITO does not tell you

- **"Not yet reported in MGI" means "not annotated by MGI".** A phenotype may be reported in a paper that MGI has not curated.
- **A relation shows that two genes are connected, not that the connection produces the phenotype.** The hypothesis and the double-knockout design say how to test it.
- **Coverage is limited.** Cards cover the gene–phenotype associations that a recorded relation links to an established gene: 1,641 of about 27,000 associations not yet reported in MGI. Phenotype terms for lethality and viability are not included.

## Data in this release

The release has 2,106 cards over 153 phenotype terms. They come from:

| Source | Version |
|---|---|
| IMPC knockout phenotypes | release 25.0 |
| MGI literature annotations, Mammalian Phenotype ontology | downloaded in 2026; exact versions will be listed with release 1.0.0 |
| Molecular relations: SIGNOR, ConnectomeDB2025, InterPro, Ensembl Compara, Gene Ontology, Reactome, HumanNet-FN, BioGRID, IntAct | downloaded in 2026; exact versions will be listed with release 1.0.0 |
| UniProt function descriptions | release 2026_04 |

The history of each change to the cards is in [`notes/PROVENANCE.md`](notes/PROVENANCE.md). The results of the direction check are in [`notes/directed_audit.json`](notes/directed_audit.json).

## Rebuild the cards locally

Install the [pipeline dependencies](pipeline/requirements.txt) in Python 3.12. Use the [data manifest](pipeline/data_manifest.tsv) to get the pinned public snapshots and prepare the listed manual inputs. Then run these commands from the repository root with your data directory.

```bash
pipeline/fetch_data.sh /path/to/data --check
pipeline/run_all.sh --data-root /path/to/data --out ./card-build
python pipeline/verify.py ./card-build/web/cards.json
```

The build writes to `card-build/` and preserves the published card IDs used in the paper. The [pipeline guide](pipeline/README.md) explains data acquisition, fixed inputs, and output files. See the [release comparison](pipeline/VERIFY.md) and [historical benchmark](pipeline/benchmark/README.md) for verification results. To browse the published cards locally, serve `docs/` with a static web server.

## Licence and citation

[MIT](LICENSE). Please cite the archived release: Kuno A. TSUGIITO v1.0.0. Zenodo. [doi:10.5281/zenodo.24732718](https://doi.org/10.5281/zenodo.24732718). See also [`CITATION.cff`](CITATION.cff).
