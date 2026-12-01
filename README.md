<p align="center"><img src="image/tsugiito-logo.svg" alt="TSUGIITO" width="60%"></p>

# TSUGIITO

**Trait Screens Used to Generate hypotheses by Integrating Inter-gene evidence Through Ontologies**

TSUGIITO starts with a Mammalian Phenotype (MP) term. It pairs a gene with an underexplored IMPC finding with a gene established for that phenotype in the MGI-curated literature when molecular evidence links the two. Each card presents the evidence, a candidate explanation and, when the relation type implies a specific one (protein family, direct relation, ligand–receptor, shared ligand or receptor, physical interaction), a double-knockout design. Cards rank by the number of qualifying relation types; with the same number, cards with a directed relation (signed direct relation or ligand–receptor) come first, then cards rank by evidence strength.

## Browse the cards

The cards are online at <https://larc-tsukuba.github.io/TSUGIITO/>. To browse a local copy, run `python -m http.server --directory docs 8000` and open <http://localhost:8000/>. Select a phenotype at the desired resolution, optionally filter by literature gene, and select a gene in the results to open its card. For static hosting, serve the contents of `docs/` at the site root (GitHub Pages: branch `main`, folder `/docs`).

## Install and build the site data

Use Python 3.10 or later.

```sh
pip install -e .
tsugiito build-web --cards cards.jsonl.gz --ontology mp.obo --out docs/data   # writes cards.json and hypothesis_levels.json
tsugiito build-web --cards cards.jsonl.gz --ontology mp.obo --out docs/data \
  --relations relations.jsonl --uniprot-accessions function_text.tsv.gz \
  --directed-audit notes/directed_audit.json   # adds the relation statements and applies the directed-card audit
```

Plain JSONL also works. The build recomputes the ranks with the release rule. To convert and rank precomputed TSV cards, run `tsugiito hypotheses --cards cards.tsv.gz --mp-obo mp.obo > cards.jsonl`. This conversion uses the bundled ontology when `--mp-obo` is omitted. See the [roadmap](notes/ROADMAP.md) for the upstream card-generation pipeline. The relation text on the cards follows the [relation-writing protocol](notes/relation_protocol.md). Directed relations were checked against their cited papers; the results are in [`notes/directed_audit.json`](notes/directed_audit.json).

## Tests

With pytest installed, run `python -m pytest`.

## Licence and citation

[MIT](LICENSE). Citation to be added.

Related: [TSUMUGI](https://larc-tsukuba.github.io/tsumugi/).
