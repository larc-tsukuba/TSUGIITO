"""Write config/mesh_trees.txt.gz, config/mesh_names.tsv.gz and config/mesh_check_tags.tsv from a MeSH descriptor file
(descYYYY.gz of NLM).

mesh_trees.txt.gz: one line per tree number, "descriptor UI;tree number".
mesh_names.tsv.gz: name, descriptor UI and kind ("descriptor" for the preferred name, "entry" for another term of the
descriptor). read_cache() of topic_papers.py uses it to turn the names in older caches into descriptor UIs; an entry
term that is the name of another descriptor is left out.
mesh_check_tags.tsv: descriptor UI and name of the check tags (DescriptorClass 3; Male and Female in 2026), which tell
the sex of the subjects, not what a paper is about; topic_papers.py leaves them out. No randomness.

python pipeline/refresh/mesh_tables.py --desc desc2026.gz
https://nlmpubs.nlm.nih.gov/projects/mesh/MESH_FILES/xmlmesh/desc2026.gz
"""
import argparse
import gzip
import xml.etree.ElementTree as ET
from pathlib import Path

from common import PIPELINE


def records(path):
    """Yield (UI, preferred name, [tree number, ...], [entry term, ...], check tag?) of every descriptor."""
    with gzip.open(path) as stream:
        for _, element in ET.iterparse(stream):
            if element.tag != "DescriptorRecord":
                continue
            ui, name = element.findtext("DescriptorUI"), element.findtext("DescriptorName/String")
            trees = [tree.text for tree in element.iterfind("TreeNumberList/TreeNumber")]
            terms = sorted({term.text for term in element.iterfind("ConceptList/Concept/TermList/Term/String")} - {name})
            yield ui, name, trees, terms, element.get("DescriptorClass") == "3"
            element.clear()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--desc", type=Path, required=True)
    args = parser.parse_args()
    found = list(records(args.desc))
    preferred = {name for _, name, *_ in found}
    config = PIPELINE / "config"
    with gzip.open(config / "mesh_trees.txt.gz", "wt", encoding="utf8", newline="\n") as stream:
        for ui, _, trees, *_ in found:
            for tree in trees:
                stream.write(f"{ui};{tree}\n")
    entries = {}
    for ui, _, _, terms, _ in found:
        for term in terms:
            if term not in preferred:
                entries.setdefault(term, set()).add(ui)
    with gzip.open(config / "mesh_names.tsv.gz", "wt", encoding="utf8", newline="\n") as stream:
        stream.write("name\tui\tkind\n")
        for ui, name, *_ in sorted(found, key=lambda record: record[1]):
            stream.write(f"{name}\t{ui}\tdescriptor\n")
        for term, uis in sorted(entries.items()):
            if len(uis) == 1:
                stream.write(f"{term}\t{next(iter(uis))}\tentry\n")
    with open(config / "mesh_check_tags.tsv", "w", encoding="utf8", newline="\n") as stream:
        stream.write("ui\tname\n")
        for ui, name, *_, check in sorted(found):
            if check:
                stream.write(f"{ui}\t{name}\n")
    print(f"{len(found):,} descriptors, {sum(len(record[2]) for record in found):,} tree numbers, "
          f"{sum(len(u) == 1 for u in entries.values()):,} entry terms")


if __name__ == "__main__":
    main()
