"""Cre lines in MGI genotypes annotated to card phenotypes, one file per phenotype.

Run after build.py. Inputs: docs/data/cards*_index.json (the phenotypes the cards name); under --data-root the MGI
phenotype reports (MGI_PhenoGenoMP.rpt, MGI_PhenotypicAllele.rpt) and the MGI recombinase report
(MGI_Recombinase_Full.rpt, where a Cre line's expression stands); the MP ontology; and the pinned table
src/tsugiito/data/imsr_cre_strains.tsv, the strains IMSR lists for the Cre lines (pipeline/refresh/imsr_cre.py).
Output: docs/data/cre/<number>.json, one file per phenotype of a card, fetched when a card of that phenotype is
opened. Include a file with no lines when there are no matching papers.

Include genotypes with a Cre allele and a PMID, regardless of target allele type or number of loci.
Keep the genes and MGI genotype ID for each paper. These are co-occurrences, not proof that Cre
deleted a particular gene or that this line suits a proposed cross. Include descendant MP terms.

Order by distinct papers reporting this phenotype with each line. Count each PMID once per line and
once across all lines for the denominator, before limiting the display. Break ties by IMSR availability
and then allele symbol. No randomness.

python pipeline/cre_lines.py --data-root DATA --web docs/data
"""
import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import phenotypes as ph  # noqa: E402
from inputs import input_path, input_version  # noqa: E402
from tables import rows  # noqa: E402

TABLES = HERE.parent / "src" / "tsugiito" / "data"
ONTOLOGY = TABLES / "mp.obo"
CRE_STRAINS = TABLES / "imsr_cre_strains.tsv"
SOURCE = "MGI phenotype and recombinase reports"
# Some MGI recombinases (e.g. FLP and Dre) are not Cre. ROSA53 is a Cre gene trap (MGI:1889778).
CRE_TRANSGENE = re.compile(r"Tg\([^)]*?(?<![a-z])i?cre(?=[^a-z]|ert)", re.I)
CRE_TRAPS = {"MGI:1889778"}
DISRUPTIVE = {"Null/knockout", "Hypomorph"}


def allele_records(data_root):
    """Map allele symbols to MGI attributes, marker symbols and allele IDs."""
    return {row[1]: ({tag.strip() for tag in row[4].split("|")}, row[7], row[0])
            for row in rows(input_path(data_root, "mgi_phenotypic_allele")) if len(row) > 7}


def is_cre(symbol, record):
    tags, _, allele_id = record
    return (allele_id in CRE_TRAPS or ("Recombinase" in tags and "cre" in symbol.lower())
            or bool(CRE_TRANSGENE.search(symbol)))


def genotype_genes(symbols, alleles):
    """Keep disruptive reporter alleles such as Kdr, but omit reporter-only markers."""
    genes = set()
    for symbol in symbols:
        if symbol not in alleles:
            continue
        tags, gene, _ = alleles[symbol]
        # Transgenes and chromosomal rearrangements are not single gene symbols.
        if not gene or gene.startswith(("Tg(", "TgTn(", "Del(", "Is(", "In(", "T(", "Dp(")):
            continue
        if "Recombinase" in tags or ("Reporter" in tags and not tags & DISRUPTIVE):
            continue
        genes.add(gene)
    return tuple(sorted(genes))


def recombinase_report(data_root):
    """{MGI allele id: {driver, detected, absent, imsr}} of the MGI recombinase report."""
    found = {}
    path = input_path(data_root, "mgi_recombinase_full")
    with path.open(encoding="utf-8", errors="replace", newline="") as handle:
        for line in handle:
            if line.startswith("#"):
                continue
            fields = line.rstrip("\n").split("\t")
            if len(fields) < 7 or not fields[6].startswith("MGI:"):
                continue
            driver, _, _, detected, absent, imsr, allele_id = fields[:7]
            found[allele_id] = {"driver": driver,
                                "detected": [t for t in detected.split("|") if t],
                                "absent": [t for t in absent.split("|") if t],
                                "imsr": [s for s in imsr.split("|") if s]}
    return found


def cre_strains(path=CRE_STRAINS):
    """{MGI allele id: {"total": n, "strains": [[repository, stock, url, states]]}} of the pinned IMSR table."""
    found = {}
    with open(path, encoding="utf-8", newline="") as handle:
        for row in csv.DictReader((line for line in handle if not line.startswith("#")), delimiter="\t"):
            entry = found.setdefault(row["mgi_id"], {"total": int(row["total"]), "strains": []})
            entry["strains"].append([row["repository"], row["strain"], row["url"], row["states"].split("|")])
    return found


def cre_genotypes(data_root, aliases):
    """MP term, PMIDs, Cre symbols, other gene symbols and genotype ID from the same MGI annotation."""
    alleles = allele_records(data_root)
    found = []
    for composition, _, _, term, references, _, genotype, *_ in rows(input_path(data_root, "mgi_phenogenomp")):
        if not term.startswith("MP:") or term == "MP:0002169":
            continue
        symbols = {s for locus in ph.split_outside_brackets(composition, ",")
                   for s in ph.split_outside_brackets(locus, "/")}
        drivers = {s for s in symbols if is_cre(s, alleles.get(s, (set(), "", "")))}
        if not drivers:
            continue
        papers = {p for p in references.split("|") if re.fullmatch(r"[1-9]\d*", p)}
        if papers:
            genes = genotype_genes(symbols - drivers, alleles)
            found.append((aliases.get(term, term), papers, drivers, genes, genotype))
    return found, alleles


def lines_by_term(genotypes, ancestors, alleles, report, names=None, held=None):
    """{MP term: [line]} for every term of a card, the lines in the order a card lists them."""
    names, held = names or {}, held or {}
    per_term = defaultdict(lambda: defaultdict(lambda: defaultdict(set)))
    # which term each line was really reported with, since a phenotype takes the lines of its more specific terms too
    reported = defaultdict(lambda: defaultdict(lambda: defaultdict(set)))
    for term, papers, drivers, genes, genotype in genotypes:
        for driver in drivers:
            for above in {term, *ancestors(term)}:
                for pmid in papers:
                    per_term[above][driver][pmid].add((genotype, genes))
                reported[above][driver][term].update(papers)
    found = {}
    for term, drivers in per_term.items():
        total_papers = len(set().union(*drivers.values()))
        listed = []
        for driver, papers in drivers.items():
            allele_id = alleles.get(driver, (set(), "", ""))[2]
            entry = report.get(allele_id, {})
            listed.append({
                "cre": driver, "mgi_id": allele_id, "driver": entry.get("driver", ""),
                "papers": sorted(papers, key=int), "of_this_phenotype": len(papers),
                "evidence": {pmid: sorted(papers[pmid]) for pmid in sorted(papers, key=int)},
                "total_phenotype_papers": total_papers, "detected": entry.get("detected", []),
                "absent": entry.get("absent", []),
                "imsr": held.get(allele_id, {}).get("total", 0),
                "strains": held.get(allele_id, {}).get("strains", []),
                "terms": [[names.get(reported_term, reported_term), len(reported_papers)] for reported_term, reported_papers
                          in sorted(reported[term][driver].items(), key=lambda pair: (-len(pair[1]), pair[0]))],
            })
        listed.sort(key=lambda line: (-line["of_this_phenotype"], not line["imsr"], line["cre"]))
        found[term] = listed
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--web", type=Path, required=True)
    parser.add_argument("--ontology", type=Path, default=ONTOLOGY)
    parser.add_argument("--listed", type=int, help="Optionally limit the exported lines per term")
    args = parser.parse_args()
    aliases, names, _, ancestors = ph.ontology(args.ontology)
    terms = {card["mp_term_id"] for path in sorted(args.web.glob("cards*_index.json"))
             for card in json.loads(path.read_text(encoding="utf-8"))}
    genotypes, alleles = cre_genotypes(args.data_root, aliases)
    found = lines_by_term(genotypes, ancestors, alleles, recombinase_report(args.data_root), names, cre_strains())
    out = args.web / "cre"
    out.mkdir(parents=True, exist_ok=True)
    for stale in out.glob("*.json"):
        stale.unlink()
    source = f"{SOURCE} ({input_version('mgi_recombinase_full')})"
    written = empty = 0
    for term in sorted(terms):
        listed = found.get(aliases.get(term, term), [])
        path = out / f"{term.removeprefix('MP:')}.json"
        file = {"source": source, "total": len(listed), "lines": listed[:args.listed]}
        path.write_bytes((json.dumps(file, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
        written += 1
        empty += not listed
    size = sum(path.stat().st_size for path in out.glob("*.json"))
    print(f"{len(genotypes):,} MGI phenotype annotations name {len({c for _, _, d, _, _ in genotypes for c in d}):,} Cre lines")
    print(f"{written:,} files under {out} ({empty:,} phenotypes with no such line), {size:,} bytes in all")


if __name__ == "__main__":
    main()
