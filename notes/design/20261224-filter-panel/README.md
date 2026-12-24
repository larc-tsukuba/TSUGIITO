# More filters panel: three layouts to choose from (2026-12-24)

Every layout keeps the same behaviour: the same choices (All, ≥10, ≥20, ≥100), the same default (All), the
same URL parameters (`filter-papers-impc`, `filter-papers-mgi`) and the same cards in the same order.
Only the controls differ.

| Option | Idea | Branch |
|---|---|---|
| A | One heading, one full-width list of choices, the count right-aligned in its own column. The row is the row already used by the Phenotype, Disease and Gene lists. | `design/filter-panel-a` (drafted on the feature branch) |
| B | One heading and one native dropdown per filter, the count inside the option text. | `design/filter-panel-b` |
| **C, chosen by the author on 2026-12-24** | One heading and one equal-width segmented control per filter, the count under the label of each segment. Screenshots of what was built: `adopted-c-*`. | `feature/paper-filter-20261224` |

Screenshots: `option-<letter>-<name>-<desktop|mobile>-<panel|page>.png`.
The case is a disease search (`#diseaseGroup=MONDO:0005071&filter-gene=Pten`), chosen because every block of
the panel is then on screen at once.

Patterns these follow, from the sites surveyed on 2026-12-24: a list of choices with a count beside each is
what PubMed (radio for a single choice, checkbox for several), UniProt, EMBL-EBI Search, Zenodo and the
Algolia refinement list all use; none of them uses a dropdown for a facet. Primer asks that a segmented
control not be used for a choice that changes the URL, which these filters do.

Option C keeps a dropdown for *Linked MGI gene · mouse model*: it offers ten models in two groups, far past the
two to five that fit a segmented control, so the dropdown is built to the height, border and radius of the
segments instead. Primer asks that a segmented control not be used for a choice that changes the address; the
author chose this layout with that in mind, and the address, Back and Forward were checked against it.
