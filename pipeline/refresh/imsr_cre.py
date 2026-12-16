"""The strains IMSR lists for the Cre lines a card names, read from the same IMSR reports as the mouse strains.

`refresh/imsr.py` keeps only the genes of the cards, because a card names mice of those genes alone. A Cre line
belongs to another gene, its driver, so its strains are collected here from the same reports: for every allele MGI
records as a recombinase, the stocks IMSR holds as live mice, sperm, embryos or ovaries, live mice first and then
the repositories in alphabetical order.

Inputs : the IMSR reports in --raw (written by refresh/imsr.py, not downloaded again here) and
         MGI_PhenotypicAllele.rpt (manifest key mgi_phenotypic_allele) under --data-root
Output : imsr_cre_strains.tsv in --out
No randomness.

python pipeline/refresh/imsr_cre.py --data-root DATA --raw RAW/imsr [--out src/tsugiito/data]
"""
import argparse
import csv
import gzip
from collections import defaultdict
from pathlib import Path

from common import TABLES, write_table
from imsr import ORDERABLE, read_mgi_alleles
from inputs import input_path

NAMED = 3  # strains named for one Cre line; the table counts them all

HEADER = (
    "# Strains that IMSR (https://www.findmice.org) listed for the Cre lines of the cards, from the reports read on "
    "{read}. Only strains held as live mice, sperm, embryos or ovaries are listed; an archived strain is not. A line "
    "is an allele MGI records as a recombinase. At most {named} strains per line, live mice first and then the "
    "repositories in alphabetical order; `total` is how many there are. Built by pipeline/refresh/imsr_cre.py.")


def read_day(raw):
    day = raw / "downloaded_on.txt"
    if not day.exists():
        raise SystemExit(f"{day} is missing: run pipeline/refresh/imsr.py first, which downloads the reports")
    return day.read_text(encoding="utf-8").strip()


def recombinase_alleles(data_root):
    """{MGI allele id: allele symbol} of every allele MGI records as a recombinase."""
    by_id, _ = read_mgi_alleles(input_path(data_root, "mgi_phenotypic_allele"))
    return {accession: record[0] for accession, record in by_id.items() if "Recombinase" in record[3]}


def strains_of(raw, alleles):
    """{MGI allele id: {(repository, strain, url): states}} for the orderable strains of those alleles."""
    found = defaultdict(lambda: defaultdict(set))
    for path in sorted(raw.glob("*.tsv.gz")):
        with gzip.open(path, "rt", encoding="utf-8", errors="replace", newline="") as handle:
            for row in csv.DictReader(handle, delimiter="\t"):
                accession = (row.get("Allele ID") or "").strip()
                state = (row.get("State") or "").strip()
                if accession not in alleles or state not in ORDERABLE:
                    continue
                key = (row["Repository"].strip(), (row.get("Strain ID") or "").strip(),
                       (row.get("URL") or "").strip())
                found[accession][key].add(state)
    return found


def rows_of(alleles, found, named=NAMED):
    rows = []
    for accession, strains in sorted(found.items()):
        ordered = sorted(strains.items(), key=lambda item: ("live" not in item[1], item[0][0], item[0][1]))
        for rank, ((repository, strain, url), states) in enumerate(ordered[:named], start=1):
            rows.append([accession, alleles[accession], rank, len(ordered), strain,
                         "|".join(sorted(states)), repository, url])
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=TABLES)
    args = parser.parse_args()
    alleles = recombinase_alleles(args.data_root)
    found = strains_of(args.raw, alleles)
    write_table(args.out / "imsr_cre_strains.tsv", HEADER.format(read=read_day(args.raw), named=NAMED),
                ["mgi_id", "allele_symbol", "rank", "total", "strain", "states", "repository", "url"],
                rows_of(alleles, found))
    print(f"{len(alleles):,} recombinase alleles in MGI, {len(found):,} of them listed by IMSR")


if __name__ == "__main__":
    main()
