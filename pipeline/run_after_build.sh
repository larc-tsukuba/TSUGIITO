#!/usr/bin/env bash
# Write the files the page fetches that build.py does not write, in the web directory of a build.
# Usage: pipeline/run_after_build.sh DATA_ROOT WEB
set -euo pipefail
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
data=${1:?data root required}
web=${2:?web directory required}
export PYTHONPATH="$here/../src${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONHASHSEED=20261128
py=${PYTHON:-python}
mp="$here/../src/tsugiito/data/mp.obo"

"$py" "$here/mp_order.py" --ontology "$mp" --web "$web"
"$py" "$here/impc_tests.py" --data-root "$data" --ontology "$mp" --web "$web"
"$py" "$here/impc_measures.py" --web "$web"
"$py" "$here/mgi_notes.py" --data-root "$data" --ontology "$mp" --web "$web"
"$py" "$here/cre_lines.py" --data-root "$data" --ontology "$mp" --web "$web"
"$py" "$here/imsr_strains.py" --data-root "$data" --web "$web"
"$py" "$here/source_links.py" --data-root "$data" --web "$web"
"$py" "$here/impc_datasets.py" --web "$web"
"$py" "$here/impc_orders.py" --data-root "$data" --ontology "$mp" --web "$web"
"$py" "$here/research_topics.py" --web "$web"
"$py" "$here/research_fields.py" --web "$web"
