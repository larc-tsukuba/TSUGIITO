# Import provenance

The TSUMUGI source paths below are relative to the local `TSUMUGI-dev-hypothesis/` worktree, branch `develop-guide-v1.2.0`, HEAD `a668223ced93a62524c047e024a63546d693bef6` at import. The import used the files as present in that worktree.

| TSUGIITO file | Source |
| --- | --- |
| `pyproject.toml` | `pyproject.toml` (Poetry build backend and package metadata style) |
| `LICENSE` | `LICENSE` (copyright updated) |
| `src/tsugiito/cli.py` | CLI behavior from `doc/CLI.md`, `src/TSUMUGI/argparser.py` and `src/TSUMUGI/main.py` |
| `src/tsugiito/hypothesis_builder.py` | `src/TSUMUGI/subcommands/hypothesis_builder.py` |
| `src/tsugiito/io_handler.py` | `src/TSUMUGI/io_handler.py` (`parse_obo_file` and `read_jsonl`) |
| `src/tsugiito/data/mp.obo` | `src/TSUMUGI/data/mp.obo` (default for TSV conversion) |
| `tests/test_hypothesis_builder.py` | `tests/test_hypothesis_builder.py` |
| `tests/fixtures/hypothesis_cards.tsv` | `tests/fixtures/hypothesis_cards.tsv` |
| `docs/index.html` | `experiments/20261130-12-evidence-strength/outputs/web_demo/hypothesis_artifact.html` in TSUMUGI-experiments (state of 2026-12-01 08:52): the page code with the embedded card data moved to `docs/data/cards.json` and loaded at start |
| `docs/data/cards.json`, `docs/data/hypothesis_levels.json` | Built by `tsugiito build-web` from the cards of that preview (card text, including the 20 pilot cards with relation text from UniProt) with the ranks and evidence strengths of `experiments/20261130-12-evidence-strength/outputs/cards_v3.jsonl.gz` (number of relation types, then evidence strength) |

`.gitignore`, `README.md`, `notes/ROADMAP.md`, `notes/PROVENANCE.md`, `src/tsugiito/__init__.py` and `docs/.nojekyll` were written for this repository. The logo drafts and generator in `image/` were already present.

Correction on 2026-12-01: the relation text of card A000845 (Fgf23 x Spred1) was replaced by the output of protocol run A in `experiments/20261130-14-uniprot-function-overlap/outputs/relation_run_A.json` of TSUMUGI-experiments (`relation_protocol.md` version 0.1). Both independent protocol runs graded this card `none`, because the Fgf23 function description in UniProt does not mention FGF signalling or MAP kinase; the earlier text, graded `specific`, had drawn on knowledge outside the descriptions.

Relation statements, 2026-12-01: `docs/data/cards.json` was rebuilt with `tsugiito build-web --relations ... --uniprot-accessions ...` from the previous `cards.json` (the pilot fields `relation_text`, `relation_grade` and `relation_sources` removed), the relation statements of all 2,106 cards written under `notes/relation_protocol.md` version 0.2 (`experiments/20261130-14-uniprot-function-overlap/release_v02/relations_v02.jsonl` in TSUMUGI-experiments; UniProt release 2026_04) and the UniProt accessions in `experiments/20261130-14-uniprot-function-overlap/outputs/function_text.tsv.gz`. All other card fields and `hypothesis_levels.json` are unchanged. This replaces the 20-card pilot text, including the earlier correction of card A000845, which protocol version 0.2 grades `specific`.

Ranking, 2026-12-01: the release rule now orders cards with the same number of relation types by the relation types present (most specific first: direct relation, ligand–receptor, shared ligand, shared receptor, protein family, GO molecular function, pathway, functional network, physical interaction) before evidence strength. `docs/data/cards.json` was rebuilt with `tsugiito build-web`, which now recomputes the ranks; only `rank_within_term` changed (1,693 of 2,106 cards; the rank-1 card changed in 29 terms).

Ranking, 2026-12-01 (later the same day): the type-first rule above was replaced by a narrower one. With the same number of relation types, cards that carry a directed relation (signed direct relation or ligand–receptor) come first; the rest of the original release rule (evidence strength, then top relation and card id) is unchanged. Compared with the original release ranks, 282 of 2,106 cards change rank and the rank-1 card changes in 4 terms.

Hypotheses and relation sub-grades, 2026-12-01 (evening): `docs/data/cards.json` was rebuilt with `tsugiito build-web` from the previous `cards.json` and the relation statements `experiments/20261201-07-class-grade-split/outputs/relations_v02_1.jsonl` of TSUGIITO-experiments (version 0.2 statements unchanged, with the field `class_type` added; `notes/relation_protocol.md`, section "Sub-grades of `class`"). The builder now writes the hypothesis of the 33 cards with a single directed, signed relation so that it explains the finding in the underexplored gene: the loss of that gene is followed through the signed relation to the literature gene and its knockout phenotype (`directed_hypothesis`). Only `hypothesis` (33 cards) and `relation.class_type` (all cards) changed; ranks and `hypothesis_levels.json` are unchanged.

Hypotheses of undirected cards, 2026-12-01 (night): the builder rewrites the symmetric hypothesis templates of cards without a single directed relation (shared pathway, GO molecular function, kind of molecule, protein family as a shared annotation, physical interaction, shared ligand or receptor) so that they explain the finding in the underexplored gene: the shared element, the literature gene's knockout phenotype, and the condition that loss of the underexplored gene disturbs the same element (`undirected_hypothesis`). `docs/data/cards.json` was rebuilt with `tsugiito build-web` from the previous file; only `hypothesis` changed (984 cards). The 285 protein-family cards with parallel structure were rewritten the same evening (the literature gene, still present, does not fully take over the role; 285 cards, `hypothesis` only), and the 804 cards linked only by the functional network still have no hypothesis.
