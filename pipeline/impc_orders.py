"""IMPC mouse order routes and the alleles behind the IMPC findings of the cards.

The frozen table is a contact directory, not stock or eligibility evidence. --refresh-from
imports the three audited tables from experiment 20261214-09-impc-order-coverage.
The normal build reads that snapshot locally and matches current IMPC assertions by gene,
MP term, card group and MGI allele ID. Neither names alone nor a shared contact imply a match.
"""
import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path

import pandas as pd

from inputs import input_path
from phenotypes import adult, ontology

TABLE = Path(__file__).parent / "frozen/impc_orders.tsv"


def read_tsv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream, delimiter="\t")


def freeze(source, table):
    """Pin reviewed destinations. No contact addresses or unchecked URLs go to the site."""
    checks = {(r["mgi"], r["allele"]): r for r in read_tsv(source / "mouse_checks.tsv")}
    genes = {r["mgi"] for r in read_tsv(source / "coverage.tsv") if r["order_entry"] == "1"}
    lines = []
    for r in read_tsv(source / "mouse.tsv"):
        g, symbol = r["mgi"], r["allele"]
        check = checks.pop((g, symbol))
        if (g not in genes or check["path_check"] != r["path_check"]
                or bool(r["routes"]) != (check["route"] == "1")):
            raise ValueError(f"Inconsistent IMPC order audit: {symbol}")
        mode = "none"
        if r["routes"]:
            mode = "gene"
            if (r["path_check"] == "standard" and check["status"] == "200"
                    and check["api_agreement"] == "1"):
                mode = "mouse"
        lines.append((g, symbol, r["allele_id"], r["centres"], mode))
    if checks:
        raise ValueError("Incomplete IMPC order input")
    # A gene with other products only can link to the general order section.
    lines.extend((g, "", "", "", "other") for g in genes - {line[0] for line in lines})
    with table.open("w", encoding="utf-8", newline="") as f:
        out = csv.writer(f, delimiter="\t", lineterminator="\n")
        out.writerow(["gene", "allele", "allele_id", "centres", "destination"])
        out.writerows(sorted(lines))


def card_groups(web):
    groups = defaultdict(set)
    for path in sorted(web.glob("cards*_index.json")):
        for card in json.loads(path.read_bytes()):
            group = "other" if card.get("known_rule") == "any" else card.get("unknown_zygosity", "homozygote")
            groups[card["unknown_mgi"], card["mp_term_id"]].add(group)
    return groups


def measurement_terms(assertions, aliases, groups):
    terms = defaultdict(set)
    keys = ["marker_accession_id", "mp_term_id", "allele_accession_id"]
    fields = keys + ["resource_name", "zygosity", "pipeline_name", "procedure_name", "procedure_stable_id"]
    for frame in pd.read_csv(assertions, usecols=fields, dtype=str, keep_default_na=False, chunksize=100000):
        frame = frame.loc[frame.resource_name.eq("IMPC")].copy()
        frame["group"] = "other"
        for zygosity in ["homozygote", "heterozygote"]:
            frame.loc[adult(frame, zygosity), "group"] = zygosity
        for g, mp, aid, group in frame[keys + ["group"]].drop_duplicates().itertuples(index=False, name=None):
            term = aliases.get(mp, mp)
            if group in groups.get((g, term), ()) and re.fullmatch(r"MGI:\d+", aid):
                terms[g, aid].add(f"{group}|{term}")
    return terms


def directory(table, terms):
    result = {}
    for r in read_tsv(table):
        g, symbol, aid = r["gene"], r["allele"], r["allele_id"]
        entries = result.setdefault(g, [])
        dest = r["destination"]
        if dest == "other":
            continue
        if dest not in ("mouse", "gene", "none"):
            raise ValueError(f"Unknown order destination: {dest}")
        entry = {"allele": symbol, "centres": r["centres"].replace("|", ", "), "to": dest}
        if aid:
            entry["id"] = aid
            if terms.get((g, aid)):
                entry["terms"] = sorted(terms[g, aid])
        entries.append(entry)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--web", type=Path, required=True)
    p.add_argument("--data-root", type=Path, required=True)
    p.add_argument("--ontology", type=Path, required=True)
    p.add_argument("--refresh-from", type=Path)
    args = p.parse_args()
    if args.refresh_from:
        freeze(args.refresh_from, TABLE)
    aliases = ontology(args.ontology)[0]
    groups = card_groups(args.web)
    terms = measurement_terms(input_path(args.data_root, "impc_assertions"), aliases, groups)
    data = directory(TABLE, terms)
    dest = args.web / "impc_orders.json"
    dest.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n",
                    encoding="utf-8", newline="\n")
    print(f"{len(data):,} genes with IMPC products, {sum(map(len, data.values())):,} mouse entries in {dest}")


if __name__ == "__main__":
    main()
