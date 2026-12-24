"""Build static navigation paths for the disease index, keeping Orphanet's polyhierarchy.

Run after human_disease.py. For sources, reuse and checks see disease_classes.md.
"""
import argparse
import hashlib
import json
import urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "2026-12-14"
ORIGIN = "https://www.orphadata.com/data/xml/"
SOURCE = (
    "Orphadata Science: Free access data from Orphanet. © INSERM 1999. "
    f"https://sciences.orphadata.com/classifications/ Data version {VERSION}. "
    "Filtered to indexed diseases. CC BY 4.0 https://creativecommons.org/licenses/by/4.0/"
)
CODES_SHA256 = "97af78eea8ddab71ae1e1659db7a94a272651f95089ff367d382507292497144"
# The official classification page licenses all files. The genetic file alone omits the XML field.
NO_LICENSE_FIELD = "4c748013c13734091df85af3a04a8b2a28d957e63d3997908fc8730e3ab385f5"


def source_roots(cache, fetch):
    manifest = Path(__file__).with_suffix(".sha256").read_text(encoding="utf-8").splitlines()
    for line in manifest:
        digest, filename = line.split()
        path = cache / filename
        if fetch and not path.exists():
            with urllib.request.urlopen(ORIGIN + filename, timeout=180) as response:
                data = response.read()
        else:
            data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Unexpected classification release: {filename}")
        root = ET.fromstring(data)
        license_id = root.findtext("Availability/Licence/ShortIdentifier")
        if license_id != "CC-BY-4.0" and not (license_id is None and digest == NO_LICENSE_FIELD):
            raise ValueError(f"Review licensing for {filename}")
        if root.get("date", "").split(" ")[0] != VERSION:
            raise ValueError(f"Unexpected date for {filename}")
        nodes = root.findall("ClassificationList/Classification/RootNodeList/RootNode")
        if len(nodes) != 1:
            raise ValueError(f"Check classification roots for {filename}")
        if not path.exists():
            cache.mkdir(exist_ok=True, parents=True)
            path.write_bytes(data)
        yield nodes[0]


def navigation(roots, indexed):
    """Use the entire retained subtree to distinguish contexts before combining identical paths."""
    variants = defaultdict(set)

    def visit(branch):
        record = branch.find("DisorderClassificationNodeAssociation/Disorder")
        code = "ORPHA:" + record.findtext("OrphaCode")
        name = record.findtext("Name").strip()
        children = set()
        members = {code} & indexed
        branches = branch.findall("ChildrenList/Children")
        for child in branches:
            subtree, ids = visit(child)
            members.update(ids)
            if subtree:
                children.add(subtree)
        # A terminal disease is a result, not another navigation heading.
        if not branches or not members:
            return None, members
        node = (code, name, tuple(sorted(children)), tuple(sorted(members)))
        variants[code].add(node)
        return node, members

    categories = []
    for root in roots:
        node, _ = visit(root)
        if node:
            categories.append(node)

    def key(node):
        code = node[0]
        if len(variants[code]) == 1:
            return code
        encoded = json.dumps(node, separators=(",", ":")).encode()
        return code + "@" + hashlib.sha256(encoded).hexdigest()[:12]

    def by_name(nodes):
        return [key(node) for node in sorted(nodes, key=lambda n: (n[1].casefold(), n))]

    nodes = {}
    for choices in variants.values():
        for node in choices:
            code, name, children, members = node
            label = key(node)
            if label in nodes:
                raise ValueError(f"Conflicting classification key: {label}")
            nodes[label] = {"name": name, "orpha": code, "children": by_name(children), "ids": list(members)}
    return {"version": VERSION, "source": SOURCE, "categories": by_name(categories), "nodes": dict(sorted(nodes.items()))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, default=ROOT / "docs/data")
    parser.add_argument("--cache", type=Path, default=ROOT / ".cache/classes")
    parser.add_argument("--fetch", action="store_true", help="Fetch missing inputs and check SHA-256")
    parser.add_argument("--check", action="store_true", help="Require byte-identical output")
    args = parser.parse_args()
    index = json.loads((args.web / "disease.json").read_bytes())
    ids = set(index["diseases"])
    if index["version"] != VERSION or hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest() != CODES_SHA256:
        raise ValueError("Disease IDs or release changed. Recheck the classification inputs and coverage.")
    payload = navigation(source_roots(args.cache, args.fetch), ids)
    result = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    path = args.web / "disease_classes.json"
    if args.check:
        if result != path.read_bytes():
            raise ValueError(f"Outdated {path}")
    else:
        path.write_bytes(result)
    nodes = payload["nodes"]
    classified = {item for key in payload["categories"] for item in nodes[key]["ids"]}
    print(f"{len(payload['categories'])} categories, {len(nodes)} headings, {len(classified)}/{len(ids)} diseases")
    print(f"Unclassified: {sorted(ids - classified)}")
    print(f"{len(result)} bytes, SHA-256 {hashlib.sha256(result).hexdigest()}")


if __name__ == "__main__":
    main()
