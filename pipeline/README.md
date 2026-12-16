# Build the TSUGIITO cards

The pipeline pairs genes from adult homozygous IMPC findings with genes annotated for the same phenotype in the MGI literature. It filters candidates by molecular evidence, ranks the cards, and writes the web data.

## Run the pipeline

From the repository root, use Python 3.12 and set the input directory to your data snapshots. The shell scripts use `PYTHON` when set and default to `python`.

```bash
export PYTHON=python
data=/path/to/data
out=./card-build

"$PYTHON" -m pip install -r pipeline/requirements.txt
pipeline/fetch_data.sh "$data" --check
pipeline/run_all.sh --data-root "$data" --out "$out"
"$PYTHON" pipeline/verify.py "$out/web"
```

The [data manifest](data_manifest.tsv) lists source versions, URLs, paths, checksums, and licenses. Run `fetch_data.sh` without `--check` to download available inputs. Supply entries marked `manual` as matching snapshots. The fetcher accepts files only when their SHA-256 matches. ConnectomeDB lists different terms on its [download page](https://connectomedb.org/downloads.html) and in its [site policy](https://connectomedb.org/docs/policy.html).

Each manifest row has a stable `key`. The pipeline reads the inputs that carry a release in their file name (IMPC, Ensembl Compara, BioGRID, STRING, COXPRESdb) through `inputs.py` by key, so a new release changes only the manifest. To take a new dated snapshot, run `fetch_data.sh NEW_DATA --snapshot-from OLD_DATA --manifest-out NEW_MANIFEST`. It moves the IMPC and Ensembl Compara rows to their newest release, downloads every `download` input, takes the two species files out of the newest BioGRID archive, hard-links unchanged files and the `manual` inputs (STRING, CORUM, COXPRESdb, Orphanet, Tabula Muris Senis) from the previous snapshot, and writes a manifest with the new checksums and versions. A file that is unreadable, holds less than 80% of the lines (for archives, of the bytes or members) of the file it replaces, or has another number of columns stops the snapshot, unless its key is given with `--accept`. This check matters because the cards alone do not show such a loss: with half of IntAct missing, only 0.25% of the cards went away. For SIGNOR and BioGRID the previous file is used instead and a warning is written. `verify.py` also compares every file of the web data directory; with `--strict` it exits with status 1 unless all files are byte-for-byte identical.

The build computes Tabula Muris Senis cell-type CPM profiles from three pinned pseudobulk inputs. To use the pinned profile table instead, pass `--cell-profiles PATH` to both the fetcher and the build. Preparing pseudobulk inputs from single-cell data is outside the pipeline's scope.

The build writes `web/cards.json` and `web/hypothesis_levels.json` under the output directory, and beside them the files the page fetches: `web/{set}_index.json`, one file per card under `web/details/`, `web/card_text.json` and `web/manifest.json` (`tsugiito.web_data`). The whole cards stay in `web/cards*.json` as the complete data of the build, which is what a release deposits; `docs/data` holds the files the page fetches. It also writes the scored card table (`cards.tsv.gz`), pre-audit cards (`cards.jsonl`), and coverage of the frozen relation statements (`frozen_coverage.json`). See the [release verification](VERIFY.md) and [historical benchmark](benchmark/README.md).

Eight sets of files the page fetches are written after the build, from the same pinned inputs and the tables in `src/tsugiito/data`, and must be written again whenever the set of cards changes:

```bash
pipeline/run_after_build.sh "$data" "$out/web"
```

They are not covered by the digest in `manifest.json`; `verify.py` compares them one by one. `mp_order.json` holds the hierarchy order of the MP terms, `impc_tests.json` says, for every card whose known gene has no IMPC finding of the card's phenotype, whether IMPC tested a parameter that could have given it, and `impc_measures.json` names, for every card, the IMPC parameter whose own significant call of that gene produced the finding, with its procedure, p-value and effect size where a statistical test stands behind the call, and `notes/<gene number>.json` holds, for each known gene, what the MGI curator wrote about the published phenotypes its cards name (a gene with no description gets a file with no lines), and `imsr/<gene number>.json` lists, for every gene IMSR was read for, the strains of each kind of allele, those that can be had most readily first. `source_ids.json` holds what a card needs to link the database name after a SIGNOR or ConnectomeDB relation: the UniProt accession of the SIGNOR source entity and the name of the ConnectomeDB pair page. Each curator description in `notes/` also carries the MGI genotype whose page holds it. Since 2026-12-08 the page no longer reads `impc_measures.json`; the file is still written. `impc_datasets/<gene number>.json` holds, for each condition line of a card's IMPC finding of that underexplored gene, the IMPC supporting-data page (allele, IMPC life stage and dataset id) with the data behind it, from `src/tsugiito/data/impc_dataset_ids.tsv.gz`, which was read from the IMPC web API, not from a release file, and must be read again when the cards gain underexplored genes. `research_fields.json` is retained for older site versions. The Gene and Phenotype views use `research_topics.json`. Run `python pipeline/research_topics.py --web docs/data` to select the topic counts and similarities for both genes on the published cards. The input table was generated for the 2026.12 public cards using the [development pipeline](https://github.com/akikuno/TSUGIITO/tree/958e26e533/pipeline/refresh), its frozen MeSH profiles and descriptor names, the 2026-12-15 gene2pubmed snapshot and the PubMed cache through that date. To refresh the table, run the following from that development checkout with PUBLIC pointing to this checkout. Use a complete PubMed cache for offline builds.

```sh
PYTHONPATH=pipeline OPENBLAS_NUM_THREADS=1 python pipeline/refresh/topic_papers.py --data-root "$DATA_ROOT" --web "$PUBLIC/docs/data" --cache "$CACHE/pubmed" --offline --out "$PUBLIC/src/tsugiito/data/research_topics.tsv.gz"
python "$PUBLIC/pipeline/research_topics.py" --web "$PUBLIC/docs/data"
```

## Refresh the side tables

Some tables the build reads do not come from a file of the data manifest but from a web service, or cover only the genes of the cards. The scripts in `refresh/` write them again by fixed rules, without a person or a language model in between. They keep every raw answer in the directory given by `--raw` or `--cache` and do not ask for it twice.

| Script | Table | Source | When |
|---|---|---|---|
| `refresh/imsr.py` | `imsr_alleles.tsv`, `imsr_strains.tsv`, `imsr_strain_details.tsv` | IMSR strain reports, MouseMine | every update |
| `refresh/note_table.py` | `mgi_notes.tsv.gz` | MouseMine | every update |
| `refresh/field_papers.py` | `research_fields.tsv.gz` | gene2pubmed, PubMed, MGI, GO | every update |
| `refresh/impc_dataset_ids.py` | `impc_dataset_ids.tsv.gz` | IMPC web API | genes new on the cards; all genes on a new IMPC release |
| `refresh/impc_parameters.py` | `impc_parameters.tsv` | IMPC release files | new IMPC release |
| `refresh/pathology_calls.py` | `frozen/pathology_calls.tsv` | IMPC experiment core | new IMPC release |

Run on the answers of 2026-12-07 to 2026-12-12, each script reproduces the rows of the table it replaced (IMSR: the 6,294 genes read on 2026-12-08). The MP ontology (`mp.obo`), the opposite terms, the evidence weights and the display threshold do not change with an update.

## Monthly update

`monthly_update.py` runs every step from fetching the inputs to a commit on the branch `update-VERSION`. It works in its own clone under `~/tsugiito-update`, keeps the report of each run in `runs/VERSION`, and publishes nothing. When it is interrupted, give the same command again: the steps that are done are not repeated. No person and no language model decides anything in it.

```bash
python pipeline/monthly_update.py --version 2027.01
python pipeline/monthly_update.py --version trial --keep-inputs   # fetch nothing: the cards must come out unchanged
```

The build is compared with the one before it. An update is not published when the build or a test fails (1) or when one of the conditions in [stop_conditions.yaml](config/stop_conditions.yaml) is met (2 to 9); the script then ends with exit status 3. The run directory holds `report.md`, `comparison.json` and the lists of vanished cards, each with its reason, and new cards.

`monitor.py` reports how many of the fixed comparison pairs and of the pairs with a published double mutant (`frozen/monitor_pairs.tsv.gz`) reach the display threshold with the evidence of the current inputs. The threshold was set with evidence rewound to the year before each double mutant was reported, so this share is higher than the 1% of its definition; it is a value to watch from month to month, not a new test of the threshold. `page_counts.py` writes the numbers and versions in the Notes of the site and in the README from the data, at the places listed in [page_counts.yaml](config/page_counts.yaml).

`publish_release.py --version 2027.01 --publish` merges a finished update into `main`, copies the repository to larc-tsukuba/TSUGIITO, waits until the site shows the new version, makes the GitHub release, and waits for the DOI from Zenodo. It refuses a run that met a stop condition, a run with a new IMPC release unless `--approved` is given, and a run built before the code or the data on `main` changed. Without `--publish` it prepares both clones and pushes nothing. `scheduled_update.sh` is what the task scheduler runs on the first Saturday of a month; it publishes only with `PUBLISH=1`, and opens an issue in the development repository whenever the author is needed.

To replace a `manual` input, put the new file under a data root, change its row in the data manifest (path, version, date, SHA-256), and commit the manifest. The next update starts from the data root whose `data_manifest.tsv` names the same files.

## Stable card IDs

The [ID registry](frozen/card_ids.tsv) records the MP term ID and both genes' symbols and MGI IDs. The build reuses an ID when all five fields match, or when the term and both MGI IDs match and a gene symbol has changed; the registry then takes the new symbol. It assigns new combinations successive IDs above the highest registered ID, in candidate processing order. The output registry retains every prior entry, including cards absent from the current build. Carry that registry into the next release when publishing new cards so that citations and audit notes retain their meaning.

## Processing and provenance

- `phenotypes.py` classifies IMPC findings against MGI literature using MP ancestors and opposite terms. `build.py` pairs literature-supported genes with genes that have other annotations (G2) or lack annotations (G3). `cards.py` requires independent literature evidence for the selected term or a descendant and adds publication years from MGI.
- `relations.py` extracts the nine linking evidence types from the pinned sources: signed direct relations (SIGNOR), transcriptional regulation (CollecTRI and TRRUST), ligand–receptor pairs (ConnectomeDB), protein families (InterPro and Ensembl paralogs), shared GO molecular functions and cellular components, shared Reactome pathways, protein binding (BioGRID, IntAct, CORUM and STRING experiments, counted as one type) and co-expression (COXPRESdb). Any of them admits a candidate. The pipeline records the databases and the PMIDs behind each type of a card (`relation_sources` in `cards.tsv.gz`) and calculates within-type evidence strengths using midranks for ties. The web builder ranks the cards within each term by the decayed sum (w1 + w2/3 + w3/9 + …, weights in decreasing order) of the fixed weights ln(TP/FP) in `src/tsugiito/data/evidence_folds.tsv`; evidence from the same experiments (one group of the table) or citing a common PMID is added once. The cards of the further known genes (sets M, N and P) are kept when the decayed sum of their non-family evidence is at least `DISPLAY_THRESHOLD` (2.72, the lowest score that at most 1% of control pairs reach); cards that reach it only with protein-family evidence carry `family_tab` and are listed after the other cards of their term, with ranks that start again at 1 (`hypothesis_builder.display_group`).
- The TSV converter was ported from TSUMUGI commit `a668223ced93a62524c047e024a63546d693bef6`. The web builder applies the [direction audit](../notes/directed_audit.json) by published ID and computes the research question, the crosses and the readings of their outcomes from structured fields. It writes no hypothesis.
- The `frozen/` directory includes opposite phenotype terms, double-mutant references, relation statements, legacy IDs for matching those statements, and UniProt accessions. The [roadmap](../notes/ROADMAP.md) records the original experiment scripts.

Run `"$PYTHON" -m pytest` to test the pipeline and web builder. The [smoke fixture](fixtures/) exercises three phenotypes, evidence scoring, ID reuse and allocation, and web output.
