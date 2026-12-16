"""The strains IMSR held for every gene it was read for, with what a reader needs to choose one, for the page.

Run after build.py and mgi_notes.py. Inputs: src/tsugiito/data/imsr_alleles.tsv (the genes IMSR was read for) and
imsr_strain_details.tsv (every strain of the kinds a card lists, whatever state it is held in, with how readily
it can be had, its name, genetic background, allele symbol and allele type); the MGI database dump under --data-root,
which links papers to alleles; MGI_PhenotypicAllele.rpt for transgene synonyms; and docs/data/notes, which names the alleles the papers of the cards used. Output:
docs/data/imsr/<number>.json, one small file per gene IMSR was read for, fetched with a card of that gene. One
file per gene rather than one for all: a card needs two genes, and the whole table (6.4 MB for the 8,185 genes
of 2026-12-09) held up the first card a reader opened.

Within a kind the strains that can be had most readily come first: live mice, then embryos or sperm (mice must
be recovered), then ovaries or ES cells (recovery needs a special technique), then archived strains (ask the
repository). A gene IMSR was read for but that had no strain of these kinds gets a file with no kinds, so the
page can tell it from a gene IMSR was never read for, which has no file.

Each strain carries the number of papers MGI links to its allele, with the MGI id of the allele. The count belongs to
the allele: every stock of one allele has the same one. Within a kind the strains of the alleles the papers of the
cards used come first, then those of the alleles of most papers; a strain of each of those alleles is kept beyond the
first three, so that a card can put it first. The remaining stocks and IMPC paper counts are in
imsr_more/<last two digits of gene ID>.json. No randomness.

python pipeline/imsr_strains.py --data-root DATA --web docs/data
"""
import argparse
import csv
import json
import mmap
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))

from inputs import input_path  # noqa: E402
from phenotypes import allele_papers, dump_rows  # noqa: E402
from tsugiito.hypothesis_builder import ALLELE_TABLE, STRAIN_TABLE, strain_snapshot_date  # noqa: E402


DETAIL_TABLE = STRAIN_TABLE.with_name("imsr_strain_details.tsv")
# the order the kinds are listed in on a card: the mice a cross starts from first
KINDS = ("null", "conditional", "point", "overexpression")
# strains shown per gene and kind; the rest expand within the card
SHOWN = 3


def rows(path):
    with open(path, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader((line for line in handle if not line.startswith("#")), delimiter="\t"))


def resolve_transgenes(details, report, papers):
    """Resolve exact IMSR Tg synonyms only when the report and MGI archive agree on a single ID.

    Keep the repository's strain name and stock unchanged. Never guess from an insertion number,
    gene name or partial match, and never replace a primary symbol with a synonym.
    """
    wanted = {symbol for r in details for symbol in r["allele_symbol"].split(" / ")
              if symbol.startswith("Tg(") and symbol not in papers}
    if not wanted:
        return details
    matches = {}
    with report.open(encoding="utf-8", newline="") as stream:
        for row in csv.reader(stream, delimiter="\t"):
            if len(row) < 12:
                continue
            for alias in row[11].split("|"):
                if alias in wanted:
                    matches.setdefault(alias, set()).add((row[0], row[1]))
    canonical = {}
    for alias, candidates in matches.items():
        if len(candidates) != 1:
            continue
        accession, symbol = next(iter(candidates))
        if symbol.startswith("Tg(") and symbol in papers and papers[symbol][0] == accession:
            canonical[alias] = symbol
    resolved = []
    for row in details:
        original = row["allele_symbol"]
        name = " / ".join(canonical.get(s, s) for s in original.split(" / "))
        resolved.append(dict(row, allele_symbol=name) if name != original else row)
    return resolved


def papers_of(symbols, papers):
    """Return a paper count and allele ID, with optional per-symbol IDs for a compound Tg stock.

    A compound stock has no single allele or publication count. Keep both legacy fields empty
    and align the extra IDs with the exact separator used by refresh/imsr.py.
    """
    parts = symbols.split(" / ")
    if len(parts) > 1 and any(s.startswith("Tg(") for s in parts):
        ids = [papers[s][0] if s in papers else "" for s in parts]
        if any(ids):
            return [None, "", ids]
    number = papers.get(symbols)
    return [number[1], number[0]] if number else [None, ""]


def table(alleles, details, papers, used, shown=SHOWN, remaining=None):
    """{gene: {kind: {"total": n, "strains": [[repository, strain, url, states, name, background, allele, type,
    number of papers, MGI allele id]]}}}

    The strains of a kind are ordered by what decides the choice: an allele the papers of the gene's cards used
    (`used`, {gene: those alleles}) first, then the allele of most papers in MGI, and last by how readily the strain
    can be had, which is the order of the detail table (live, then embryo or sperm, then ovaries or ES Cell, then
    archived). The first `shown` are kept, and a strain of every allele that stands before them; `total` counts them
    all. A card shows the same order, and marks the alleles of the papers it cites itself."""
    genes = {row["mgi_id"]: {} for row in alleles}
    for row in details:
        kind = genes.setdefault(row["mgi_id"], {}).setdefault(row["kind"], {"total": 0, "strains": []})
        kind["total"] += 1
        kind["strains"].append([row["repository"], row["strain"], row["url"], row["states"].split("|"),
                                row["strain_name"], row["background"], row["allele_symbol"],
                                row["allele_type"], *papers_of(row["allele_symbol"], papers)])
    for gene, kinds in genes.items():
        for name, kind in kinds.items():
            all_rows = kind["strains"]
            kind["strains"] = chosen(all_rows, used.get(gene, ()), shown)
            if remaining is not None and len(all_rows) > len(kind["strains"]):
                kept = {id(row) for row in kind["strains"]}
                remaining.setdefault(gene, {})[name] = [row for row in all_rows if id(row) not in kept]
    return genes


def chosen(strains, used, shown):
    """The strains of one kind in the order a card lists them: `shown` of them, one per allele, and a strain of
    every allele the papers used that they would leave out. A strain whose allele the snapshot does not name
    stands for itself."""
    def allele_of(position, strain):
        return strain[6] or f"#{position}"

    order = {}
    for position, strain in enumerate(strains):
        # a strain whose allele MGI does not record has no number of papers, which is not none
        order.setdefault(allele_of(position, strain), (strain[6] not in used, -(strain[8] or 0), position))
    first = {}
    for position, strain in enumerate(strains):
        first.setdefault(allele_of(position, strain), strain)
    ordered = sorted(first, key=lambda allele: order[allele])
    return [first[allele] for allele in ordered[:shown] + [a for a in ordered[shown:] if a in used]]


def cited_alleles(web):
    """{gene: alleles the papers of its cards used}, from the files of mgi_notes.py."""
    return {f"MGI:{path.stem}": set(json.loads(path.read_text(encoding="utf-8"))["alleles"])
            for path in (web / "notes").glob("*.json")}


def genotype_matches(archive_path):
    """MGI strain-genotype qualifiers for JAX stocks. Missing pairs have no inferred status."""
    with archive_path.open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as archive:
        db = {r[1]: r[0] for r in dump_rows(archive, "acc_logicaldb")}
        links = [(r[1], r[2], r[3]) for r in dump_rows(archive, "prb_strain_genotype")]
        terms = {r[0]: r[2].decode() for r in dump_rows(archive, "voc_term") if r[1] == b"32"}
        stocks, genotypes = {}, {}
        for r in dump_rows(archive, "acc_accession"):
            # MGI object types 10 and 12 are strains and genotypes respectively.
            if r[6] == b"10" and r[4] == db[b"JAX Registry"] and r[1].isdigit():
                stocks[r[5]] = "JAX:" + r[1].decode().zfill(6)
            elif r[6] == b"12" and r[4] == db[b"MGI"] and r[8] == b"1":
                genotypes[r[5]] = r[1].decode()
    matches = {}
    for strain, genotype, qualifier in links:
        if strain in stocks and genotype in genotypes and terms.get(qualifier) in ("Exact", "Not Exact"):
            matches.setdefault(stocks[strain], {})[genotypes[genotype]] = terms[qualifier]
    return matches


def write_more(web, remaining, papers, details, matches):
    """Use the same MGI snapshot for the contact table and the extra stock rows."""
    shards = {f"{i:02d}": {} for i in range(100)}
    for gene, kinds in remaining.items():
        shards[gene[-2:]][gene] = dict(kinds)
    for entry in rows(HERE / "frozen/impc_orders.tsv"):
        gene, aid = entry["gene"], entry["allele_id"]
        match = papers.get(entry["allele"])
        if aid and match and match[0] == aid:
            item = shards[gene[-2:]].setdefault(gene, {})
            item.setdefault("papers", {})[aid] = match[1]
    for row in details:
        gene, stock = row["mgi_id"], row["strain"]
        if row["repository"] == "JAX" and stock in matches:
            item = shards[gene[-2:]].setdefault(gene, {})
            item.setdefault("jax", {})[stock] = matches[stock]
    out = web / "imsr_more"
    out.mkdir(exist_ok=True)
    for key, data in shards.items():
        (out / f"{key}.json").write_bytes((json.dumps(data, ensure_ascii=False, separators=(",", ":"),
                                                      sort_keys=True) + "\n").encode("utf8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--web", type=Path, required=True)
    args = parser.parse_args()
    papers = allele_papers(input_path(args.data_root, "mgi_postgres_dump"))
    details = resolve_transgenes(rows(DETAIL_TABLE), input_path(args.data_root, "mgi_phenotypic_allele"), papers)
    remaining = {}
    genes = table(rows(ALLELE_TABLE), details, papers, cited_alleles(args.web), remaining=remaining)
    matches = genotype_matches(input_path(args.data_root, "mgi_postgres_dump"))
    write_more(args.web, remaining, papers, details, matches)
    out = args.web / "imsr"
    out.mkdir(parents=True, exist_ok=True)
    for stale in out.glob("*.json"):
        stale.unlink()
    # the single file of the earlier layout would otherwise stay beside the new one
    (args.web / "imsr_strains.json").unlink(missing_ok=True)
    size = 0
    for gene, kinds in genes.items():
        # the kinds in the order a card lists them
        ordered = {kind: kinds[kind] for kind in KINDS if kind in kinds}
        path = out / f"{gene.split(':')[-1]}.json"
        path.write_bytes((json.dumps(ordered, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
        size += path.stat().st_size
    listed = sum(len(k["strains"]) for g in genes.values() for k in g.values())
    empty = sum(1 for g in genes.values() if not g)
    print(f"{len(genes):,} genes read in IMSR on {strain_snapshot_date()}, {empty:,} with no strain of these "
          f"kinds; {listed:,} strains listed")
    print(f"{len(genes):,} files written under {out}, {size:,} bytes in all")


if __name__ == "__main__":
    main()
