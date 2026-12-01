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
"$PYTHON" pipeline/verify.py "$out/web/cards.json"
```

The [data manifest](data_manifest.tsv) lists source versions, URLs, paths, checksums, and licenses. Run `fetch_data.sh` without `--check` to download available inputs. Supply entries marked `manual` as matching snapshots. The fetcher accepts files only when their SHA-256 matches. ConnectomeDB lists different terms on its [download page](https://connectomedb.org/downloads.html) and in its [site policy](https://connectomedb.org/docs/policy.html).

The build computes Tabula Muris Senis cell-type CPM profiles from three pinned pseudobulk inputs. To use the pinned profile table instead, pass `--cell-profiles PATH` to both the fetcher and the build. Preparing pseudobulk inputs from single-cell data is outside the pipeline's scope.

The build writes `web/cards.json` and `web/hypothesis_levels.json` under the output directory. It also writes the scored card table (`cards.tsv.gz`), pre-audit cards (`cards.jsonl`), and coverage of the frozen relation statements (`frozen_coverage.json`). See the [release verification](VERIFY.md) and [historical benchmark](benchmark/README.md).

## Stable card IDs

The [ID registry](frozen/card_ids.tsv) records the MP term ID and both genes' symbols and MGI IDs. The build reuses an ID when all five fields match. It assigns new combinations successive IDs above the highest registered ID, in candidate processing order. The output registry retains every prior entry, including cards absent from the current build. Carry that registry into the next release when publishing new cards so that citations and audit notes retain their meaning.

## Processing and provenance

- `phenotypes.py` classifies IMPC findings against MGI literature using MP ancestors and opposite terms. `build.py` pairs literature-supported genes with genes that have other annotations (G2) or lack annotations (G3). `cards.py` requires independent literature evidence for the selected term or a descendant and adds publication years from MGI.
- `relations.py` extracts signed direct relations from SIGNOR, shared pathways from Reactome, and other molecular evidence from the pinned sources. HumanNet-FN is used to admit candidates. Co-citation is supplemental. The pipeline calculates within-type evidence strengths using midranks for ties.
- The TSV converter was ported from TSUMUGI commit `a668223ced93a62524c047e024a63546d693bef6`. The web builder applies the [direction audit](../notes/directed_audit.json) by published ID and computes hypotheses and experimental readings from structured fields.
- The `frozen/` directory includes opposite phenotype terms, double-mutant references, the HumanNet negative-control score distribution, relation statements, legacy IDs for matching those statements, and UniProt accessions. The [roadmap](../notes/ROADMAP.md) records the original experiment scripts.

Run `"$PYTHON" -m pytest` to test the pipeline and web builder. The [smoke fixture](fixtures/) exercises three phenotypes, evidence scoring, ID reuse and allocation, and web output.
