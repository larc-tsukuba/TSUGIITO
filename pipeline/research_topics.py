"""How far the research of each phenotype of a gene's cards lies from the papers of the gene, and the MeSH topics of it.

Run after build.py. Input: src/tsugiito/data/research_topics.tsv.gz (the header of the file tells how it was built),
pipeline/config/mesh_names.tsv.gz and docs/data/cards*_index.json. Output: docs/data/research_topics.json,
{"topics": {"<descriptor UI>": name}, "terms": {"<MP term>": [descriptor UI, ...]},
 "genes": {"<MGI ID>": [papers with MeSH terms, {"<MP term>": [similarity, [counts by topic], distinct papers on any topic or null]}]}}.
The phenotypes are those of the cards of the gene, as the unknown or as the linked known gene: the gene view ranks both,
the lowest similarity first. A row without a similarity is left out, so the page puts it last. No randomness.

python pipeline/research_topics.py --web docs/data
"""
import argparse
import csv
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TABLE = ROOT / "src" / "tsugiito" / "data" / "research_topics.tsv.gz"
NAMES = ROOT / "pipeline" / "config" / "mesh_names.tsv.gz"


def page_data(rows, wanted, names):
    """The data of the page from the rows of the table, for the wanted (MGI ID, MP term) pairs."""
    terms, genes = {}, {}
    for row in rows:
        if (row["mgi_id"], row["mp_term_id"]) not in wanted or not row["similarity"]:
            continue
        topics = row["topics"].split("|") if row["topics"] else []
        terms[row["mp_term_id"]] = topics
        counts = [int(count) for count in row["topic_papers"].split("|")] if topics else []
        distinct = row["distinct_topic_papers"]
        by_term = genes.setdefault(row["mgi_id"], [int(row["papers"]), {}])[1]
        by_term[row["mp_term_id"]] = [float(row["similarity"]), counts, int(distinct) if distinct else None]
    used = sorted({ui for topics in terms.values() for ui in topics})
    return {"topics": {ui: names[ui] for ui in used}, "terms": terms, "genes": genes}


def descriptor_names(path=NAMES):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        return {row["ui"]: row["name"] for row in csv.DictReader(handle, delimiter="\t") if row["kind"] == "descriptor"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, required=True)
    parser.add_argument("--table", type=Path, default=TABLE)
    args = parser.parse_args()
    wanted = {(card[role], card["mp_term_id"]) for path in sorted(args.web.glob("cards*_index.json"))
              for card in json.loads(path.read_text(encoding="utf-8")) for role in ("unknown_mgi", "known_mgi")}
    with gzip.open(args.table, "rt", encoding="utf-8", newline="") as handle:
        rows = csv.DictReader((line for line in handle if not line.startswith("#")), delimiter="\t")
        data = page_data(rows, wanted, descriptor_names())
    out = args.web / "research_topics.json"
    out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    ranked = sum(len(terms) for _, terms in data["genes"].values())
    print(f"{len(data['genes']):,} genes, {ranked:,} of {len(wanted):,} phenotypes of a gene with a card have a similarity; "
          f"{out.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
