"""Build the small, versioned lookups used by the card's strain section."""

import argparse
from collections import defaultdict
import json
from pathlib import Path


def build(web):
    version = json.loads((web / "manifest.json").read_bytes())["version"]
    out = web / "card_parts"
    out.mkdir(exist_ok=True)

    def write(key, **fields):
        data = json.dumps(dict(version=version, **fields), ensure_ascii=False, separators=(",", ":"))
        (out / f"{key}.json").write_text(data + "\n", encoding="utf8", newline="\n")

    # Keep the original lookups for older clients and for validation.
    orders = json.loads((web / "impc_orders.json").read_bytes())
    groups = defaultdict(dict)
    for gene, entries in orders.items():
        groups[gene[-2:]][gene] = entries
    for suffix, entries in groups.items():
        write(f"orders-{suffix}", orders=entries)

    for path in sorted((web / "imsr_exact").glob("*.json")):
        data = json.loads(path.read_bytes())
        if data["version"] != version:
            raise ValueError(f"Inconsistent IMSR data in {path}")
        blocks = defaultdict(dict)
        for key, record in data["cards"].items():
            blocks[key[:-2]][key] = record
        for prefix, cards in blocks.items():
            ids = sorted({i for measured, cited, _ in cards.values() for i in measured + cited})
            write(prefix, date=data["date"], cards=cards,
                  alleles={i: data["alleles"][i] for i in ids})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, required=True)
    build(parser.parse_args().web)
