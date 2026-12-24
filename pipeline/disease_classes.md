# Browsing Orphanet classifications

Orphadata Science: Free access data from Orphanet. © INSERM 1999. Available on https://sciences.orphadata.com/. Data version 2026-12-14. The derived index contains selected English classification labels, paths and ORPHAcodes from the [33 classification files](https://sciences.orphadata.com/classifications/). The official download table states that all files are available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See [Orphadata's legal notice](https://www.orphadata.com/legal-notice/) (checked 2026-12-20). Include the credit, licence and changes with any redistribution.

In this release 32 XML files repeat the licence in the header. The genetic diseases file lacks that XML field and is explicitly listed on the same licensed download page. The builder accepts that omission only for its exact SHA-256. The 33 filenames and checksums are in `pipeline/disease_classes.sha256`. All have XML dates of 14 December 2026. The older `en_product3_*.xml` URLs still serve June data and are not used.

## Rebuild and check

Run after [building the disease index](human_disease.md). Python 3.10+ and standard library only. Tested on 3.13.14.

```sh
python pipeline/disease_classes.py --fetch
python pipeline/disease_classes.py --check
python -m unittest discover -s tests -p test_disease_classes.py -v
```

Only the first command writes the derived `docs/data/disease_classes.json`. Missing inputs are fetched from `https://www.orphadata.com/data/xml/`. Keep the raw XML files in `.cache/classes` for offline rebuilds and independent tests. The URLs roll forward and are not a historical archive. To refresh, review licence and source layout first, then update the digest manifest, permitted exceptions, release dates, SHA-256 of the sorted indexed disease IDs and regression tests together. Recheck coverage before using another snapshot.

## How to read the index

Each nonempty specialty root appears in `categories`. Under `nodes`, `children` points to immediate classification headings at the next level. Each heading's `ids` contains distinct searchable disease IDs in that subtree, including the node itself if indexed as a disease. Individual diseases need not have their own heading. They remain available under the original IDs in `disease.json`. Omit empty paths. An individual disease may occur in several specialties. Counts across headings need not add up.

Identical retained subtrees share a key without losing any parent paths. When a heading has distinct subtrees, an internal suffix distinguishes them and `orpha` retains the official code. Do not interpret the suffix as a disease identifier. The independent test starts at every indexed disease in each XML file, follows parent links to the root, and compares every heading path and its disease set with the generated graph.

- The 33 source specialties yield 30 nonempty roots and 2,051 headings with 2,032 distinct official codes.
- 3,342 of 3,351 diseases have classification paths. Nine indexed diseases remain discoverable by name only in this navigation scheme. Their codes are 1792003, 1792036, 1792048, 1792156, 1792322, 1792807, 1793340, 737982 and 738080. No artificial group was assigned.
- Rare endocrine disease (ORPHA:97978) includes Rare diabetes mellitus (ORPHA:101952). Its 32 indexed diseases come from neonatal diabetes mellitus (5), other rare diabetes mellitus (6), rare diabetes mellitus type 2 (5), rare insulin-resistance syndrome (13) and rare diabetes mellitus type 1 (3). Group membership does not imply a direct gene association with the broader diagnosis. No new disease or gene associations are inferred.
