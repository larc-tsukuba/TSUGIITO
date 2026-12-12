"""Why IMPC has no finding of a card's phenotype for its known gene.

Run after build.py. Inputs: docs/data/cards*.json, docs/data/impc_conditions.json, the IMPC statistical results named in
data_manifest.tsv (key impc_statistical_results) and mp.obo. Output: impc_tests.json, {"tested": {gene: [term, ...]}, "related": {gene: [term, ...]}}.
tested: at least one successful test of a parameter that can give the term or a narrower term, none significant.
related: as tested, but a parameter was significant for a narrower or another term.
Every other gene and term without a finding was not tested. No randomness.

python pipeline/impc_tests.py --data-root DATA --ontology mp.obo --web docs/data
"""
import argparse
import csv
import gzip
import json
from collections import defaultdict
from pathlib import Path

from inputs import input_path
from phenotypes import ontology

def missing_findings(web):
    """(known gene, term) of every card without an IMPC finding."""
    found = json.loads((web / "impc_conditions.json").read_text(encoding="utf-8"))["genes"]
    cards = [c for path in sorted(web.glob("cards*.json")) for c in json.loads(path.read_text(encoding="utf-8"))]
    return {
        (c["known_mgi"], c["mp_term_id"])
        for c in cards
        if c["mp_term_id"] not in found.get(c["known_mgi"], {})
    }


def classify(needed, results, aliases, ancestors):
    """Split the needed pairs into tested and related ones; results yields (gene, parameter, status, significant, term)."""
    genes = {gene for gene, _ in needed}
    measures, tested, significant = defaultdict(set), defaultdict(set), defaultdict(set)
    terms_of, hit_terms = defaultdict(set), defaultdict(set)
    for gene, parameter, status, is_significant, term in results:
        if term:
            terms_of[parameter].add(aliases.get(term, term))
        if gene in genes:
            if status.startswith("Success"):
                tested[gene].add(parameter)
            if is_significant == "true":
                significant[gene].add(parameter)
                if term:
                    hit_terms[gene].add(aliases.get(term, term))
    for parameter, terms in terms_of.items():
        for term in terms:
            for ancestor in ancestors(term):
                measures[ancestor].add(parameter)
    groups = {"tested": defaultdict(list), "related": defaultdict(list)}
    for gene, term in sorted(needed):
        parameters = measures.get(term, set())
        related = significant[gene] & parameters or any(term in ancestors(hit) for hit in hit_terms[gene])
        if related or tested[gene] & parameters:
            groups["related" if related else "tested"][gene].append(term)
    return groups


def read_results(path):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            yield (row["marker_accession_id"], row["parameter_stable_id"], row["status"],
                   row["significant"].lower(), row["mp_term_id"])


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--ontology", type=Path, required=True)
    parser.add_argument("--web", type=Path, required=True)
    args = parser.parse_args()
    aliases, _, _, ancestors = ontology(args.ontology)
    needed = missing_findings(args.web)
    groups = classify(needed, read_results(input_path(args.data_root, "impc_statistical_results")), aliases, ancestors)
    encoded = json.dumps(groups, separators=(",", ":"), sort_keys=True)
    (args.web / "impc_tests.json").write_bytes((encoded + "\n").encode("utf-8"))
    print(len(needed), {name: sum(map(len, genes.values())) for name, genes in groups.items()})


if __name__ == "__main__":
    main()
