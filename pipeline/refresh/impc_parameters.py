"""The IMPC parameter behind each gene's own call of a phenotype, as a table the build can read.

A card names a phenotype IMPC recorded for a gene. Which parameter produced that call is a property of the gene
and the term together, not of the term alone: the term-level table (src/tsugiito/data/continuous_measures.tsv)
names a parameter that can give the term anywhere in IMPC, and holds continuous parameters only, so it is silent
for a phenotype that IMPC scores rather than measures.

This script reads IMPC's genotype-phenotype assertions, which hold the significant calls alone, and writes one row
per (gene, term): the parameter of the call, its procedure, its data type, and the numbers where a statistical
test stands behind the call. Every (gene, term) pair IMPC calls is written, not only those that carry a card
today, so that the table still answers after the cards change.

Choice of row, where a pair has several: a row from a statistical test before one IMPC supplies without a test
(`statistical_method` "Supplied as data", which is how its gross pathology arrives, and whose p-value and effect
size are placeholders), then the smallest p-value, then the order the file reads. No randomness.

The rules are those of TSUGIITO-experiments 20261208-02, unchanged. The table changes only with the IMPC release.

Inputs: the manifest keys impc_assertions and impc_statistical_results (the latter for data_type alone) under --data-root.

python pipeline/refresh/impc_parameters.py --data-root DATA [--out src/tsugiito/data/impc_parameters.tsv]
"""
import argparse
import csv
import gzip
from collections import Counter, defaultdict
from pathlib import Path

from common import TABLES, write_table
from inputs import input_path, input_version

UNTESTED = "Supplied as data"
COLUMNS = ["mgi_id", "symbol", "mp_term_id", "mp_term_name", "parameter_stable_id", "parameter_name",
           "procedure_name", "data_type", "statistical_test", "p_value", "effect_size", "zygosity", "sex",
           "other_parameters"]


def best(path):
    """The row to show for every (gene, term) IMPC calls, and the parameters that called each pair."""
    chosen, seen = {}, {}
    for row in rows_of(path):
        key = (row["marker_accession_id"], row["mp_term_id"])
        seen.setdefault(key, set()).add(row["parameter_name"])
        tested = row["statistical_method"] != UNTESTED
        try:
            p = float(row["p_value"]) if tested else None
        except (TypeError, ValueError):
            p = None
        rank = (not tested, p if p is not None else 1.0)
        if key not in chosen or rank < chosen[key][0]:
            chosen[key] = (rank, tested, p, row)
    return chosen, seen


def rows_of(path):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream)


def data_types(path, wanted):
    """The data type IMPC gives each parameter in its statistical results."""
    types = defaultdict(set)
    for row in rows_of(path):
        pid = row["parameter_stable_id"]
        if pid in wanted:
            types[pid].add(row["data_type"])
    return types


def number(text, digits):
    try:
        return f"%.{digits}g" % float(text)
    except (TypeError, ValueError):
        return ""


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=TABLES / "impc_parameters.tsv")
    args = parser.parse_args()
    chosen, seen = best(input_path(args.data_root, "impc_assertions"))
    print(f"{len(chosen):,} (gene, term) pairs", flush=True)
    types = data_types(input_path(args.data_root, "impc_statistical_results"),
                       {entry[3]["parameter_stable_id"] for entry in chosen.values()})
    counts = Counter()
    lines = []
    for (gene, term), (_, tested, p, row) in sorted(chosen.items()):
        kinds = sorted(types.get(row["parameter_stable_id"]) or [])
        kind = "|".join(kinds) if kinds else "unknown"
        counts[kind] += 1
        counts["statistical test" if tested else "no statistical test"] += 1
        lines.append([
            gene, row["marker_symbol"], term, row["mp_term_name"], row["parameter_stable_id"],
            row["parameter_name"], row["procedure_name"], kind, "yes" if tested else "no",
            number(row["p_value"], 2) if tested else "", number(row["effect_size"], 3) if tested else "",
            row["zygosity"], row["sex"], len(seen[(gene, term)]) - 1,
        ])
    header = (
        f"# The IMPC parameter behind each gene's own significant call of a phenotype, from the IMPC release "
        f"{input_version('impc_assertions')} genotype-phenotype assertions, which hold the significant calls alone. One row per "
        f"(gene, term): where several parameters called the same pair, a row from a statistical test comes before one IMPC "
        f"supplies without a test (`statistical_test` no, which is how its gross pathology arrives and whose p-value and effect "
        f"size are placeholders and left empty here), then the smallest p-value. `data_type` is IMPC's own, from its statistical "
        f"results: unidimensional is a measured value, the others are scored observations. `other_parameters` is how many "
        f"further parameters called the same pair. Built by pipeline/refresh/impc_parameters.py.")
    write_table(args.out, header, COLUMNS, lines)
    for key, n in counts.most_common():
        print(f"  {key}: {n}")


if __name__ == "__main__":
    main()
