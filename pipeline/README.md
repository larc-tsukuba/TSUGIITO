# Build the TSUGIITO cards

The pipeline pairs genes from adult homozygous IMPC findings with genes annotated for the same phenotype in the MGI literature. It filters candidates by molecular evidence, ranks the cards, and writes the web data.

## Additional linked-gene models

The full build uses `pipeline/frozen/additional_alleles.tsv` and `additional_stocks.tsv`. The first pins the reviewed MGI allele-to-gene mappings, including expressed genes for transgenes. The second records IMSR stock identifiers, preservation states and links by exact allele ID (8 December 2026). Neither table defines the IMPC findings. Each build checks the current MGI allele metadata and reads single-allele phenotype reports again. A previously eligible report takes precedence. Only the expanded lists can gain cards, and no knockout cross is proposed for these models.

To refresh the two tables, first prepare and review the input snapshots in the allele-expansion experiment, including its cached transgene mappings. From the repository root run `python pipeline/freeze_additional.py ../TSUGIITO-experiments/experiments/20261214-06-mgi-allele-expansion` with that experiment's environment. Review both diffs before rebuilding. New alleles require a new mapping snapshot.

## IMPC orders

The post-build step reads the reviewed IMPC 25.0 mouse contact snapshot (14 December 2026) in `pipeline/frozen/impc_orders.tsv`. It matches IMPC assertions to each finding by gene, MP term, analysis group and allele ID. The page reads `impc_orders.json` on first opening a card. The directory has no role in scoring, stock counts or crosses.

To refresh after a new audit, run `python pipeline/impc_orders.py --web docs/data --data-root DATA_ROOT --ontology src/tsugiito/data/mp.obo --refresh-from ../TSUGIITO-experiments/experiments/20261214-09-impc-order-coverage` from the repository root. Review the frozen table and update the date in Notes. Only verified mouse pages with a contact get a direct link. Other destinations distinguish a gene page, a missing contact and non-mouse products.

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

The [data manifest](data_manifest.tsv) lists source versions, URLs, paths, checksums, and licenses. Run `fetch_data.sh` without `--check` to download available inputs. Supply the initial TMS tables as matching snapshots. The fetcher accepts files only when their SHA-256 matches. When a licence changes here, change it in the [Notes of the site](../docs/notes.html) as well.

Each manifest row has a stable `key`. The pipeline reads the inputs that carry a release in their file name (IMPC, Ensembl Compara, BioGRID, STRING, COXPRESdb) through `inputs.py` by key, so a new release changes only the manifest. To take a new dated snapshot, run `fetch_data.sh NEW_DATA --snapshot-from OLD_DATA --manifest-out NEW_MANIFEST`. It moves the IMPC, Ensembl Compara, STRING and COXPRESdb rows to their newest release, downloads every `download` input, takes the two species files out of the newest BioGRID archive, hard-links unchanged files from the previous snapshot, and writes a manifest with the new checksums and versions. A file that is unreadable, holds less than 80% of the lines (for archives, of the bytes or members) of the file it replaces, or has another number of columns stops the snapshot, unless its key is given with `--accept`. This check matters because the cards alone do not show such a loss: with half of IntAct missing, only 0.25% of the cards went away. For SIGNOR, BioGRID, STRING, COXPRESdb, CORUM and Orphanet the previous file is used instead and a warning is written; the two STRING files always come from one release. `verify.py` also compares every file of the web data directory; with `--strict` it exits with status 1 unless all files are byte-for-byte identical.

The build computes Tabula Muris Senis cell-type CPM profiles from three pinned pseudobulk inputs. To use the pinned profile table instead, pass `--cell-profiles PATH` to both the fetcher and the build. Preparing pseudobulk inputs from single-cell data is outside the pipeline's scope.

The build writes `web/cards.json` and `web/hypothesis_levels.json` under the output directory, and beside them the files the page fetches: `web/{set}_index.json`, one file per card under `web/details/`, `web/card_text.json` and `web/manifest.json` (`tsugiito.web_data`). The whole cards stay in `web/cards*.json` as the complete data of the build, which is what a release deposits; `docs/data` holds the files the page fetches. It also writes the scored card table (`cards.tsv.gz`), pre-audit cards (`cards.jsonl`), and coverage of the frozen relation statements (`frozen_coverage.json`). See the [release verification](VERIFY.md) and [historical benchmark](benchmark/README.md).

Nine sets of files the page fetches are written after the build, from the same pinned inputs and the tables in `src/tsugiito/data`, and must be written again whenever the set of cards changes:

```bash
pipeline/run_after_build.sh "$data" "$out/web"
```

They are not covered by the digest in `manifest.json`; `verify.py` compares them one by one. `mp_order.json` holds the hierarchy order of the MP terms, `impc_tests.json` says, for every card whose known gene has no IMPC finding of the card's phenotype, whether IMPC tested a parameter that could have given it, and `impc_measures.json` names, for every card, the IMPC parameter whose own significant call of that gene produced the finding, with its procedure, p-value and effect size where a statistical test stands behind the call, and `notes/<gene number>.json` holds, for each known gene, what the MGI curator wrote about the published phenotypes its cards name (a gene with no description gets a file with no lines), and `imsr/<gene number>.json` lists, for every gene IMSR was read for, the strains of each kind of allele, those that can be had most readily first. `cre/<phenotype number>.json` holds, for every phenotype of a card, the Cre lines found in MGI genotypes annotated to that phenotype or a descendant term, linked by PMID to genotype IDs and candidate genes, with the organ systems MGI records them as expressed and as not expressed in and the strains IMSR holds (`pipeline/cre_lines.py`, from the MGI phenotype and recombinase reports). `source_ids.json` holds what a card needs to link the database name after a SIGNOR or ConnectomeDB relation: the UniProt accession of the SIGNOR source entity and the name of the ConnectomeDB pair page. Each curator description in `notes/` also carries the MGI genotype whose page holds it. Since 2026-12-08 the page no longer reads `impc_measures.json`; the file is still written. `impc_datasets/<gene number>.json` holds, for each condition line of a card's IMPC finding of that underexplored gene, the IMPC supporting-data page (allele, IMPC life stage and dataset id) with the data behind it, from `src/tsugiito/data/impc_dataset_ids.tsv.gz`, which was read from the IMPC web API, not from a release file, and must be read again when the cards gain underexplored genes. `research_topics.json` holds, for each phenotype of a card and each of its two genes, the MeSH similarity between the MGI papers of the phenotype and the papers of the gene, which orders the gene view, and the three MeSH topics of the phenotype with the papers of the gene that carry each (`pipeline/research_topics.py`); it comes from `src/tsugiito/data/research_topics.tsv.gz`, which covers every IMPC finding without an MGI report and must be rebuilt when the findings change. `topic_papers/<gene number>.json` holds, for each gene of `research_topics.json`, the PMIDs behind each of its topic counts, the larger first; the page fetches the file when a count is pointed at or clicked and opens the papers in PubMed (at most 700 PMIDs in one address, the rest as a text file). It comes from `src/tsugiito/data/topic_pmids.tsv.gz`, which `refresh/topic_papers.py` writes beside `research_topics.tsv.gz`.

## Refresh the side tables

Some tables the build reads do not come from a file of the data manifest but from a web service, or cover only the genes of the cards. The scripts in `refresh/` write them again by fixed rules, without a person or a language model in between. They keep every raw answer in the directory given by `--raw` or `--cache` and do not ask for it twice.

| Script | Table | Source | When |
|---|---|---|---|
| `refresh/imsr.py` | `imsr_alleles.tsv`, `imsr_strains.tsv`, `imsr_strain_details.tsv` | IMSR strain reports, MouseMine | every update |
| `refresh/imsr_cre.py` | `imsr_cre_strains.tsv` | the IMSR strain reports of `refresh/imsr.py` | every update |
| `refresh/note_table.py` | `mgi_notes.tsv.gz` | MouseMine | every update |
| `refresh/topic_papers.py` | `research_topics.tsv.gz`, `topic_pmids.tsv.gz` | gene2pubmed, PubMed, the frozen MeSH profiles | every update |
| `refresh/mesh_profiles.py` | `config/mp_mesh_papers.tsv.gz`, `config/mesh_idf.tsv.gz` | MGI phenotype reports, PubMed | once a year, with the MeSH tree of the year |
| `refresh/mesh_tables.py` | `config/mesh_trees.txt.gz`, `config/mesh_names.tsv.gz`, `config/mesh_check_tags.tsv` | NLM MeSH descriptor file | once a year |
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

`monitor.py` reports how many of the fixed comparison pairs and of the pairs with a published double mutant (`frozen/monitor_pairs.tsv.gz`) reach the display threshold with the evidence of the current inputs. The threshold was set with evidence rewound to the year before each double mutant was reported, so this share is higher than the 1% of its definition; it is a value to watch from month to month, not a new test of the threshold. `page_counts.py` writes the numbers and versions in the Notes of the site and in the README from the data, at the places listed in [page_counts.yaml](config/page_counts.yaml). `downloads.py` packs the cards into the files of the page "Use in AI chat" (`docs/files`), with the texts in [config/file_texts](config/file_texts). The [MCP server](../mcp/README.md) holds its own copy of the data and is brought up to date by hand.

### Web release and submission checks

Before publication, commit a review under `manuscript/web-releases/VERSION.json` in the experiments repository. The guard verifies the reviewed Git tree (excluding the separately checked citation), development commit ID, release metadata and recorded checks for scientific inputs, downloads, tests, browser behaviour and redistribution. Monthly updates also require the separate licence review. Missing or incomplete evidence blocks publication.

After archiving, add the version DOI to the article and verify each analysis against the release it used. Before submission, record the author's explicit selection as `投稿版: YYYYMMDD_NN` in STATUS.md and run the live check with `--submission YYYYMMDD_NN`. It verifies package checksums, the archived study and its claims, and the public version and DOI. Check figures, examples and supplementary material against the corresponding releases as well.

For a manual release, first commit and push the new website version in development. Run `python pipeline/release_citation.py --prepare VERSION` in that clean development checkout. Review, commit and push the prepared `CITATION.cff` in development before copying the checked version to the public clone. This sets the release label and date and restores the all-versions DOI so that an older version DOI cannot enter a new tag. The monthly merge does this automatically.

Run `python pipeline/manuscript_guard.py --web PUBLIC_CLONE --version VERSION` before pushing the checked commit. After deployment add `--live` to compare the delivered page, Notes, metadata and indexes. Only after the separate distribution-rights review and authorization to publish, append `--publish-notes FILE` to the live command. This repeats both checks and pins the release to the verified public main commit. Never invoke GitHub Release directly. The check does not grant distribution rights or permission to publish.

Both publication paths wait up to 24 hours for Zenodo after creating the release. Run the manual command from development or specify its clean checkout with `--development DEV_CLONE`. The record must match the version, the TSUGIITO concept DOI, the record ID and the public GitHub tag. The publisher checks the reviewed tree and live site again, commits the version DOI and publication date to `CITATION.cff` on development main, then copies that committed file to public main. The original tag and archive remain unchanged. The public guides read the public citation file and show the version DOI only when the page version matches. Until then, or if the file cannot be read, the guides label the reference as applying to all versions.

If Zenodo is late, use `--live --sync-citation` in place of `--live --publish-notes FILE` for the same authorized release. For a monthly run with the release recorded in `state.json` but no `version_doi`, rerun the same authorized publication command. Neither retry creates a release. Both clones must be clean and current. If a push failed, review any unpushed citation commit before retrying.

`publish_release.py --version 2027.01 --publish` merges a finished update into `main`, copies the repository to larc-tsukuba/TSUGIITO, waits until the site shows the new version, makes the GitHub release, and waits for the DOI from Zenodo. It refuses a run that met a stop condition, a run with a new IMPC release unless `--approved` is given, and a run built before the code or the data on `main` changed. Without `--publish` it prepares both clones and pushes nothing. `scheduled_update.sh` is what the task scheduler runs on the first Saturday of a month; it publishes only with `PUBLISH=1`, and opens an issue in the development repository whenever the author is needed.

The monthly fetch checks Figshare article 12654728 against the previous TMS inventory (initially the checksums of the 39 original h5ad files in tms_baseline.json). Metadata changes alone do not trigger aggregation. A changed or added tissue triggers verified raw file retrieval, pseudobulk aggregation and profile calculation together. Missing tissues stop the run for review. An unavailable API retains the previous tables with a warning. Keep inventory.json with the snapshot. The initial external profile path remains valid until the first raw change. Use --keep-releases for an offline TMS replay.

## Stable card IDs

The [ID registry](frozen/card_ids.tsv) records the MP term ID and both genes' symbols and MGI IDs. The build reuses an ID when all five fields match, or when the term and both MGI IDs match and a gene symbol has changed; the registry then takes the new symbol. It assigns new combinations successive IDs above the highest registered ID, in candidate processing order. The output registry retains every prior entry, including cards absent from the current build. Carry that registry into the next release when publishing new cards so that citations and audit notes retain their meaning.

## Processing and provenance

- `phenotypes.py` classifies IMPC findings against MGI literature using MP ancestors and opposite terms. `build.py` pairs literature-supported genes with genes that have other annotations (G2) or lack annotations (G3). `cards.py` requires independent literature evidence for the selected term or a descendant and adds publication years from MGI.
- `relations.py` extracts the nine linking evidence types from the pinned sources: signed direct relations (SIGNOR), transcriptional regulation (CollecTRI and TRRUST), ligand–receptor pairs (ConnectomeDB), protein families (InterPro and Ensembl paralogs), shared GO molecular functions and cellular components, shared Reactome pathways, protein binding (BioGRID, IntAct, CORUM and STRING experiments, counted as one type) and co-expression (COXPRESdb). Any of them admits a candidate. The pipeline records the databases and the PMIDs behind each type of a card (`relation_sources` in `cards.tsv.gz`) and calculates within-type evidence strengths using midranks for ties. The builder ranks cards within each term by the sum of the weights ln(TP/FP) in src/tsugiito/data/evidence_folds.tsv. It retains the largest weight per group and merges groups that share a PMID, keeping only the largest weight of each merged group. Across all sets, the minimum score is 1.461706 after rounding to six decimal places. Cards reaching this score only with protein-family evidence carry the family_tab flag and receive separate ranks after other cards of the term.
- The TSV converter was ported from TSUMUGI commit `a668223ced93a62524c047e024a63546d693bef6`. The web builder applies the [direction audit](../notes/directed_audit.json) by published ID and computes the research question, the crosses and the readings of their outcomes from structured fields. It writes no hypothesis.
- The `frozen/` directory includes opposite phenotype terms, double-mutant references, relation statements, legacy IDs for matching those statements, and UniProt accessions. The [roadmap](../notes/ROADMAP.md) records the original experiment scripts.

Run `"$PYTHON" -m pytest` to test the pipeline and web builder. The [smoke fixture](fixtures/) exercises three phenotypes, evidence scoring, ID reuse and allocation, and web output.

### Reusing monthly aggregates

Monthly runs still check the upstream services and verify the input manifest. Source aggregates in snapshots/cache/aggregates are keyed by the input SHA-256 values, analysis code, environment and applicable dependencies (gene mappings, selected pairs, term limits or reference IDs). The card and monitor pair sets have separate caches. A missing or damaged entry is recomputed. The first run populates these local caches.

For an exact match of the checked manifest, pipeline, settings, frozen tables, package data and runtime, the job can copy an earlier verified build from the same installation. The original build date remains in the data manifest. The release number, checks, comparisons and release report still run. Changing a dependency invalidates its aggregate and triggers card assembly. Trial runs do not reuse entire builds. Files without reliable release information may still require downloading to compare content. The checks do not imply that every web request or intermediate calculation can be skipped.

### December 2026 integration check

The 1.461706 display rule admitted 1.5618% of 118,200 weighted comparison rows on the original inputs (STRING v12.0). The existing 1.5 multiplier gives an upper limit of 2.3427% for condition 6. The 1,182 reported rows are monitored separately. The comparison share is a drift check, not a false-positive estimate.

After installing a live refresh locally, imsr_exact.py matches IMPC and cited alleles to the 27 full reports from that same run. Each shard carries the final page version and retrieval date. A missing report or unresolved cited ID stops the run. Input-only trials omit this web-service step. Run monthly_update.py directly in a separate --home with a unique --version for a non-publishing rehearsal. It makes a local commit only. Do not invoke the scheduled wrapper for a private test because it also creates an issue.

## Monthly redistribution review

After the local candidate commit, exit 3 blocks publication until an author completes
`runs/VERSION/licence_review.json` outside the repository. Enter the reviewer and, for
each entry, dated evidence (terms URL or permission reference and permitted scope)
and set approved to true only after checking the current provider terms, including
IMSR and PubMed, attribution, noncommercial and share-alike obligations, downloadable
derivatives and permanent redistribution through GitHub and Zenodo. Check code and
data notices separately. Leave unresolved entries false. Never publish private correspondence.
The manifest does not track remote policy changes. Review each release manually.

Repeat the same monthly command to recheck without rebuilding. Quality stops remain
in force. Use a fresh run for a changed candidate. The publisher repeats the check
even with --approved. Only the citation version, release date and the reset to the all-versions DOI may change before tagging. The verified version DOI and publication date are added after archiving.

## Optional comparison indexes

After generating the card sets and both disease indexes, run the following
from the repository root with Python 3.11 or newer and the build dependencies.
Use the same input snapshot as the cards. Add `--check` to compare regenerated
bytes. Both indexes carry the card manifest version. A missing or stale
index leaves the search usable without that annotation.

```sh
python pipeline/parent_reports.py DATA_ROOT
python pipeline/model_similarity.py DATA_ROOT .cache/phenodigm-20261223.json --fetch
```

The first command extracts cited direct parent annotations from the existing
MGI single-gene literature classes using MP is_a edges. It never propagates
a sibling paper or changes eligibility. The second joins individual IMPC
assertions to [IMPC PhenoDigm](https://www.mousephenotype.org/help/programmatic-data-access/phenodigm-results/)
by marker, allele, zygosity and stage. It keeps only associated ORPHA IDs.
The [IMPC data](https://www.mousephenotype.org/help/) are CC BY 4.0. Scores
are the mean of the two normalized components. See docs/notes.html#similarity.
The 2026-12-23 Solr response had 110,028 rows and SHA-256
`ee56a53aaf7b46d3e28b862326158be2194f9bbba96e2a4f04f277660c7591fe`.
The endpoint changes over time. Preserve the response for an exact rebuild.
Use a new cache name for each refresh, and check the source terms and data
before replacing the derived index.
