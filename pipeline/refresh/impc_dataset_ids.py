"""Read the IMPC phenotype hits of the underexplored genes of the cards and rewrite src/tsugiito/data/impc_dataset_ids.tsv.gz.

The answer of https://www.mousephenotype.org/data/api/v1/genes/<MGI id>/phenotype-hits carries the dataset number that the IMPC
supporting-data page needs. One request per gene, three at a time; the answers are kept in --raw, one directory per IMPC release,
and a gene already there is not asked for again. Output: one row per (gene, MP term, zygosity, life stage, dataset), with the
allele and the IMPC life-stage name of the URL, the sexes of the hits and the parameters. The embryonic stages (E9.5 to E18.5)
are "Embryo" on a card. MPATH and other non-MP hits are left out. No randomness.

The rules are those of TSUGIITO-experiments 20261208-05, unchanged.

python pipeline/refresh/impc_dataset_ids.py --web WEB --raw RAW/impc_hits_<release> [--out src/tsugiito/data/impc_dataset_ids.tsv.gz]
"""
import argparse
import datetime
import gzip
import json
import re
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import TABLES, ask, card_genes, write_table
from inputs import input_version

API = "https://www.mousephenotype.org/data/api/v1/genes/{}/phenotype-hits"
WORKERS, PAUSE = 3, 0.2
COLUMNS = ["mgi_id", "mp_term_id", "zygosity", "life_stage", "dataset_id", "allele_accession_id", "impc_life_stage",
           "sexes", "parameters"]
HEADER = ("# IMPC supporting-data datasets of the phenotype hits of every underexplored gene on the TSUGIITO cards, read from "
          "https://www.mousephenotype.org/data/api/v1/genes/<MGI id>/phenotype-hits (IMPC release {release}, last read on {read}; "
          "{genes} genes). One row per (gene, MP term, zygosity, card life stage, dataset). Built by "
          "pipeline/refresh/impc_dataset_ids.py. IMPC data are CC BY 4.0.")


def card_stage(name):
    if re.fullmatch(r"E\d+(\.\d+)?", name):
        return "Embryo"
    return {"Middle aged adult": "Middle-aged adult", "Pre-weaning": "Preweaning"}.get(name, name)


def file_of(raw, gene):
    return raw / f"{gene.split(':')[1]}.json.gz"


def fetch(raw, genes):
    """Ask for the genes that are not in `raw` yet."""
    raw.mkdir(parents=True, exist_ok=True)
    todo = [gene for gene in genes if not file_of(raw, gene).exists()]
    print(f"{len(genes):,} genes, {len(todo):,} to ask for", flush=True)

    def one(gene):
        body = ask(API.format(gene), timeout=90)
        json.loads(body)  # keep only an answer that parses
        file_of(raw, gene).write_bytes(gzip.compress(body, mtime=0))
        time.sleep(PAUSE)

    start = time.time()
    with ThreadPoolExecutor(WORKERS) as pool:
        for i, _ in enumerate(pool.map(one, todo), 1):
            if i % 500 == 0:
                print(f"{i:,}/{len(todo):,}, about {(time.time() - start) / i * (len(todo) - i) / 60:.0f} min left", flush=True)
    if todo or not (raw / "downloaded_on.txt").exists():
        (raw / "downloaded_on.txt").write_text(datetime.date.today().isoformat() + "\n", encoding="utf-8")


def table(raw, genes):
    rows = defaultdict(lambda: {"sexes": set(), "parameters": set()})
    for gene in genes:
        for hit in json.loads(gzip.decompress(file_of(raw, gene).read_bytes())):
            term = hit["phenotype"]["id"]
            if not term.startswith("MP:"):
                continue
            key = (hit["mgiGeneAccessionId"], term, hit["zygosity"].capitalize(), card_stage(hit["lifeStageName"]),
                   hit["datasetId"], hit["alleleAccessionId"], hit["lifeStageName"])
            rows[key]["sexes"].add(hit["sex"])
            rows[key]["parameters"].add(hit["parameterStableId"])
    return [[*key, ",".join(sorted(value["sexes"])), ",".join(sorted(value["parameters"]))]
            for key, value in sorted(rows.items())]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--web", type=Path, required=True)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=TABLES / "impc_dataset_ids.tsv.gz")
    args = parser.parse_args()
    genes = sorted(card_genes(args.web, roles=("unknown",)))
    fetch(args.raw, genes)
    header = HEADER.format(release=input_version("impc_assertions"), genes=len(genes),
                           read=(args.raw / "downloaded_on.txt").read_text(encoding="utf-8").strip())
    write_table(args.out, header, COLUMNS, table(args.raw, genes))


if __name__ == "__main__":
    main()
