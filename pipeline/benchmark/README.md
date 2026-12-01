# Historical benchmark

Run `python pipeline/benchmark/reproduce.py` from the repository root. The script reproduces 51 proposals among 107 published pairs (7.04× the matched random rate) and 28 among 84 pairs without a protein-family relation (5.14×). Of those 28 proposals, 21 rank first within the literature gene's candidate lists.

| Frozen input | Source and use |
|---|---|
| `historical_pairs.tsv` | `20261201-04-web-equivalent-primary/outputs/historical_pairs.tsv` supplies eligibility, proposal status, family classification, and the matched random proposal rate for each pair. |
| `candidate_lists.tsv` | `20261201-06-directed-first-ranking/outputs/candidate_lists.tsv` supplies precomputed `E4` ranks. The script uses each pair's best rank across literature-gene lists (`Partner`). |

The rate ratio divides the observed proposal count by the sum of the random proposal rates for pairs with a matched control. One of the 107 pairs lacks a control, so the numerator for its ratio is 50. All 84 pairs in the restricted set have controls, giving a numerator of 28.

The frozen tables already incorporate time-filtered annotations, eligibility decisions, control results, and candidate ranks. This script aggregates those tables. Reconstructing historical inputs, resampling controls, reranking candidates, and estimating intervals are outside its scope.
