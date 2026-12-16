"""How far the research of each phenotype of a gene's cards lies from the papers of the gene, and the MeSH topics of it.

Run after build.py. Input: src/tsugiito/data/research_topics.tsv.gz (the header of the file tells how it was built),
src/tsugiito/data/topic_pmids.tsv.gz, pipeline/config/mesh_names.tsv.gz and docs/data/cards*_index.json.
Output: docs/data/research_topics.json,
{"topics": {"<descriptor UI>": name}, "terms": {"<MP term>": [descriptor UI, ...]},
 "genes": {"<MGI ID>": [papers with MeSH terms, {"<MP term>": [similarity, [counts by topic], distinct papers on any topic or null]}]}}.
The phenotypes are those of the cards of the gene, as the unknown or as the linked known gene: the gene view ranks both,
the lowest similarity first. A row without a similarity is left out, so the page puts it last.
And docs/data/topic_papers/<number>.json for each gene of research_topics.json, {"<descriptor UI>": [PMID, ...]} for the
topics of its phenotypes, the latest first: the page fetches it when a count is clicked and opens the papers in PubMed.
No randomness.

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
PMIDS = ROOT / "src" / "tsugiito" / "data" / "topic_pmids.tsv.gz"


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


def topic_pmids(rows, data):
    """{MGI ID: {descriptor UI: [PMID, ...]}} for the topics of the phenotypes of each gene of the page data; the number
    of PMIDs must be the count of the page."""
    counts = {}
    for mgi_id, (_, by_term) in data["genes"].items():
        for term, (_, found, _) in by_term.items():
            for ui, count in zip(data["terms"][term], found):
                counts[(mgi_id, ui)] = count
    out = {mgi_id: {} for mgi_id in data["genes"]}
    for row in rows:
        if (key := (row["mgi_id"], row["topic"])) in counts:
            pmids = [int(pmid) for pmid in row["pmids"].split()]
            if len(pmids) != counts[key]:
                raise ValueError(f"{key}: {len(pmids)} PMIDs for a count of {counts[key]}")
            out[row["mgi_id"]][row["topic"]] = pmids
    if missing := [key for key, count in counts.items() if count and key[1] not in out[key[0]]]:
        raise ValueError(f"{len(missing):,} counts without PMIDs, such as {missing[0]}")
    return out


def read_table(path):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        yield from csv.DictReader((line for line in handle if not line.startswith("#")), delimiter="\t")


def descriptor_names(path=NAMES):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        return {row["ui"]: row["name"] for row in csv.DictReader(handle, delimiter="\t") if row["kind"] == "descriptor"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, required=True)
    parser.add_argument("--table", type=Path, default=TABLE)
    parser.add_argument("--pmids", type=Path, default=PMIDS)
    args = parser.parse_args()
    wanted = {(card[role], card["mp_term_id"]) for path in sorted(args.web.glob("cards*_index.json"))
              for card in json.loads(path.read_text(encoding="utf-8")) for role in ("unknown_mgi", "known_mgi")}
    data = page_data(read_table(args.table), wanted, descriptor_names())
    out = args.web / "research_topics.json"
    out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    folder = args.web / "topic_papers"
    folder.mkdir(exist_ok=True)
    for stale in folder.glob("*.json"):
        stale.unlink()
    size = 0
    for mgi_id, by_topic in sorted(topic_pmids(read_table(args.pmids), data).items()):
        path = folder / f"{mgi_id.split(':')[-1]}.json"
        path.write_bytes((json.dumps(by_topic, separators=(",", ":")) + "\n").encode("utf-8"))
        size += path.stat().st_size
    print(f"PMIDs of the topic counts: {len(data['genes']):,} gene files, {size:,} bytes under {folder}")
    ranked = sum(len(terms) for _, terms in data["genes"].values())
    print(f"{len(data['genes']):,} genes, {ranked:,} of {len(wanted):,} phenotypes of a gene with a card have a similarity; "
          f"{out.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
