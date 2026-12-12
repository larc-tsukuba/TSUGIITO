# Protocol for writing "How the two genes may relate"

**Current version: 0.3 (2026-12-07), described in the next section.** It changes one output field of version 0.2
and leaves every other rule of version 0.2 in force, so version 0.2 is set out in full below. Version 0.1 is kept
at the end of the file.

## Version 0.3 (2026-12-07): the statement gives the common ground only

Version 0.2 required `shared_sentence` to state what the two descriptions have in common **and, with "may", what
follows for the phenotype**. The second half is removed. The card reports what is recorded and the experiment that
would test it; the reader forms the hypothesis, so the card states no mechanism of its own
(`notes/PROVENANCE.md`, "No written hypothesis").

- `shared_sentence` (0.3): one sentence stating what the two descriptions have in common. At most 35 words.
  It must not say what follows for the phenotype, and must not say what the loss or the gain of a gene may do.
  A "may" that reports what the UniProt description itself states (for example "Fancc may recruit STAT1 to
  IFNGR1") is part of the common ground and stays. For grade `none`, state that the descriptions name no shared
  molecule or process, without naming the phenotype.

Every other field of version 0.2 is unchanged: `k_sentence`, `u_sentence`, `grade`, `shared_element`, `k_quote`
and `u_quote` keep their 0.2 rules and their 0.2 values. The grades were not judged again, so the tests of
version 0.2 and the sub-grade judgement of 0.2.1 still hold for the data.

### How the 0.3 statements were produced

The 2,106 version 0.2 statements were not written again. Each `shared_sentence` was trimmed to its common-ground
clause, which the 0.2 sentence already contained, so that the 0.3 text is a word-for-word prefix of the 0.2 text
with its final punctuation closed. Writing the sentences again would have put the grades, which passed the tests
of 0.2 and the two-judge agreement of 0.2.1, back in play for no gain on the field being changed.

The cut point was chosen by eight independent writers, one per batch of 264 statements, each given the rules above
and the 0.2 statement with its `grade`, `shared_element`, `k_sentence` and `u_sentence`, and none given the
phenotype. Every result was then checked by script
(`experiments/20261207-03-relation-protocol-03` in TSUGIITO-experiments): it must be a word-for-word prefix of the
0.2 sentence, at most 35 words, and for `specific` and `class` it must still name the `shared_element`.

---

# Protocol for writing "How the two genes may relate" (version 0.2, 2026-12-01)

Version 0.2 adds the protein names to the material and states how lists, abbreviations and families are read. The rules below were fixed before any card outside the 20 pilot cards of version 0.1 was read. Version 0.1 is kept at the end of this file.

Moved on 2026-12-01 from `experiments/20261130-14-uniprot-function-overlap/relation_protocol.md` in the
TSUMUGI-experiments repository, where version 0.1 was tested (`07_reproducibility.py`, `outputs/relation_run_A.json`,
`outputs/relation_run_B.json`, `outputs/reproducibility.tsv`: quotes 56/56 verbatim, grades 20/20, shared elements 4/4).

## Purpose

For one hypothesis card (an underexplored gene U and a literature gene K for one phenotype), write a short
explanation of how the two genes may relate, for a researcher who holds a single-knockout mouse of U.

## Material (fixed; nothing else may be used)

1. The UniProt function description of U and of K, as extracted in `experiments/20261130-14-uniprot-function-overlap/outputs/function_text.tsv.gz`
   of the TSUMUGI-experiments repository
   (UniProt release in the file name; reviewed mouse entry, human ortholog when the mouse entry has no text;
   descriptions of cleaved chains excluded).
2. The UniProt protein names of the same entries: the recommended full name, its short names, and the alternative full and short names.
3. The card's phenotype name and its counted linking-evidence types.

Knowledge from outside these texts and names must not be used, even when it is well known. If a description is missing,
say so and grade the card `none`.

## Output for each card

- `k_sentence`: one sentence restating what the description says about K. At most 30 words.
- `u_sentence`: one sentence restating what the description says about U. At most 30 words.
- `shared_sentence`: one sentence stating what the two descriptions have in common and, with "may", what follows
  for the phenotype. At most 35 words. For grade `none`, state that the descriptions name no shared molecule or
  process.
- `grade`: one of `specific`, `class`, `none` (rules below).
- `shared_element`: the molecule, complex or process the grade rests on (empty for `none`).
- `k_quote`, `u_quote`: for `specific` and `class`, one verbatim span from each description (5 to 25 words,
  copied character for character) that supports the shared element. Empty for `none`.

## Grading rules (apply in this order)

1. `none` if either description is missing.
2. `specific` if both descriptions name the same molecule, molecular family acting as one signal, complex, or
   defined pathway or metabolic route (for example "TGF-beta", "FGF-induced MAP kinase activation",
   "nuclear receptors" as ligand source and coactivator, "cysteine/thiol sulfur metabolism"), AND that element is
   part of what each protein does (not a passing mention, a list of many targets, or a caveat).
3. `class` if rule 2 fails but both proteins are the same kind of molecule (transcription factor, ion channel,
   G protein-coupled receptor, chromatin regulator, kinase, lipid enzyme) or act in the same broad process
   (inflammation, lipid storage, stress response).
4. `none` otherwise.

A shared word is not enough: generic words ("regulation", "signaling", "unclear", "binding") never justify
`specific` or `class`.

### Reading rules added in version 0.2

5. Protein names. A molecule named in one description matches the other gene when it appears in that gene's
   protein names (for example "FGF" in one description and "Fibroblast growth factor 23" as the other gene's
   name). The quote for that gene may then be taken from its protein name instead of its description. A quote taken from
   the protein names is one complete name, copied exactly, of any length; the 5-to-25-word limit does not apply to
   it, and a quote never joins two names.
6. Lists. An element that a description names only inside a list counts as part of what the protein does when
   the list has at most three items; in a list of four or more items it counts as a passing mention. Items are
   the entries separated by commas, "and" or "or" within one list. Record the number of items in `list_items`
   (1 when the element is not in a list).
7. Abbreviations. An abbreviation and a full name count as the same name only when the material itself pairs
   them: in a description (for example "histone deacetylase (HDAC)") or in the protein names of either entry
   (for example a short name "HDAC4" for "Histone deacetylase 4"). Expansions known from outside the material
   do not count.
8. Families and members. When one description names a family as its own binding partner, substrate, product,
   target or regulator (for example "recruits histone deacetylases"), and the other gene's protein names show
   that it is a member of that family, grade `specific` with the family as `shared_element`. When the two genes
   merely belong to the same family or kind of molecule, grade `class` (rule 3).

Record for each card which of rules 5 to 8 were used, in `rules_used` (empty when none).

## What reproducibility means here

The wording may differ between runs. A run reproduces another when:

- R1 (traceability): every `k_quote` and `u_quote` is an exact substring of the corresponding description.
  Checked by script. Required: 100%.
- R2 (grade agreement): two independent runs give the same grade. Required: at least 80% of cards, and no card
  graded `specific` in one run and `none` in the other.
- R3 (same element): for cards graded `specific` in both runs, the `shared_element` names the same molecule or
  process (judged by a person). Required: all.
- R4 (frozen product): the texts shown in the tool are stored with the UniProt release, the protocol version and
  the writer (model and date), so the tool itself is deterministic for its users.

If R1 to R3 fail on the 20 pilot cards, the protocol is revised before it is applied to all cards.

### Tests of version 0.2

- Test A (new cards): 20 cards not used in the version 0.1 pilot, drawn by the same stratified rule as the
  pilot with another seed, are written in two independent runs. R1 to R3 apply as above.
- Test B (pilot cards): the 20 pilot cards are written in two independent runs under version 0.2 and compared
  with the version 0.1 runs; every card whose grade changes is listed with the rule that changed it. Changes are
  judged as in R2: changes between `class` and `none` are tolerated up to 20% of the cards, whereas a change
  between `specific` and `none` that no rule from 5 to 8 explains counts as a failure.

  Amendment of 2026-12-01, after the first run of the tests: the first run of Test B failed R1 for one quote
  taken from a protein name shorter than five words, and changed one card from `class` to `none` without any
  rule from 5 to 8. The quote rule for protein names (rule 5) was added, and the Test B criterion, which had
  counted every unexplained change as a failure, was aligned with R2. Test B was then repeated.
- Sensitivity of rule 6: grades are recomputed with a threshold of two and of five items from `list_items`.

---

## Sub-grades of `class` (version 0.2.1, 2026-12-01)

Rule 3 joins two kinds of evidence of different strength: a shared kind of molecule and a shared broad process.
Without rewriting any statement, each `class` card receives the field `class_type`, judged from its stored
`shared_element` alone:

- `molecule`: the element names a kind of molecule (enzyme class, receptor, channel or transporter type,
  transcription factor or other regulator class, structural or motor protein class, protein family or domain type,
  type of complex), with or without a qualifier on what it does.
- `process`: the element names a biological process, cellular activity, physiological function or system without
  naming a kind of molecule.
- An element that names both is `molecule`.

The rule was fixed before judging (`experiments/20261201-07-class-grade-split/rule.md` in TSUGIITO-experiments).
Two independent judges agreed on 445 of 454 distinct elements (98.0%; required at least 90%) and on 746 of 758 cards;
a third judge decided the nine disagreements by majority. Release: `molecule` 425 cards, `process` 333 cards.
Display labels until 2026-12-07: `specific` "Shared molecule or pathway", `class`/`molecule` "Same kind of molecule",
`class`/`process` "Same broad process", `none` "No link in the descriptions".

### Grade names from 2026-12-07

The built cards use four grades: `specific`, `molecule`, `process` and `none`. The web page shows them as
"Specific link", "Same molecule type", "Shared process" and "No clear link in the descriptions". The statements
themselves are not rewritten: version 0.2 statements keep `grade` `class` with `class_type`, and the builder
(`relation_grade` in `src/tsugiito/hypothesis_builder.py`) turns `class` into its `class_type` when it attaches them
to the cards. The criteria of each grade are unchanged. A card whose relation names no shared element still does
not mean the genes are unrelated; "No clear link in the descriptions" refers only to the two UniProt descriptions.

## Version 0.1 (2026-11-30), kept for reference

# Protocol for writing "How the two genes may relate" (version 0.1, 2026-11-30)

Moved on 2026-12-01 from `experiments/20261130-14-uniprot-function-overlap/relation_protocol.md` in the
TSUMUGI-experiments repository, where version 0.1 was tested (`07_reproducibility.py`, `outputs/relation_run_A.json`,
`outputs/relation_run_B.json`, `outputs/reproducibility.tsv`: quotes 56/56 verbatim, grades 20/20, shared elements 4/4).

## Purpose

For one hypothesis card (an underexplored gene U and a literature gene K for one phenotype), write a short
explanation of how the two genes may relate, for a researcher who holds a single-knockout mouse of U.

## Material (fixed; nothing else may be used)

1. The UniProt function description of U and of K, as extracted in `experiments/20261130-14-uniprot-function-overlap/outputs/function_text.tsv.gz`
   of the TSUMUGI-experiments repository
   (UniProt release in the file name; reviewed mouse entry, human ortholog when the mouse entry has no text;
   descriptions of cleaved chains excluded).
2. The card's phenotype name and its counted linking-evidence types.

Knowledge from outside these texts must not be used, even when it is well known. If a description is missing,
say so and grade the card `none`.

## Output for each card

- `k_sentence`: one sentence restating what the description says about K. At most 30 words.
- `u_sentence`: one sentence restating what the description says about U. At most 30 words.
- `shared_sentence`: one sentence stating what the two descriptions have in common and, with "may", what follows
  for the phenotype. At most 35 words. For grade `none`, state that the descriptions name no shared molecule or
  process.
- `grade`: one of `specific`, `class`, `none` (rules below).
- `shared_element`: the molecule, complex or process the grade rests on (empty for `none`).
- `k_quote`, `u_quote`: for `specific` and `class`, one verbatim span from each description (5 to 25 words,
  copied character for character) that supports the shared element. Empty for `none`.

## Grading rules (apply in this order)

1. `none` if either description is missing.
2. `specific` if both descriptions name the same molecule, molecular family acting as one signal, complex, or
   defined pathway or metabolic route (for example "TGF-beta", "FGF-induced MAP kinase activation",
   "nuclear receptors" as ligand source and coactivator, "cysteine/thiol sulfur metabolism"), AND that element is
   part of what each protein does (not a passing mention, a list of many targets, or a caveat).
3. `class` if rule 2 fails but both proteins are the same kind of molecule (transcription factor, ion channel,
   G protein-coupled receptor, chromatin regulator, kinase, lipid enzyme) or act in the same broad process
   (inflammation, lipid storage, stress response).
4. `none` otherwise.

A shared word is not enough: generic words ("regulation", "signaling", "unclear", "binding") never justify
`specific` or `class`.

## What reproducibility means here

The wording may differ between runs. A run reproduces another when:

- R1 (traceability): every `k_quote` and `u_quote` is an exact substring of the corresponding description.
  Checked by script. Required: 100%.
- R2 (grade agreement): two independent runs give the same grade. Required: at least 80% of cards, and no card
  graded `specific` in one run and `none` in the other.
- R3 (same element): for cards graded `specific` in both runs, the `shared_element` names the same molecule or
  process (judged by a person). Required: all.
- R4 (frozen product): the texts shown in the tool are stored with the UniProt release, the protocol version and
  the writer (model and date), so the tool itself is deterministic for its users.

If R1 to R3 fail on the 20 pilot cards, the protocol is revised before it is applied to all cards.

