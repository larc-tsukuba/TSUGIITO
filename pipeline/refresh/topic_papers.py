"""Rank the phenotypes of a gene by how far their research lies from the papers of the gene, and name the MeSH topics of
each phenotype; rewrite src/tsugiito/data/research_topics.tsv.gz.

A paper is the set of its MeSH descriptors (by descriptor UI) together with every descriptor above them in the MeSH tree,
without the check tags (config/mesh_check_tags.tsv: Male, Female). Each descriptor is weighted by idf, log(N / papers with
it), from config/mesh_idf.tsv.gz.
MeSH profile of an MP term, P(t): the mean of the papers from which MGI reports t or a term below it for a mutant of one
gene (config/mp_mesh_papers.tsv.gz), when there are at least MIN_PAPERS of them with MeSH terms.
Papers of a gene, Q(g): the mean of its PubMed papers with MeSH terms (gene2pubmed of NCBI, for the mouse gene and its
one-to-one human ortholog, without the papers linked to more than MAX_GENES genes).
similarity = cosine(P(t), Q(g)): the lower it is, the farther the phenotype lies from what has been written about the gene.
Topics of a phenotype: the TOPICS descriptors with the largest p_t(d) log(p_t(d) / p_all(d)) among those with
p_t(d) > p_all(d), where p_t(d) is the share of the papers of t with descriptor d and p_all(d) that of all the papers of
config/mp_mesh_papers.tsv.gz; of a descriptor and one above it, the lower one is kept. topic_papers: papers of the gene
with each topic. The method is that of TSUGIITO-experiments 20261215-08 (distance) and 20261215-09 (topics, rule C).
The PMIDs behind each count go to --pmids (research_topics.py writes them for the page, which links a count to PubMed).

config/mp_mesh_papers.tsv.gz and config/mesh_idf.tsv.gz are written once a year by refresh/mesh_profiles.py, so that the
monthly update keeps the weights fixed; the papers of the genes follow gene2pubmed every month.

Rows: every IMPC finding that MGI does not report (lethality left out), and every phenotype for which the gene is the linked
known gene of a card. A row without a profile of the term or without a paper of the gene has no similarity.

The year and the MeSH terms of the papers are kept in --cache as lines of [PMID, year, [descriptor UI, ...]], one file per
reading. MeSH renames descriptors every year, so a name would lose its place in the tree without notice; the UI keeps it.
Older readings hold names, which are turned into UIs with config/mesh_names.tsv.gz; a paper with a name that is not found
is counted, printed and asked for again. Only papers that are not there are asked for at NCBI E-utilities, 200 at a time and
less than three requests per second, together with the papers of this year and the last that had no MeSH terms when they
were read, because NLM adds the terms later. No randomness.

python pipeline/refresh/topic_papers.py --data-root DATA --web WEB --cache CACHE/pubmed [--offline]
Output: src/tsugiito/data/research_topics.tsv.gz and src/tsugiito/data/topic_pmids.tsv.gz.
"""
import argparse
import csv
import datetime
import gzip
import json
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from functools import cache
from pathlib import Path

import numpy as np

from common import PIPELINE, TABLES, ask, write_table
from inputs import input_path, input_version

EFETCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
CONFIG = PIPELINE / "config"
MAX_GENES = 10
MIN_PAPERS = 5
TOPICS = 3
DESCRIPTOR_UI = re.compile(r"D\d{6,9}")
MAX_NEW = 200_000  # more papers than this have to come from the PubMed baseline files, not from E-utilities
CONSORTIUM = re.compile(r"\((?:KOMP|EUCOMM|IMPC|NorCOMM|NCOM)|Wtsi|Vlcg", re.I)
LETHALITY = ["MP:0010768"]
COLUMNS = ["mgi_id", "gene", "mp_term_id", "papers", "similarity", "topics", "topic_papers", "distinct_topic_papers"]
HEADER = """# MeSH distance between the research of each IMPC finding that MGI does not report (lethality left out), or of each
#   phenotype for which the gene is the linked known gene of a card, and the papers of the gene.
# papers: PubMed papers of the gene with MeSH terms (gene2pubmed, mouse gene and its one-to-one human ortholog; papers
#   linked to more than 10 genes left out).
# similarity: cosine between the MeSH profile of the phenotype (MGI papers that report it, {profiles}) and the papers of
#   the gene, idf-weighted, MeSH tree ancestors included; lower = farther from the research of the gene. Empty when the
#   phenotype has fewer than 5 MGI papers with MeSH terms or the gene has no paper.
# topics: the 3 MeSH descriptor UIs that most set the phenotype apart from all MGI papers, separated by "|";
#   topic_papers: papers of the gene with each of them.
#   distinct_topic_papers: papers with at least one of the topics, counting each PMID once. Empty if unavailable.
# gene2pubmed {version}; built by pipeline/refresh/topic_papers.py on {today}."""
PMID_COLUMNS = ["mgi_id", "topic", "papers", "pmids"]
PMID_HEADER = """# The papers of a gene behind each count of topic_papers in research_topics.tsv.gz: the PubMed papers of the gene with
#   MeSH terms (as there) that carry the topic or a descriptor below it in the MeSH tree.
# topic: MeSH descriptor UI; papers: the number of PMIDs; pmids: separated by spaces, the larger first (PubMed numbers
#   papers in the order they enter it, so the recent ones come first).
# gene2pubmed {version}; built by pipeline/refresh/topic_papers.py on {today}."""


class Everything:
    """A set that holds every PMID, for reading the whole cache."""

    def __contains__(self, item):
        return True


def obo(path, prefix):
    """(names, primary id of each alt_id, the function giving a term with every term above it) of an ontology."""
    parents, names, alias, term = defaultdict(set), {}, {}, None
    with open(path, encoding="utf8") as stream:
        for line in stream:
            line = line.rstrip("\n")
            if line.startswith("["):
                term = None
            elif line.startswith(f"id: {prefix}:"):
                term = line[4:]
            elif term and line.startswith("name: "):
                names[term] = line[6:]
            elif term and line.startswith("alt_id: "):
                alias[line[8:]] = term
            elif term and (found := re.match(rf"(?:is_a: |relationship: part_of )({prefix}:\d+)", line)):
                parents[term].add(found[1])

    @cache
    def up(term):
        term = alias.get(term, term)
        return frozenset({term}).union(*(up(parent) for parent in parents.get(term, ())))

    return names, alias, up



def gene_papers(data):
    """{mouse gene symbol: PMIDs} from gene2pubmed."""
    groups = defaultdict(lambda: {"10090": [], "9606": []})
    with open(input_path(data, "mgi_hom_mouse_human"), encoding="utf8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            groups[row["DB Class Key"]][row["NCBI Taxon ID"]].append((row["Symbol"], row["EntrezGene ID"]))
    symbol = {"10090": {}, "9606": {}}
    for group in groups.values():
        symbol["10090"].update({entrez: name for name, entrez in group["10090"]})
        if len(group["10090"]) == len(group["9606"]) == 1:
            symbol["9606"][group["9606"][0][1]] = group["10090"][0][0]
    with open(input_path(data, "mgi_entrezgene"), encoding="utf8") as stream:
        for line in stream:
            values = line.rstrip("\n").split("\t")
            if len(values) > 8 and values[8] and values[2] == "O":
                symbol["10090"].setdefault(values[8], values[1])
    size, links, papers = Counter(), [], defaultdict(set)
    with gzip.open(input_path(data, "gene2pubmed"), "rt") as stream:
        for line in stream:
            taxon, gene, pmid = line.split()[:3]
            if taxon in symbol:
                size[pmid] += 1
                if name := symbol[taxon].get(gene):
                    links.append((name, pmid))
    for name, pmid in links:
        if size[pmid] <= MAX_GENES:
            papers[name].add(pmid)
    return papers



def wanted_pairs(web):
    """{(MGI ID, symbol, MP term)} of the findings MGI does not report and of the known genes of the cards."""
    pairs = set()
    for name in ("findings.json", "findings_het.json", "findings_any.json"):
        data = json.loads((web / name).read_text(encoding="utf8"))
        for row in data["rows"]:
            symbol, mgi_id = data["genes"][row[0]][:2]
            term, _, tops = data["terms"][row[1]]
            if row[2].startswith("underexplored") and tops != LETHALITY:
                pairs.add((mgi_id, symbol, term))
    for path in web.glob("cards*_index.json"):
        for card in json.loads(path.read_text(encoding="utf8")):
            pairs.add((card["known_mgi"], card["known_gene"], card["mp_term_id"]))
    return pairs


def mesh_names():
    """{MeSH name: descriptor UI}: preferred names first, then the entry terms that belong to one descriptor alone."""
    names = {}
    with gzip.open(PIPELINE / "config" / "mesh_names.tsv.gz", "rt", encoding="utf8") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            names.setdefault(row["name"], row["ui"])
    return names


def read_cache(folder, wanted):
    """({PMID: (year, [descriptor UI, ...])} of the wanted papers, PMIDs with a MeSH name that has no UI).

    A later reading replaces an earlier one. Names of older readings are turned into UIs."""
    found, names, unknown = {}, None, {}
    for path in sorted(folder.glob("*.jsonl.gz")):
        with gzip.open(path, "rt", encoding="utf8") as stream:
            for line in stream:
                pmid, year, headings = json.loads(line)
                if pmid not in wanted:
                    continue
                if not all(DESCRIPTOR_UI.fullmatch(heading) for heading in headings):
                    names = names or mesh_names()
                    missing = [heading for heading in headings if not DESCRIPTOR_UI.fullmatch(heading) and heading not in names]
                    headings = [heading if DESCRIPTOR_UI.fullmatch(heading) else names[heading]
                                for heading in headings if heading not in missing]
                    if missing:
                        unknown[pmid] = missing
                    else:
                        unknown.pop(pmid, None)
                else:
                    unknown.pop(pmid, None)
                found[pmid] = (year, headings)
    if unknown:
        names = Counter(name for missing in unknown.values() for name in missing)
        print(f"{len(unknown):,} papers have MeSH names without a descriptor UI; most common: {names.most_common(10)}",
              flush=True)
    return found, set(unknown)


def fetch(pmids):
    """Yield [PMID, year, descriptor UIs] for every paper asked for; one PubMed does not know has no year."""
    for start in range(0, len(pmids), 200):
        chunk = pmids[start:start + 200]
        body = urllib.parse.urlencode({"db": "pubmed", "retmode": "xml", "id": ",".join(chunk)}).encode()
        for attempt in range(4):
            try:
                root = ET.fromstring(ask(EFETCH, data=body, timeout=90))
                break
            except ET.ParseError:  # a truncated answer
                if attempt == 3:
                    raise
                time.sleep(10)
        found = {}
        for article in root.iter("PubmedArticle"):
            date = article.find(".//JournalIssue/PubDate")
            year = re.search(r"\d{4}", " ".join(date.itertext())) if date is not None else None
            found[article.findtext("MedlineCitation/PMID")] = [
                int(year[0]) if year else None, [heading.get("UI") for heading in article.iter("DescriptorName")]]
        for pmid in chunk:
            yield [pmid, *found.get(pmid, [None, []])]
        if start % 10000 == 0:
            print(f"{start:,} of {len(pmids):,} papers", flush=True)
        time.sleep(.4)


def mesh_of(folder, wanted, offline):
    """{PMID: (year, descriptor UIs)} of the wanted papers, asking PubMed for what the cache does not hold."""
    folder.mkdir(parents=True, exist_ok=True)
    (have, unnamed), today = read_cache(folder, wanted), datetime.date.today()
    unread = wanted - have.keys()
    again = {pmid for pmid, (year, headings) in have.items() if not headings and year and year >= today.year - 1} | unnamed
    print(f"{len(wanted):,} papers: {len(unread):,} not in the cache, {len(again - unnamed):,} recent ones without MeSH terms, "
          f"{len(unnamed):,} with a MeSH name without a UI", flush=True)
    if offline or not (unread or again):
        return have
    if len(unread) > MAX_NEW:
        raise SystemExit(f"{len(unread):,} papers are missing from {folder}; fill it from the PubMed baseline files first")
    # a second reading on the same day gets a new name, so that it never replaces the first; it sorts after it
    name, number = f"read_{today.isoformat()}", 1
    while (folder / f"{name}.jsonl.gz").exists():
        name, number = f"read_{today.isoformat()}_{number}", number + 1
    temporary = folder / f"{name}.part"
    with gzip.open(temporary, "wt", encoding="utf8") as stream:
        for row in fetch(sorted(unread | again, key=int)):
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            have[row[0]] = (row[1], row[2])
    temporary.replace(folder / f"{name}.jsonl.gz")
    return have


def single_gene_reports(data):
    """Sorted unique (MP term, PMID) pairs of the phenotypes MGI reports for a mutant of one gene (no consortium allele,
    no cre or flp driver, no transgene, without "no abnormal phenotype detected")."""
    pairs = set()
    with open(input_path(data, "mgi_phenogenomp"), encoding="utf8") as stream:
        for line in stream:
            composition, _, _, term, references, *_ = line.rstrip("\n").split("\t")
            if term == "MP:0002169" or CONSORTIUM.search(composition):
                continue
            genes = {allele.split("<")[0].strip() for allele in composition.split(",")
                     if "<" in allele and not re.search("cre|flp", allele, re.I) and not allele.startswith("Tg(")}
            if len(genes) == 1:
                pairs.update((term, pmid) for pmid in re.findall(r"\d+", references))
    return sorted(pairs, key=lambda pair: (pair[0], int(pair[1])))


def read_rows(path):
    """The rows of a table with comment lines on top."""
    with gzip.open(path, "rt", encoding="utf8", newline="") as stream:
        return list(csv.DictReader((line for line in stream if not line.startswith("#")), delimiter="\t"))


def mesh_tree():
    """(descriptor UIs, {UI: name}, {UI: array of the indices of the UI and every descriptor above it}, {index: indices
    above it}); the check tags are left out."""
    with gzip.open(CONFIG / "mesh_names.tsv.gz", "rt", encoding="utf8") as stream:
        names = {row["ui"]: row["name"] for row in csv.DictReader(stream, delimiter="\t") if row["kind"] == "descriptor"}
    with open(CONFIG / "mesh_check_tags.tsv", encoding="utf8") as stream:
        check = {row["ui"] for row in csv.DictReader(stream, delimiter="\t")}
    numbers, ui_of = defaultdict(list), {}
    with gzip.open(CONFIG / "mesh_trees.txt.gz", "rt", encoding="utf8") as stream:
        for line in stream:
            ui, _, number = line.strip().partition(";")
            numbers[ui].append(number)
            ui_of[number] = ui
    vocabulary = sorted(names)
    index = {ui: i for i, ui in enumerate(vocabulary)}
    expand = {}
    for ui in vocabulary:
        above = {ui}
        for number in numbers.get(ui, ()):
            parts = number.split(".")
            above |= {ui_of[".".join(parts[:k])] for k in range(1, len(parts)) if ".".join(parts[:k]) in ui_of}
        expand[ui] = np.array(sorted(index[u] for u in above if u not in check), np.int32)
    ancestors = {index[ui]: set(expand[ui].tolist()) - {index[ui]} for ui in vocabulary}
    return vocabulary, names, expand, ancestors


def nodes(headings, expand):
    """Indices of the descriptors of a paper and of every descriptor above them."""
    found = [expand[heading] for heading in headings if heading in expand]
    return np.unique(np.concatenate(found)) if found else np.zeros(0, np.int32)


def share(papers, size):
    """Share of the papers (arrays of node indices) that carry each node."""
    counts = np.bincount(np.concatenate(papers), minlength=size) if papers else np.zeros(size)
    return counts / max(len(papers), 1)


def topics(p_term, p_all, ancestors):
    """Rule C of 20261215-09: the TOPICS nodes with the largest p_t log(p_t / p_all), p_t > p_all, keeping the lower of
    a node and one above it."""
    with np.errstate(divide="ignore", invalid="ignore"):
        score = np.where((p_term > p_all) & (p_all > 0), p_term * np.log(p_term / p_all), 0)
    chosen = []
    for node in np.argsort(-score, kind="stable")[:60]:
        node = int(node)
        if score[node] <= 0:
            break
        if any(node in ancestors[other] for other in chosen):
            continue
        chosen = [other for other in chosen if other not in ancestors[node]] + [node]
        if len(chosen) == TOPICS:
            break
    return chosen


def topic_paper_sets(found, relevant):
    """Index the distinct papers of one gene by the topics needed for its phenotypes."""
    matches = defaultdict(set)
    for index, nodes_in_paper in enumerate(found):
        for node in relevant.intersection(nodes_in_paper):
            matches[node].add(index)
    return matches


def research_topics(pairs, papers, reports, mesh, mp_up, tree, idf, pmids=None):
    """One row per pair (see COLUMNS). When pmids is a dict, it receives {(MGI ID, topic UI): PMIDs, the larger first}
    for every topic of the rows with a paper, as the rows are made."""
    vocabulary, _, expand, ancestors = tree
    size = len(vocabulary)
    paper_nodes = {pmid: found for pmid, (_, headings) in mesh.items() if len(found := nodes(headings, expand))}
    terms = {term for _, _, term in pairs}
    of_term, every = defaultdict(set), set()
    above = {}
    for reported, pmid in reports:
        if pmid in paper_nodes:
            every.add(pmid)
            if reported not in above:
                above[reported] = mp_up(reported) & terms
            for term in above[reported]:
                of_term[term].add(pmid)
    p_all = share([paper_nodes[pmid] for pmid in sorted(every)], size)
    profile, shown = {}, {}
    for term in sorted(terms):
        if len(of_term[term]) >= MIN_PAPERS:
            p_term = share([paper_nodes[pmid] for pmid in sorted(of_term[term])], size)
            vector = p_term * idf
            profile[term] = vector / (np.linalg.norm(vector) or 1)
            shown[term] = topics(p_term, p_all, ancestors)
    print(f"{len(terms):,} phenotypes, {len(profile):,} with a profile; {len(every):,} MGI papers with MeSH terms", flush=True)
    by_gene = defaultdict(list)
    for mgi_id, gene, term in sorted(pairs):
        by_gene[(mgi_id, gene)].append(term)
    for (mgi_id, gene), gene_terms in by_gene.items():
        of_gene = [pmid for pmid in sorted(papers.get(gene, ()), key=int) if pmid in paper_nodes]
        found = [paper_nodes[pmid] for pmid in of_gene]
        have = np.bincount(np.concatenate(found), minlength=size) if found else np.zeros(size, int)
        vector = have / max(len(found), 1) * idf
        vector = vector / (np.linalg.norm(vector) or 1)
        relevant = {node for term in gene_terms for node in shown.get(term, [])}
        matches = topic_paper_sets(found, relevant)
        if pmids is not None and found:
            for node in sorted(relevant):
                pmids[(mgi_id, vocabulary[node])] = [of_gene[i] for i in sorted(matches[node], reverse=True)]
        for term in gene_terms:
            nodes_shown = shown.get(term, [])
            similarity = f"{float(profile[term] @ vector):.4f}" if term in profile and found else ""
            yield [mgi_id, gene, term, len(found), similarity, "|".join(vocabulary[node] for node in nodes_shown),
                   "|".join(str(int(have[node])) for node in nodes_shown) if found else "",
                   len(set().union(*(matches[node] for node in nodes_shown))) if found and nodes_shown else ""]


def frozen_inputs(vocabulary):
    """(MP term, PMID) pairs of config/mp_mesh_papers.tsv.gz and the idf of each descriptor from config/mesh_idf.tsv.gz."""
    reports = [(row["mp_term_id"], row["pmid"]) for row in read_rows(CONFIG / "mp_mesh_papers.tsv.gz")]
    weight = {row["ui"]: float(row["idf"]) for row in read_rows(CONFIG / "mesh_idf.tsv.gz")}
    return reports, np.array([weight.get(ui, 0.0) for ui in vocabulary])


def profiles_line():
    """The provenance line of the frozen profile files, for the header."""
    with gzip.open(CONFIG / "mp_mesh_papers.tsv.gz", "rt", encoding="utf8") as stream:
        first = stream.readline()
    return re.sub(r"^#\s*", "", first).strip().rstrip(".")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--web", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--offline", action="store_true", help="Use the cache alone")
    parser.add_argument("--out", type=Path, default=TABLES / "research_topics.tsv.gz")
    parser.add_argument("--pmids", type=Path, default=TABLES / "topic_pmids.tsv.gz")
    args = parser.parse_args()
    _, _, mp_up = obo(TABLES / "mp.obo", "MP")
    tree = mesh_tree()
    reports, idf = frozen_inputs(tree[0])
    pairs = wanted_pairs(args.web)
    papers = gene_papers(args.data_root)
    genes = {symbol for _, symbol, _ in pairs}
    wanted = set().union(*(papers.get(gene, set()) for gene in genes)) | {pmid for _, pmid in reports}
    mesh = mesh_of(args.cache, wanted, args.offline)
    version, today = input_version("gene2pubmed"), datetime.date.today()
    header = HEADER.format(profiles=profiles_line(), version=version, today=today)
    by_topic = {}
    write_table(args.out, header, COLUMNS, research_topics(pairs, papers, reports, mesh, mp_up, tree, idf, by_topic))
    write_table(args.pmids, PMID_HEADER.format(version=version, today=today), PMID_COLUMNS,
                ([mgi_id, ui, len(found), " ".join(found)] for (mgi_id, ui), found in sorted(by_topic.items())))


if __name__ == "__main__":
    main()
