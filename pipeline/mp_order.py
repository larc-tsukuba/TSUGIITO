"""Phenotype terms of the web data in the order of the MP hierarchy, used to sort the tables of the gene view.

Run after build.py. Inputs: docs/data/findings*.json, docs/data/cards*.json and mp.obo.
Output: mp_order.json, {"ontology": data-version of mp.obo, "order": [term, ...], "ancestors": [[index, ...], ...]}.
order: the terms used by the web data, depth-first from the root with the children of a term in order of name; a term
with several parents is placed where it is first reached.
ancestors: for each term of order, the places in order of its is_a ancestors (all levels) among the used terms.
The page orders the phenotypes of one table by these ancestors first, so that a parent always comes before its child,
and by order otherwise. No randomness.

python pipeline/mp_order.py --ontology src/tsugiito/data/mp.obo --web docs/data
"""
import argparse
import json
from collections import defaultdict
from functools import cache
from pathlib import Path

from tables import ONTOLOGY, obo

# the root of MP, as phenotypes.ROOT_TERM (not imported, so that this step does not need pandas)
ROOT_TERM = "MP:0000001"


def hierarchy_order(terms, root=ROOT_TERM):
    """Every term reachable from the root once, depth-first with the children of a term in order of name.

    A term with several parents is placed under the parent reached first.
    terms: {term: {"name": [name], "is_a": [parent, ...]}}."""
    children = defaultdict(list)
    for term, fields in terms.items():
        for parent in fields["is_a"]:
            if parent in terms:
                children[parent].append(term)

    def by_name(term):
        return (terms[term]["name"][0].lower(), term)

    order, seen, stack = [], set(), [root]
    while stack:
        term = stack.pop()
        if term in seen:
            continue
        seen.add(term)
        order.append(term)
        # the stack takes the last item first: push in reverse order of name
        stack.extend(sorted((child for child in children[term] if child not in seen), key=by_name, reverse=True))
    return order


def ancestor_finder(terms):
    """ancestors(term): the is_a ancestors of a term at all levels, without the term itself."""

    @cache
    def ancestors(term):
        parents = [parent for parent in terms[term]["is_a"] if parent in terms]
        return frozenset(parents).union(*(ancestors(parent) for parent in parents))

    return ancestors


def used_terms(web):
    """MP terms of the findings and the cards of the web data."""
    used = set()
    for path in sorted(web.glob("findings*.json")):
        used.update(term for term, *_ in json.loads(path.read_text(encoding="utf-8"))["terms"])
    for path in sorted(web.glob("cards*.json")):
        used.update(card["mp_term_id"] for card in json.loads(path.read_text(encoding="utf-8")))
    return used


def data_version(path):
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("data-version: "):
                return line.split(": ", 1)[1].strip()
            if line.startswith("[Term]"):
                break
    return ""


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ontology", type=Path, default=ONTOLOGY)
    parser.add_argument("--web", type=Path, required=True, help="web data directory (docs/data)")
    args = parser.parse_args()
    terms = obo(args.ontology)
    aliases = {alias: term for term, fields in terms.items() for alias in fields["alt_id"]}
    position = {term: i for i, term in enumerate(hierarchy_order(terms))}
    used = used_terms(args.web)
    # a term written with an alternative ID takes the place and the ancestors of its primary ID
    primary = {term: aliases.get(term, term) for term in used if aliases.get(term, term) in position}
    missing = sorted(used - primary.keys())
    if missing:
        print(f"Not in the MP hierarchy, left to the end of the tables: {', '.join(missing)}")
    order = sorted(primary, key=lambda term: (position[primary[term]], term))
    place = {term: i for i, term in enumerate(order)}
    ancestors = ancestor_finder(terms)
    above = [sorted(place[other] for other in order if primary[other] in ancestors(primary[term])) for term in order]
    out = args.web / "mp_order.json"
    payload = {"ontology": data_version(args.ontology), "order": order, "ancestors": above}
    # bytes, so that the line end is the same on every system
    out.write_bytes((json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8"))
    print(f"{out}: {len(order)} terms, {sum(map(len, above))} ancestor links")


if __name__ == "__main__":
    main()
