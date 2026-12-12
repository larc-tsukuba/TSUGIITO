"""The SIGNOR entity and the ConnectomeDB page behind each relation a card names, so that the card can link the
database name written after the relation.

Run after build.py. Inputs: docs/data/details/*/*.json (the linking evidence of every card),
<data-root>/interaction/signaling/signor/raw/signor_{human,mouse}.tsv,
<data-root>/interaction/ligand-receptor/connectomedb/raw/ConnectomeDB2025_mouse.csv and
<data-root>/mapping/mgi/raw/HOM_MouseHumanSequence.rpt, the same files pipeline/relations.py reads.
Output: docs/data/source_ids.json,
{"SIGNOR": {"<source>|<target>": "<UniProt of the source>"}, "ConnectomeDB": {"<ligand>|<receptor>": "<page>"}}.

SIGNOR has no page per relation and its search page answers to a UniProt accession only, not to a gene symbol.
The relation page of the source entity lists the relation with its target, so the card links there. A human
row is read through the one-to-one mouse-human orthologs, as relations.py reads it; where a pair comes from
both a human and a mouse row, the human row is kept, since most of SIGNOR is curated in human.

ConnectomeDB2025 has a page per ligand-receptor pair, https://connectomedb.org/cards/<page>.html, named after
the human symbols ("human/IL6-IL6R") or, where the mouse ligand has no human ortholog, after the mouse symbols
("mouse/Ccl12-Ccr2"). The rule was checked against the site's own mouse pair table on 2026-12-08: 3,223 pages
follow the human form and the other 29 the mouse form. No randomness.

python pipeline/source_links.py --data-root /path/to/data --web docs/data
"""
import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path

# "A → (+) B [SIGNOR]" and "A ⊣ (-) B [SIGNOR]", the way relations.py writes a direct relation
SIGNOR_LINE = re.compile(r"^\s*([^\s(]+)\s*(?:->|→|⊣)\s*\([+\-−]\)\s*([^\s(\[]+)\s*\[SIGNOR\]")
# "A (ligand) → (+) B (receptor) [ConnectomeDB]", also with "co-receptor" and "; type corrected"
LIGAND_LINE = re.compile(
    r"^\s*([^\s(]+)\s*\([^()]*\)\s*(?:->|→|⊣)\s*\([+\-−]\)\s*([^\s(\[]+)[^\[]*\[ConnectomeDB")


def rows(path):
    with open(path, encoding="utf-8", newline="") as handle:
        yield from csv.reader(handle, delimiter="\t")


def card_pairs(web):
    """(source, target) of every SIGNOR relation and (ligand, receptor) of every ConnectomeDB relation on a card."""
    signor, ligand = set(), set()
    for path in sorted(Path(web).glob("details/*/*.json")):
        detail = json.loads(path.read_text(encoding="utf-8"))
        for entry in detail.get("linking_evidence", []):
            for part in re.split(r";\s*(?=[^;]*[→⊣])", entry.get("text", "")):
                if match := SIGNOR_LINE.match(part):
                    signor.add(match.groups())
                if match := LIGAND_LINE.match(part):
                    ligand.add(match.groups())
    return signor, ligand


def human_to_mouse(data_root):
    """Human symbol -> mouse symbol for one-to-one ortholog groups only."""
    groups = defaultdict(lambda: defaultdict(set))
    for row in rows(Path(data_root) / "mapping/mgi/raw/HOM_MouseHumanSequence.rpt"):
        if len(row) > 3 and row[2] in {"9606", "10090"}:
            groups[row[0]][row[2]].add(row[3])
    return {next(iter(g["9606"])): next(iter(g["10090"]))
            for g in groups.values() if len(g["9606"]) == len(g["10090"]) == 1}


def signor_ids(data_root, wanted):
    """(source, target) -> UniProt of the source entity, for the pairs in wanted."""
    mouse_of = human_to_mouse(data_root)
    found = {}
    for species in ("human", "mouse"):
        for row in rows(Path(data_root) / f"interaction/signaling/signor/raw/signor_{species}.tsv"):
            if len(row) != 29 or row[1] != "protein" or row[5] != "protein":
                continue
            a, b, taxon = row[0], row[4], row[12]
            if taxon == "9606" or (not taxon and species == "human"):
                a, b = mouse_of.get(a), mouse_of.get(b)
            elif taxon != "10090":
                continue
            if (a, b) in wanted and (a, b) not in found and row[3] == "UNIPROT":
                found[(a, b)] = row[2]
    return found


def connectome_pages(data_root, wanted):
    """(ligand, receptor) -> "<species>/<page name>" of the ConnectomeDB2025 page, for the pairs in wanted."""
    path = Path(data_root) / "interaction/ligand-receptor/connectomedb/raw/ConnectomeDB2025_mouse.csv"
    found = {}
    with open(path, encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            def first(field):
                return row[field].split(" (")[0].strip()
            # "LR Pair" rather than the symbol columns: the receptor column of some Lrp6 rows is garbled
            pair = tuple(row["LR Pair"].split())
            if pair not in wanted:
                continue
            human = (first("Human Ligand Symbols"), first("Human Receptor Symbols"))
            found[pair] = (f"mouse/{pair[0]}-{pair[1]}" if "no human ortholog" in human
                           else f"human/{human[0]}-{human[1]}")
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--web", type=Path, required=True)
    args = parser.parse_args()
    signor_wanted, ligand_wanted = card_pairs(args.web)
    signor = signor_ids(args.data_root, signor_wanted)
    pages = connectome_pages(args.data_root, ligand_wanted)
    out = {"SIGNOR": {f"{a}|{b}": uniprot for (a, b), uniprot in sorted(signor.items())},
           "ConnectomeDB": {f"{a}|{b}": page for (a, b), page in sorted(pages.items())}}
    (args.web / "source_ids.json").write_text(json.dumps(out, separators=(",", ":")) + "\n", encoding="utf-8")
    for name, found, wanted in (("SIGNOR", signor, signor_wanted), ("ConnectomeDB", pages, ligand_wanted)):
        missing = sorted(wanted - set(found))
        print(f"{name}: {len(found):,} of {len(wanted):,} pairs on the cards can be linked "
              f"({len(found) / max(len(wanted), 1):.1%}); not linked: {missing[:10]}")


if __name__ == "__main__":
    main()
