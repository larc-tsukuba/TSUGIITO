"""The measurement behind a card's IMPC finding, for the page, from the table the build reads.

Run after build.py. Inputs: docs/data/cards*_index.json and src/tsugiito/data/impc_parameters.tsv, the IMPC
parameter behind each gene's own significant call of a phenotype. Output: impc_measures.json, a string table of
parameters and one short entry per (gene, term).

Both the card's finding section and the crosses below it come from that one table, so the page cannot name one
measurement beside the finding and another in the cross.

A row IMPC supplies without a statistical test ("Supplied as data", which is how its gross pathology arrives)
carries no p-value and no effect size in the table, and so none here: the values IMPC files with such a row are
placeholders. No randomness.

python pipeline/impc_measures.py --web docs/data
"""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))

from inputs import input_version  # noqa: E402
from tsugiito.hypothesis_builder import PARAMETER_TABLE  # noqa: E402

RELEASE = f"IMPC release {input_version('impc_assertions')}"


def read_table(path):
    """Every row of the parameter table, keyed by (gene, term); lines starting with # are provenance."""
    import csv

    with open(path, encoding="utf-8", newline="") as handle:
        lines = [line for line in handle if not line.startswith("#")]
    return {(row["mgi_id"], row["mp_term_id"]): row for row in csv.DictReader(lines, delimiter="\t")}


def needed(web):
    """(gene, term) of every card of every set the page fetches."""
    pairs = set()
    for path in sorted(Path(web).glob("cards*_index.json")):
        for card in json.loads(path.read_text(encoding="utf-8")):
            pairs.add((card["unknown_mgi"], card["mp_term_id"]))
    return pairs


def number(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def table(rows, pairs):
    """The file the page fetches: parameters and words interned, one short entry per pair."""
    parameters, words, entries, places = [], [], {}, {}

    def intern(store, value):
        """The place of a value in its store, appending it the first time it is seen."""
        key = (id(store), value if isinstance(value, str) else tuple(value))
        if key not in places:
            places[key] = len(store)
            store.append(value)
        return places[key]

    missing = 0
    for gene, term in sorted(pairs):
        row = rows.get((gene, term))
        if row is None:
            missing += 1
            continue
        entries[f"{gene}|{term}"] = [
            intern(parameters, [row["parameter_name"], row["procedure_name"]]),
            number(row["p_value"]),
            number(row["effect_size"]),
            intern(words, row["zygosity"]),
            intern(words, row["sex"]),
            int(row["other_parameters"] or 0),
            intern(words, row["data_type"]),
        ]
    return {"release": RELEASE, "parameters": parameters, "words": words, "pairs": entries}, missing


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, required=True)
    parser.add_argument("--parameters", type=Path, default=PARAMETER_TABLE)
    args = parser.parse_args()
    pairs = needed(args.web)
    rows = read_table(args.parameters)
    data, missing = table(rows, pairs)
    out = args.web / "impc_measures.json"
    out.write_bytes((json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
    untested = sum(1 for entry in data["pairs"].values() if entry[1] is None)
    print(f"{len(data['pairs'])} of {len(pairs)} card pairs have a row in {args.parameters.name}; "
          f"{missing} have none")
    print(f"{untested} of them rest on a call IMPC supplies without a statistical test")
    print(f"{out} written, {out.stat().st_size} bytes")


if __name__ == "__main__":
    main()
