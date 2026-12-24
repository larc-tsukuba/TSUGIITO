# Mondo input for human disease navigation

[Mondo Disease Ontology](https://mondo.monarchinitiative.org/), [release 2026-12-01](https://github.com/monarch-initiative/mondo/releases/tag/v2026-12-01), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Licence and release checked on 2026-12-20 against the [official downloads page](https://mondo.monarchinitiative.org/pages/download/) and the OBO header. This module filters Mondo to human disease terms, selected synonyms, direct parent links and one-to-one mappings. Preserve credit, date, licence and indication of modifications with any downstream distribution. The Mondo licence does not license independently sourced annotations or other databases.

Run from the repository root using Python 3.10+ (standard library only, tested with 3.13.14). No website data or mouse annotations are written.

```sh
python pipeline/mondo_index.py --fetch
python -m unittest discover -s tests -p test_mondo_index.py -v
```

The command caches [mondo.obo](https://github.com/monarch-initiative/mondo/releases/download/v2026-12-01/mondo.obo) in `.cache/mondo/`. Its SHA-256 is `925a531c463303ea2c00e00ba9c9b36a9651ffcea288134f0bc5c40ee50d65b9`. For an offline run supply the same file and omit `--fetch`. Before refreshing, review terms, mappings, labels, paths and excluded synonyms, then update the pinned version, digest and regression tests together.

## Returned index

`load_mondo(path)` returns a dictionary keyed by current MONDO identifiers. Use `name` for display. Search aliases are drawn from the English edition's EXACT synonyms, including abbreviations and UK spellings. The module omits historic, dubious, ambiguous, nonhuman and misspelling tags and excludes synonym lines with OMIM, MIM, SCTID, SNOMED CT, UMLS, MedDRA or listed ICD provenance. The synonym text is otherwise taken as recorded and is not checked for spelling. No definitions are exported.

- The scope is the human disease root (MONDO:0700096) and all current MONDO descendants by direct `is_a` edges. The 22,959 terms include groups. They are not all individual diagnoses. The reader validates the graph before filtering. It keeps all direct human disease parents under `parents` and MONDO parents outside this subgraph under `other_parents`. It does not transfer evidence up or down the graph.
- Only explicit `skos:exactMatch` mappings are used. Each namespace must have one unique target per term and one unique current MONDO term per target before restriction to the human branch. The reader normalizes `Orphanet:` to `ORPHA:` and preserves leading zeros. It ignores bare cross-references and lexical matches. The `exact` field includes ORPHA (8,295), EFO (2,352) and UMLS (21,204) identifiers. The separate `medgen` field holds 21,204 MEDGEN IDs. Use these as local join keys and check downstream data rights independently. Absence of an exact mapping is inconclusive.
- MONDO:7770006 has 19 immediate body-system or component classes. Diabetes mellitus belongs to both endocrine pancreas and glucose metabolism pathways. Type 1 and type 2 are separate descendants. Hypertensive disorder is under arterial disorder within the cardiovascular branch. The snapshot tests verify each step of these paths.
