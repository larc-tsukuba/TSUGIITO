"""Count the papers of each gene by research field again and rewrite src/tsugiito/data/research_fields.tsv.gz.

Papers of a gene: gene2pubmed of NCBI, for the mouse gene and its one-to-one human ortholog, without the papers linked to more
than MAX_GENES genes. The field of a paper comes from its MeSH terms, from the mouse phenotypes MGI reports out of it for a mutant
of this gene alone, and from the experimental GO biological process annotations of this gene that cite it. The field of an MP term
comes from its name or from the term above it. config/research_fields.tsv holds the rules; config/mesh_trees.txt.gz the place of
each MeSH term in the tree (2026 edition, https://nlmpubs.nlm.nih.gov/projects/mesh/).

Rows: every IMPC finding that MGI does not report (lethality left out), and every phenotype for which the gene is the linked known
gene of a card.

The year and the MeSH terms of the papers are kept in --cache as lines of [PMID, year, [term, ...]], one file per reading. Only
papers that are not there are asked for at NCBI E-utilities, 200 at a time and less than three requests per second, together with
the papers of this year and the last that had no MeSH terms when they were read, because NLM adds the terms later.

The rules are those of TSUGIITO-experiments 20261212-01, unchanged. No randomness.

python pipeline/refresh/field_papers.py --data-root DATA --web WEB --cache CACHE/pubmed [--offline]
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

from common import PIPELINE, TABLES, ask, write_table
from inputs import input_path, input_version

EFETCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
MAX_GENES = 10
MAX_NEW = 200_000  # more papers than this have to come from the PubMed baseline files, not from E-utilities
EXPERIMENTAL = {"EXP", "IDA", "IPI", "IMP", "IGI", "IEP"}
CONSORTIUM = re.compile(r"\((?:KOMP|EUCOMM|IMPC|NorCOMM|NCOM)|Wtsi|Vlcg", re.I)
LETHALITY = ["MP:0010768"]
COLUMNS = ["mgi_id", "gene", "mp_term_id", "fields", "papers", "field_papers"]
HEADER = """# Papers of each gene in the research field of each IMPC finding that MGI does not report (lethality left out), and of
#   each phenotype for which the gene is the linked known gene of a card.
# fields: research fields of the MP term, separated by "|"; empty when the term has none.
# papers: PubMed papers of the gene with at least one field (gene2pubmed, mouse gene and its one-to-one human ortholog;
#   papers linked to more than 10 genes left out). field_papers: those that deal with any of the fields.
# The field of a paper comes from its MeSH terms, its MGI mouse phenotypes or its experimental GO biological process
#   annotations. gene2pubmed {version}; built by pipeline/refresh/field_papers.py on {today}."""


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


def field_functions(mp_path, go_path):
    """(fields of an MP term, fields of a GO term, fields of a MeSH term), each a function to a frozenset."""
    with open(PIPELINE / "config" / "research_fields.tsv", encoding="utf8", newline="") as stream:
        table = list(csv.DictReader(stream, delimiter="\t"))

    def rules(source, rule):
        return [(row["value"], row["area"]) for row in table if (row["source"], row["rule"]) == (source, rule)]

    by_name, by_mp, by_go, by_mesh = (rules("MP", "name contains"), rules("MP", "under"), rules("GO", "under"),
                                      rules("MeSH", "under"))
    names, alias, mp_up = obo(mp_path, "MP")
    _, _, go_up = obo(go_path, "GO")
    trees = defaultdict(list)
    with gzip.open(PIPELINE / "config" / "mesh_trees.txt.gz", "rt", encoding="utf8") as stream:
        for line in stream:
            name, _, number = line.strip().rpartition(";")
            trees[name].append(number)

    @cache
    def of_mp(term):
        name = names.get(alias.get(term, term), "")
        return (frozenset(area for value, area in by_name if value in name)
                or frozenset(area for value, area in by_mp if value in mp_up(term)))

    @cache
    def of_go(term):
        return frozenset(area for value, area in by_go if value in go_up(term))

    @cache
    def of_mesh(heading):
        if heading == "Hep G2 Cells":  # a cell line used as a tool, not liver research
            return frozenset()
        found = {area for value, area in by_mesh for number in trees.get(heading, ())
                 if number == value or number.startswith(value + ".")}
        if found & {"ear", "eye"}:  # MeSH also files hearing and vision terms under the nervous system; MP does not
            found.discard("nerve_behaviour")
        return frozenset(found)

    return of_mp, of_go, of_mesh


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


def curated_fields(data, of_mp, of_go):
    """{gene: {PMID: fields}} from the mutant phenotypes of MGI and the experimental annotations of GO."""
    fields = defaultdict(lambda: defaultdict(set))
    with open(input_path(data, "mgi_phenogenomp"), encoding="utf8") as stream:
        for line in stream:
            composition, _, _, term, references, *_ = line.rstrip("\n").split("\t")
            if term == "MP:0002169" or CONSORTIUM.search(composition) or not of_mp(term):
                continue
            genes = {allele.split("<")[0].strip() for allele in composition.split(",")
                     if "<" in allele and not re.search("cre|flp", allele, re.I) and not allele.startswith("Tg(")}
            if len(genes) == 1:
                for pmid in re.findall(r"\d+", references):
                    fields[next(iter(genes))][pmid] |= of_mp(term)
    with gzip.open(input_path(data, "go_mgi_gaf"), "rt", encoding="utf8") as stream:
        for line in stream:
            values = line.split("\t")
            if (not line.startswith("!") and values[8] == "P" and values[6] in EXPERIMENTAL and "NOT" not in values[3]
                    and of_go(values[4])):
                for pmid in re.findall(r"PMID:(\d+)", values[5]):
                    fields[values[2]][pmid] |= of_go(values[4])
    return fields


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


def read_cache(folder, wanted):
    """{PMID: (year, [MeSH term, ...])} of the wanted papers; a later reading replaces an earlier one."""
    found = {}
    for path in sorted(folder.glob("*.jsonl.gz")):
        with gzip.open(path, "rt", encoding="utf8") as stream:
            for line in stream:
                pmid, year, headings = json.loads(line)
                if pmid in wanted:
                    found[pmid] = (year, headings)
    return found


def fetch(pmids):
    """Yield [PMID, year, MeSH terms] for every paper asked for; one PubMed does not know has no year."""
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
                int(year[0]) if year else None, [heading.text for heading in article.iter("DescriptorName")]]
        for pmid in chunk:
            yield [pmid, *found.get(pmid, [None, []])]
        if start % 10000 == 0:
            print(f"{start:,} of {len(pmids):,} papers", flush=True)
        time.sleep(.4)


def mesh_of(folder, wanted, offline):
    """{PMID: (year, MeSH terms)} of the wanted papers, asking PubMed for what the cache does not hold."""
    folder.mkdir(parents=True, exist_ok=True)
    have, today = read_cache(folder, wanted), datetime.date.today()
    unread = wanted - have.keys()
    again = {pmid for pmid, (year, headings) in have.items() if not headings and year and year >= today.year - 1}
    print(f"{len(wanted):,} papers: {len(unread):,} not in the cache, {len(again):,} recent ones without MeSH terms", flush=True)
    if offline or not (unread or again):
        return have
    if len(unread) > MAX_NEW:
        raise SystemExit(f"{len(unread):,} papers are missing from {folder}; fill it from the PubMed baseline files first")
    temporary = folder / f"read_{today.isoformat()}.part"
    with gzip.open(temporary, "wt", encoding="utf8") as stream:
        for row in fetch(sorted(unread | again, key=int)):
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            have[row[0]] = (row[1], row[2])
    temporary.replace(folder / f"read_{today.isoformat()}.jsonl.gz")
    return have


def count_papers(pairs, papers, curated, mesh, of_mp, of_mesh):
    """One row per pair: the fields of the term, the papers of the gene with a field source, and those in the fields."""
    fields_of = {}
    for gene in sorted({symbol for _, symbol, _ in pairs}):
        rows = []
        for pmid in papers.get(gene, set()) | curated.get(gene, {}).keys():
            _, headings = mesh.get(pmid, (None, []))
            more = curated.get(gene, {}).get(pmid, ())
            if headings or more:
                rows.append(frozenset(more).union(*(of_mesh(heading) for heading in headings)))
        fields_of[gene] = rows
    for mgi_id, gene, term in sorted(pairs):
        fields = of_mp(term)
        yield [mgi_id, gene, term, "|".join(sorted(fields)), len(fields_of[gene]),
               sum(bool(fields & row) for row in fields_of[gene]) if fields else ""]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--web", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--offline", action="store_true", help="Use the cache alone")
    parser.add_argument("--out", type=Path, default=TABLES / "research_fields.tsv.gz")
    args = parser.parse_args()
    of_mp, of_go, of_mesh = field_functions(TABLES / "mp.obo", input_path(args.data_root, "go_basic_obo"))
    pairs = wanted_pairs(args.web)
    papers, curated = gene_papers(args.data_root), curated_fields(args.data_root, of_mp, of_go)
    genes = {symbol for _, symbol, _ in pairs}
    wanted = set().union(*(papers.get(gene, set()) | curated.get(gene, {}).keys() for gene in genes))
    mesh = mesh_of(args.cache, wanted, args.offline)
    write_table(args.out, HEADER.format(version=input_version("gene2pubmed"), today=datetime.date.today()), COLUMNS,
                count_papers(pairs, papers, curated, mesh, of_mp, of_mesh))


if __name__ == "__main__":
    main()
