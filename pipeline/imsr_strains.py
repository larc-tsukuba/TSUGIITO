"""The strains IMSR held for every gene it was read for, with what a reader needs to choose one, for the page.

Run after build.py. Inputs: src/tsugiito/data/imsr_alleles.tsv (the genes IMSR was read for) and
imsr_strain_details.tsv (every strain of the kinds a card lists, whatever state it is held in, with how readily
it can be had, its name, genetic background, allele symbol and allele type). Output:
docs/data/imsr/<number>.json, one small file per gene IMSR was read for, fetched with a card of that gene. One
file per gene rather than one for all: a card needs two genes, and the whole table (6.4 MB for the 8,185 genes
of 2026-12-09) held up the first card a reader opened.

Within a kind the strains that can be had most readily come first: live mice, then embryos or sperm (mice must
be recovered), then ovaries or ES cells (recovery needs a special technique), then archived strains (ask the
repository). A gene IMSR was read for but that had no strain of these kinds gets a file with no kinds, so the
page can tell it from a gene IMSR was never read for, which has no file. No randomness.

python pipeline/imsr_strains.py --web docs/data
"""
import argparse
import csv
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))

from tsugiito.hypothesis_builder import ALLELE_TABLE, STRAIN_TABLE, strain_snapshot_date  # noqa: E402


DETAIL_TABLE = STRAIN_TABLE.with_name("imsr_strain_details.tsv")
# the order the kinds are listed in on a card: the mice a cross starts from first
KINDS = ("null", "conditional", "point", "overexpression")
# strains shown per gene and kind; the rest are counted and reached through the IMSR page of the gene
SHOWN = 3


def rows(path):
    with open(path, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader((line for line in handle if not line.startswith("#")), delimiter="\t"))


def table(alleles, details, shown=SHOWN):
    """{gene: {kind: {"total": n, "strains": [[repository, strain, url, states, name, background, allele, type]]}}}

    The strains of a kind are taken in the order of the detail table, which puts those that can be had most
    readily first (live, then embryo or sperm, then ovaries or ES Cell, then archived), and the first `shown`
    are kept; `total` counts them all."""
    genes = {row["mgi_id"]: {} for row in alleles}
    for row in details:
        kind = genes.setdefault(row["mgi_id"], {}).setdefault(row["kind"], {"total": 0, "strains": []})
        kind["total"] += 1
        if len(kind["strains"]) < shown:
            kind["strains"].append([row["repository"], row["strain"], row["url"], row["states"].split("|"),
                                    row["strain_name"], row["background"], row["allele_symbol"],
                                    row["allele_type"]])
    return genes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, required=True)
    args = parser.parse_args()
    genes = table(rows(ALLELE_TABLE), rows(DETAIL_TABLE))
    out = args.web / "imsr"
    out.mkdir(parents=True, exist_ok=True)
    for stale in out.glob("*.json"):
        stale.unlink()
    # the single file of the earlier layout would otherwise stay beside the new one
    (args.web / "imsr_strains.json").unlink(missing_ok=True)
    size = 0
    for gene, kinds in genes.items():
        # the kinds in the order a card lists them
        ordered = {kind: kinds[kind] for kind in KINDS if kind in kinds}
        path = out / f"{gene.split(':')[-1]}.json"
        path.write_bytes((json.dumps(ordered, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
        size += path.stat().st_size
    listed = sum(len(k["strains"]) for g in genes.values() for k in g.values())
    empty = sum(1 for g in genes.values() if not g)
    print(f"{len(genes):,} genes read in IMSR on {strain_snapshot_date()}, {empty:,} with no strain of these "
          f"kinds; {listed:,} strains listed")
    print(f"{len(genes):,} files written under {out}, {size:,} bytes in all")


if __name__ == "__main__":
    main()
