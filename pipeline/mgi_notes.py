"""What the MGI curator wrote about each published phenotype a card names, one file per known gene.

Run after build.py. Inputs: docs/data/cards*_index.json with the card details beside them, and
src/tsugiito/data/mgi_notes.tsv.gz, the curator descriptions of single-gene genotypes read from MouseMine.
The MGI phenotype reports under --data-root name the alleles each paper used.
Output: docs/data/notes/<number>.json, one file per known gene of the cards, fetched by the page when a card
of that gene is opened. A gene with no description gets a file with no lines, so that opening its card asks
for no file that is not there.

An MP term says that a mouse had, say, an enlarged spleen; the curator's own line says the spleen was enlarged
three to five times by ten to fifteen weeks. The card's "Published phenotypes" section is the abstract term,
and these lines are what it looked like. Only the (term, paper) pairs a card shows are kept, so a gene's file
holds what its cards can display and nothing else.

`alleles` says which alleles of the gene each paper described with the phenotype, {allele: ["term|pubmed", ...]}, so that
a card can mark them among the strains IMSR lists (phenotypes.annotated_alleles). No randomness.

python pipeline/mgi_notes.py --data-root DATA --web docs/data
"""
import argparse
import csv
import gzip
import json
import re
from collections import defaultdict
from pathlib import Path

import phenotypes as ph

HERE = Path(__file__).resolve().parent
ONTOLOGY = HERE.parent / "src" / "tsugiito" / "data" / "mp.obo"
NOTE_TABLE = HERE.parent / "src" / "tsugiito" / "data" / "mgi_notes.tsv.gz"
SOURCE = "MGI (MouseMine release 1.8-2026-10, read 2026-12-08), CC BY 4.0"
PMID = re.compile(r"PMID (\d+)")
# how known_evidence separates one annotation from the next, the same split the page makes
SPLIT = re.compile(r";\s*(?=[^;]*\[PMID )|;\s*(?=[^[;]+$)")


def card_lines(web):
    """(known gene, term name, pubmed) of every published-phenotype line of every card set."""
    wanted = defaultdict(set)
    for index in sorted(Path(web).glob("cards*_index.json")):
        for card in json.loads(index.read_text(encoding="utf-8")):
            path = Path(web) / "details" / card["card_id"][:3] / f"{card['card_id']}.json"
            if not path.exists():
                continue
            detail = json.loads(path.read_text(encoding="utf-8"))
            text = "; ".join(entry["text"] for entry in detail.get("known_evidence", []))
            for segment in SPLIT.split(text):
                term = segment.split(". [PMID")[0].rstrip(". ").strip()
                if term:
                    wanted[card["known_mgi"]].update((term, pmid) for pmid in PMID.findall(segment))
    return wanted


def notes_of_genes(path, wanted):
    """gene -> {(term, pubmed): [(genotype, zygosity, background, genotype id, description), ...]}, card lines only."""
    found = defaultdict(lambda: defaultdict(list))
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader((line for line in handle if not line.startswith("#")), delimiter="\t")
        for row in reader:
            gene = row["gene_mgi_id"]
            key = (row["mp_term_name"], row["pubmed_id"])
            if key not in wanted.get(gene, ()):
                continue
            entry = (row["genotype_symbol"], row["zygosity"], row["background"], row["genotype_id"], row["description"])
            if entry not in found[gene][key]:
                found[gene][key].append(entry)
    return found


def alleles_of_lines(data_root, ontology, wanted):
    """gene -> {allele: ["term|pubmed", ...]}, card lines only."""
    aliases, names, *_ = ph.ontology(ontology)
    found = defaultdict(lambda: defaultdict(list))
    for (gene, term, pubmed), symbols in ph.annotated_alleles(data_root, aliases).items():
        key = (names.get(term, term), pubmed)
        if key in wanted.get(gene, ()):
            for symbol in symbols:
                found[gene][symbol].append("|".join(key))
    return {gene: {symbol: sorted(keys) for symbol, keys in sorted(alleles.items())} for gene, alleles in found.items()}


def gene_file(lines, alleles):
    """One gene's file: the genotypes it used, then each line's descriptions pointing into that list. A genotype
    is [symbol, zygosity, background, MGI genotype id]; the id opens the MGI genotype page the description is on."""
    genotypes, places, out = [], {}, {}
    for (term, pubmed), entries in sorted(lines.items()):
        written = []
        for symbol, zygosity, background, genotype_id, description in entries:
            genotype = (symbol, zygosity, background, genotype_id)
            if genotype not in places:
                places[genotype] = len(genotypes)
                genotypes.append(list(genotype))
            written.append([places[genotype], description])
        out[f"{term}|{pubmed}"] = written
    return {"source": SOURCE, "genotypes": genotypes, "lines": out, "alleles": alleles}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--web", type=Path, required=True)
    parser.add_argument("--ontology", type=Path, default=ONTOLOGY)
    parser.add_argument("--notes", type=Path, default=NOTE_TABLE)
    args = parser.parse_args()
    wanted = card_lines(args.web)
    found = notes_of_genes(args.notes, wanted)
    alleles = alleles_of_lines(args.data_root, args.ontology, wanted)
    out = args.web / "notes"
    out.mkdir(parents=True, exist_ok=True)
    for stale in out.glob("*.json"):
        stale.unlink()
    written = total = 0
    for gene, lines in found.items():
        path = out / f"{gene.split(':')[-1]}.json"
        path.write_bytes((json.dumps(gene_file(lines, alleles.get(gene, {})), ensure_ascii=False, separators=(",", ":")) + "\n")
                         .encode("utf-8"))
        written += 1
        total += sum(len(entries) for entries in lines.values())
    empty = 0
    for gene in sorted(set(wanted) - set(found)):
        path = out / f"{gene.split(':')[-1]}.json"
        path.write_bytes((json.dumps(gene_file({}, alleles.get(gene, {})), ensure_ascii=False, separators=(",", ":")) + "\n")
                         .encode("utf-8"))
        empty += 1
    asked = sum(len(pairs) for pairs in wanted.values())
    reached = sum(len(lines) for lines in found.values())
    print(f"{reached:,} of {asked:,} published-phenotype lines reach a curator description "
          f"({reached / max(asked, 1):.1%})")
    named = sum(len({key for keys in used.values() for key in keys}) for used in alleles.values())
    print(f"{named:,} of {asked:,} lines name the allele of the paper")
    print(f"{total:,} descriptions in {written:,} gene files under {out}, and {empty:,} files of genes with none")


if __name__ == "__main__":
    main()
