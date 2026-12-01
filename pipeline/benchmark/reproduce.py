"""Recompute the primary historical estimates from frozen pair/list tables."""

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(name):
    with (HERE / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def historical_rate(pairs):
    proposed = sum(row["web_proposed"] == "True" for row in pairs)
    comparable = [row for row in pairs if row["web_random_rate"]]
    comparable_proposed = sum(row["web_proposed"] == "True" for row in comparable)
    expected = math.fsum(float(row["web_random_rate"]) for row in comparable)
    return dict(
        pairs=len(pairs),
        proposed=proposed,
        complete_pairs=len(comparable),
        comparable_proposed=comparable_proposed,
        expected_random_pairs=expected,
        ratio=comparable_proposed / expected,
    )


def reproduce():
    pairs = [
        row for row in read("historical_pairs.tsv") if row["web_eligible"] == "True"
    ]
    non_family = [row for row in pairs if row["family"] == "False"]
    proposed = [row for row in non_family if row["web_proposed"] == "True"]

    def key(row):
        return (row["gene_a"], row["gene_b"])

    ranks = defaultdict(list)
    for row in read("candidate_lists.tsv"):
        if row["scope"] == "Partner" and row["E4"]:
            ranks[key(row)].append(float(row["E4"]))
    best = [min(ranks[key(row)]) for row in proposed]
    all_rates = historical_rate(pairs)
    non_family_rates = historical_rate(non_family)
    top1 = sum(rank <= 1 for rank in best)
    observed = (
        all_rates["proposed"],
        all_rates["pairs"],
        round(all_rates["ratio"], 2),
        non_family_rates["proposed"],
        non_family_rates["pairs"],
        round(non_family_rates["ratio"], 2),
        top1,
        len(proposed),
    )
    expected = (51, 107, 7.04, 28, 84, 5.14, 21, 28)
    if observed != expected:
        raise ValueError(f"Historical results changed: {observed} != {expected}")
    return {
        "all": all_rates,
        "non_family": non_family_rates,
        "literature_gene_scope_top1": {
            "successes": top1,
            "proposed_pairs": len(proposed),
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Optional JSON output path")
    args = parser.parse_args()
    result = json.dumps(reproduce(), indent=2) + "\n"
    if args.out:
        args.out.write_text(result, encoding="utf-8")
    print(result, end="")
