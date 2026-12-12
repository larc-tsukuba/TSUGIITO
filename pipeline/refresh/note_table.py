"""Read the phenotype annotation notes of MGI again and rewrite src/tsugiito/data/mgi_notes.tsv.gz.

MGI's bulk reports carry the genotype, the MP term and the paper of an annotation, but not the curator's own description of what
was seen ("spleen enlarged 3-5X by 10-15 weeks of age"). Those descriptions are read from MouseMine, the InterMine web service
over MGI: the notes themselves and the genotypes with their alleles, joined on the genotype.

Kept rows: a genotype that carries exactly one gene, so that the description speaks of that gene alone; a description that is
not empty; and a note type that says what was seen (MGI:General) or how the genetic background changed it (MGI:Background
sensitivity). MGI:Normal notes, which say what was no different from the controls, are left out.

Paging needs a total order, or a deep offset times out at the gateway, so every query sorts on all of its key columns. Every page
is kept in --raw, and a page already there is not asked for again. Rows are deduplicated on the whole row, so a page boundary
cannot double a row; fewer rows than MouseMine counted before the first page stop the script. No randomness.

The rules are those of TSUGIITO-experiments 20261208-01, unchanged.

python pipeline/refresh/note_table.py --raw RAW/mgi_notes [--out src/tsugiito/data/mgi_notes.tsv.gz]
"""
import argparse
import datetime
import gzip
import json
import time
import urllib.parse
from collections import defaultdict
from pathlib import Path

from common import TABLES, ask, write_table

SERVICE = "https://www.mousemine.org/mousemine/service"
PAGE = 1000  # the largest page confirmed to answer
PAUSE = 0.2
KEPT_TYPES = {"MGI:General", "MGI:Background sensitivity"}
COLUMNS = ["gene_mgi_id", "gene_symbol", "genotype_id", "genotype_symbol", "zygosity", "background",
           "mp_term_id", "mp_term_name", "pubmed_id", "note_type", "description"]
HEADER = ("# MGI phenotype annotation notes of single-gene genotypes, the curator's own description of what was seen. Read from "
          "MouseMine (release {release}) on {read}; MGI data are CC BY 4.0, cite Mouse Genome Informatics, The Jackson "
          "Laboratory. Built by pipeline/refresh/note_table.py.")

NOTES_VIEW = (
    "Genotype.primaryIdentifier "
    "Genotype.ontologyAnnotations.ontologyTerm.identifier "
    "Genotype.ontologyAnnotations.ontologyTerm.name "
    "Genotype.ontologyAnnotations.evidence.publications.pubMedId "
    "Genotype.ontologyAnnotations.evidence.comments.type "
    "Genotype.ontologyAnnotations.evidence.comments.description"
)
NOTES_SORT = (
    "Genotype.primaryIdentifier asc "
    "Genotype.ontologyAnnotations.ontologyTerm.identifier asc "
    "Genotype.ontologyAnnotations.evidence.comments.description asc "
    "Genotype.ontologyAnnotations.evidence.publications.pubMedId asc"
)
NOTES_QUERY = (
    f'<query model="genomic" view="{NOTES_VIEW}" sortOrder="{NOTES_SORT}">'
    '<constraint path="Genotype.ontologyAnnotations.ontologyTerm" type="MPTerm"/>'
    "</query>"
)

GENOTYPE_VIEW = (
    "Genotype.primaryIdentifier Genotype.symbol Genotype.zygosity Genotype.background.name "
    "Genotype.alleles.feature.primaryIdentifier Genotype.alleles.feature.symbol"
)
GENOTYPE_SORT = "Genotype.primaryIdentifier asc Genotype.alleles.feature.primaryIdentifier asc"
GENOTYPE_QUERY = (
    f'<query model="genomic" view="{GENOTYPE_VIEW}" sortOrder="{GENOTYPE_SORT}">'
    '<constraint path="Genotype.ontologyAnnotations.ontologyTerm" type="MPTerm"/>'
    "</query>"
)

NOTES_COLUMNS = ["genotype_id", "mp_term_id", "mp_term_name", "pubmed_id", "note_type", "description"]
GENOTYPE_COLUMNS = ["genotype_id", "genotype_symbol", "zygosity", "background", "gene_mgi_id", "gene_symbol"]


def ask_mousemine(query, form, **fields):
    return ask(f"{SERVICE}/query/results?" + urllib.parse.urlencode({"query": query, "format": form, **fields})).decode("utf-8")


def reading(raw):
    """The day and the MouseMine release of the reading, with the number of rows of each query, written before the first page."""
    path = raw / "reading.json"
    if not path.exists():
        raw.mkdir(parents=True, exist_ok=True)
        state = {"read": datetime.date.today().isoformat(),
                 "release": ask(f"{SERVICE}/version/release").decode("utf-8").strip().strip('"'),
                 "notes": int(ask_mousemine(NOTES_QUERY, "count")), "genotypes": int(ask_mousemine(GENOTYPE_QUERY, "count"))}
        path.write_text(json.dumps(state), encoding="utf-8")
    return json.loads(path.read_text(encoding="utf-8"))


def pages(raw, label, query, columns, total):
    """Every row of a query as a dict, page by page, deduplicated on the whole row."""
    seen, read = {}, 0
    for start in range(0, total, PAGE):
        path = raw / f"{label}_{start:08d}.tsv.gz"
        if not path.exists():
            body = ask_mousemine(query, "tab", start=start, size=PAGE)
            path.write_bytes(gzip.compress(body.encode("utf-8"), mtime=0))
            if start % 20000 == 0:
                print(f"{label}: {start:,} of {total:,}", flush=True)
            time.sleep(PAUSE)
        for line in gzip.decompress(path.read_bytes()).decode("utf-8").split("\n"):
            if line.strip():
                read += 1
                values = line.split("\t")
                values += [""] * (len(columns) - len(values))
                seen[tuple(value.strip() for value in values[:len(columns)])] = None
    if read < total:
        raise SystemExit(f"{label}: {read:,} rows read, {total:,} counted")
    return [dict(zip(columns, row)) for row in seen]


def single_gene_genotypes(rows):
    """genotype_id -> its row, for genotypes that carry exactly one gene."""
    genes, detail = defaultdict(set), {}
    for row in rows:
        genes[row["genotype_id"]].add(row["gene_mgi_id"])
        detail[row["genotype_id"]] = row
    return {genotype: detail[genotype] for genotype, ids in genes.items() if len(ids) == 1}


def kept(notes, genotypes):
    for note in notes:
        genotype = genotypes.get(note["genotype_id"])
        if genotype and note["note_type"] in KEPT_TYPES and note["description"].strip():
            yield {**genotype, **note}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=TABLES / "mgi_notes.tsv.gz")
    args = parser.parse_args()
    state = reading(args.raw)
    genotypes = single_gene_genotypes(pages(args.raw, "genotypes", GENOTYPE_QUERY, GENOTYPE_COLUMNS, state["genotypes"]))
    notes = pages(args.raw, "notes", NOTES_QUERY, NOTES_COLUMNS, state["notes"])
    write_table(args.out, HEADER.format(**state), COLUMNS, kept(notes, genotypes))


if __name__ == "__main__":
    main()
