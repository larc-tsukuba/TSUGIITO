"""Load the pinned English Mondo release for local joins and disease navigation.

Usage: python pipeline/mondo_index.py --fetch
See mondo_index.md for licence, scope and refresh instructions. No website writes.
"""
import argparse
from collections import Counter, defaultdict
from graphlib import TopologicalSorter
import hashlib
import json
from pathlib import Path
import re
import urllib.request

VERSION = "2026-12-01"
SHA256 = "925a531c463303ea2c00e00ba9c9b36a9651ffcea288134f0bc5c40ee50d65b9"
URL = f"https://github.com/monarch-initiative/mondo/releases/download/v{VERSION}/mondo.obo"
SOURCE = (
    f"Mondo Disease Ontology, {VERSION}. https://mondo.monarchinitiative.org/ "
    "Filtered to human disease terms and selected mappings. CC BY 4.0 "
    "https://creativecommons.org/licenses/by/4.0/"
)
DEFAULT_PATH = Path(__file__).resolve().parents[1] / ".cache/mondo/mondo.obo"
HUMAN = "MONDO:0700096"
SYNONYM = re.compile(r'^synonym: ("(?:[^"\\]|\\.)*") EXACT (?:ABBREVIATION |OMO:0003005 )?\[', re.M)
EXCLUDE = re.compile(r"\b(?:OMIM(?:PS)?|MIM|SCTID|SNOMEDCT(?:_US)?|UMLS|MEDDRA|ICD10CM|ICD10WHO|icd11\.foundation):", re.I)
EXACT = re.compile(r"^property_value: skos:exactMatch (Orphanet:\d+|EFO:\d+|UMLS:C\d+|MEDGEN:\d+)(?=\s|$)", re.M)


def verify(data):
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("Unexpected Mondo bytes. Recheck the source release, terms and checksum.")


def fetch(path=DEFAULT_PATH):
    path = Path(path)
    if not path.exists():
        with urllib.request.urlopen(URL, timeout=180) as response:
            data = response.read()
        verify(data)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return path


def parse_obo(text):
    """Parse the subset used by the pinned Mondo OBO product only."""
    terms = {}
    targets = Counter()
    for block in re.split(r"^\[\w+\]\n", text, flags=re.M):
        match = re.match(r"id: (MONDO:\d+)\n", block)
        if not match or re.search(r"^is_obsolete: true\b", block, re.M):
            continue
        code = match[1]
        if code in terms:
            raise ValueError(f"Duplicate term {code}")
        name = re.search(r"^name: (.+)$", block, re.M)[1].strip()
        aliases = {
            json.loads(m[1]).strip()
            for line in block.splitlines()
            if (m := SYNONYM.match(line)) and not EXCLUDE.search(line)
        }
        parents = set(re.findall(r"^is_a: (MONDO:\d+)\b", block, re.M))
        exact = {item.replace("Orphanet:", "ORPHA:") for item in EXACT.findall(block)}
        targets.update(exact)
        terms[code] = (name, sorted(aliases - {name, ""}), parents, exact)

    # Reject cycles or dangling MONDO parents. Retain every parent on a human disease path.
    graph = {code: values[2] for code, values in terms.items()}
    if HUMAN not in graph or set().union(*graph.values()) - graph.keys():
        raise ValueError("Missing human disease root or unknown parent")
    human = {HUMAN}
    for code in TopologicalSorter(graph).static_order():
        if graph[code] & human:
            human.add(code)

    result = {}
    for code in sorted(human):
        name, aliases, parents, exact = terms[code]
        # Enforce a bijection per namespace across all live terms before any downstream filtering.
        per_source = Counter(x.split(":")[0] for x in exact)
        unique = sorted(x for x in exact if targets[x] == 1 and per_source[x.split(":")[0]] == 1)
        result[code] = {
            "name": name,
            "aliases": aliases,
            "parents": sorted(parents & human),
            "other_parents": sorted(parents - human),
            "exact": [x for x in unique if not x.startswith("MEDGEN:")],
            "medgen": [x for x in unique if x.startswith("MEDGEN:")],
        }
    return result


def load_mondo(path=DEFAULT_PATH):
    """Return active human disease classes including their common root, keyed by MONDO ID."""
    data = Path(path).read_bytes()
    verify(data)
    header = data.split(b"[Term]", 1)[0].decode("utf-8")
    if (f"data-version: releases/{VERSION}\n" not in header or
            "property_value: terms:license http://creativecommons.org/licenses/by/4.0/\n" not in header):
        raise ValueError("Unexpected Mondo version or licence")
    return parse_obo(data.decode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--fetch", action="store_true", help="Download missing OBO and check its digest")
    args = parser.parse_args()
    terms = load_mondo(fetch(args.path) if args.fetch else args.path)
    counts = Counter(ref.split(":")[0] for t in terms.values() for ref in t["exact"] + t["medgen"])
    print(f"{VERSION}: {len(terms)} human disease terms, {dict(counts)}")


if __name__ == "__main__":
    main()
