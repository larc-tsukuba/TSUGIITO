"""Current annotations shown for context only. None participates in candidate selection or ranking."""
from collections import Counter, defaultdict
import csv
from functools import lru_cache
import gzip
import json
import math
import mmap
from pathlib import Path


PUBTATOR = "literature/pubtator3/raw/relation2pubtator3.gz"


def go_bp(data):
    from tables import obo, rows
    ontology = {t: f for t, f in obo(data / "ontology/go/raw/go-basic.obo").items()
                if f["namespace"] == ["biological_process"]}
    alt = {x: t for t, f in ontology.items() for x in f["alt_id"]}

    @lru_cache(None)
    def ancestors(t):
        f = ontology[t]
        parents = f["is_a"] + [s.split()[1] for s in f["relationship"] if s.startswith("part_of ")]
        return {t}.union(*(ancestors(p) for p in parents if p in ontology))

    by_gene = defaultdict(set)
    for r in rows(data / "gene-function/go/raw/mgi.gaf.gz"):
        t = alt.get(r[4], r[4])
        if t in ontology and r[8] == "P" and r[6] != "ND" and "NOT" not in r[3].split("|"):
            gene = r[1] if r[1].startswith("MGI:") else "MGI:" + r[1]
            by_gene[gene].update(ancestors(t))
    return by_gene, {k: f["name"][0] for k, f in ontology.items()}


def gxd(data):
    from phenotypes import dump_rows
    by_gene = defaultdict(set)
    with (data / "phenotype/mgi/raw/mgd.postgres.dump").open("rb") as f, mmap.mmap(
            f.fileno(), 0, access=mmap.ACCESS_READ) as ar:
        markers = {r[5]: r[1].decode() for r in dump_rows(ar, "acc_accession")
                   if r[1].startswith(b"MGI:") and r[6] == b"2" and r[4] == b"1" and r[8] == b"1"}
        tissues = {r[0]: r[2].decode("latin1") for r in dump_rows(ar, "voc_term")}
        stages = {r[0]: r[1].decode() for r in dump_rows(ar, "gxd_theilerstage")}
        for r in dump_rows(ar, "gxd_expression"):
            if (len(r) > 20 and r[12] == r[18] == b"1" and r[5] in markers
                    and r[6] in tissues and r[8] in stages):
                by_gene[markers[r[5]]].add((r[6], r[8]))
    if not by_gene:
        raise ValueError("No GXD marker annotations")
    return by_gene, {k: f"{tissues[k[0]]} (Theiler stage {stages[k[1]]})"
                     for ts in by_gene.values() for k in ts}


def pubtator(data, wanted):
    groups = defaultdict(set)
    ids = defaultdict(set)
    with (data / "mapping/mgi/raw/HOM_MouseHumanSequence.rpt").open(encoding="utf8") as f:
        records = [r for r in csv.reader(f, delimiter="\t") if len(r) >= 6]
    for r in records:
        if r[2] == "10090":
            groups[r[0]].add(r[5])
    for r in records:
        if r[2] in {"10090", "9606"} and r[4]:
            ids[r[4]].update(groups[r[0]])
    genes = {g for key in wanted for g in key}

    @lru_cache(None)
    def expand(field):
        return set().union(*(ids.get(i, ()) for i in field[5:].split(";"))) & genes

    found = defaultdict(set)
    with gzip.open(data / PUBTATOR, "rt", encoding="utf8") as f:
        for line in f:
            r = line.rstrip("\n").split("\t")
            if len(r) < 4 or not r[2].startswith("Gene|") or not r[3].startswith("Gene|") or not r[0].isdigit():
                continue
            for a in expand(r[2]):
                for b in expand(r[3]):
                    key = (a, b) if a < b else (b, a)
                    if key in wanted:
                        found[key].add(int(r[0]))
    return found


def pair(card):
    return tuple(sorted((card["unknown_mgi"], card["known_mgi"])))


def annotations(data, wanted):
    result = defaultdict(list)
    for label, load in (("GO-BP", go_bp), ("GXD", gxd)):
        genes, names = load(data)
        size = Counter(k for terms in genes.values() for k in terms)
        limit = math.isqrt(len(genes))
        hits = 0
        for key in sorted(wanted):
            a, b = key
            shared = set(genes.get(a, ())).intersection(genes.get(b, ()))
            chosen = sorted((k for k in shared if 2 <= size[k] <= limit), key=lambda k: (size[k], k))
            if chosen:
                hits += 1
                values = [f"{names[k]} ({k})" if label == "GO-BP" else names[k] for k in chosen[:3]]
                result[key].append(dict(type=label, text="; ".join(values)))
        print(label, len(genes), hits, flush=True)
    papers = pubtator(data, wanted)
    print("PubTator3", len(papers), flush=True)
    for key, ids in papers.items():
        result[key].append(dict(type="PubTator3", text="Gene relationships extracted from mouse or human papers",
                                pmids=[str(i) for i in sorted(ids, reverse=True)[:5]]))
    return result


if __name__ == "__main__":
    import sys
    data, web, output = map(Path, sys.argv[1:])
    wanted = {pair(c) for f in web.glob("cards*_index.json") for c in json.loads(f.read_bytes())}
    hits = annotations(data, wanted)
    output.write_text(json.dumps([[*k, hits.get(k, [])] for k in sorted(wanted)], ensure_ascii=False),
                      encoding="utf8")
