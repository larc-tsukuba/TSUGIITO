"""The IMPC supporting-data page behind each condition line of a card's IMPC finding.

Run after build.py. Inputs: docs/data/cards*_index.json and src/tsugiito/data/impc_dataset_ids.tsv.gz, the
datasets of the IMPC phenotype hits of every underexplored gene on the cards (read from the IMPC web API by
TSUGIITO-experiments 20261208-05; the date is in the file's header). Output: docs/data/impc_datasets/<number>.json,
one file per underexplored gene, {"<term>": {"<Zygosity>|<card life stage>": [[allele, IMPC life stage, dataset
id], ...]}}, fetched with a card of that gene. A gene none of whose card terms has a page gets an empty file, so
that opening its card asks for no file that is not there.

The supporting-data page (https://www.mousephenotype.org/data/supporting-data) needs the gene, the term, the
allele, the IMPC life stage, the zygosity and a dataset id; without the dataset id it answers 404. One page
lists every parameter of the same gene, term, allele, zygosity and life stage, whichever of their datasets it
is opened with, so one dataset is kept per (allele, IMPC life stage): the smallest id, for a stable choice.
A card life stage can hold several IMPC ones ("Embryo" holds E9.5 to E18.5), and a gene can have several
alleles, so a condition line can carry more than one page. No randomness.

python pipeline/impc_datasets.py --web docs/data
"""
import argparse
import csv
import gzip
import json
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
TABLE = HERE.parent / "src" / "tsugiito" / "data" / "impc_dataset_ids.tsv.gz"


def card_pairs(web):
    pairs = set()
    for path in sorted(Path(web).glob("cards*_index.json")):
        pairs.update((card["unknown_mgi"], card["mp_term_id"])
                     for card in json.loads(path.read_text(encoding="utf-8")))
    return pairs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, required=True)
    parser.add_argument("--table", type=Path, default=TABLE)
    args = parser.parse_args()
    wanted = card_pairs(args.web)
    chosen = defaultdict(dict)
    with gzip.open(args.table, "rt", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader((line for line in handle if not line.startswith("#")), delimiter="\t")
        for row in reader:
            pair = (row["mgi_id"], row["mp_term_id"])
            if pair not in wanted:
                continue
            line = f"{row['zygosity']}|{row['life_stage']}"
            page = (row["allele_accession_id"], row["impc_life_stage"])
            known = chosen[pair].setdefault(line, {})
            if page not in known or row["dataset_id"] < known[page]:
                known[page] = row["dataset_id"]
    by_gene = {gene: {} for gene, _ in wanted}
    for (gene, term), lines in sorted(chosen.items()):
        by_gene[gene][term] = {line: [[allele, stage, dataset] for (allele, stage), dataset in sorted(pages.items())]
                               for line, pages in sorted(lines.items())}
    out = args.web / "impc_datasets"
    out.mkdir(parents=True, exist_ok=True)
    for stale in out.glob("*.json"):
        stale.unlink()
    # the single file of the earlier layout would otherwise stay beside the new one
    (args.web / "impc_datasets.json").unlink(missing_ok=True)
    for gene, terms in sorted(by_gene.items()):
        (out / f"{gene.split(':')[-1]}.json").write_bytes((json.dumps(terms, separators=(",", ":")) + "\n")
                                                          .encode("utf-8"))
    print(f"{len(chosen):,} of {len(wanted):,} (gene, term) pairs of the cards have an IMPC supporting-data page "
          f"({len(chosen) / max(len(wanted), 1):.1%}); {len(by_gene):,} gene files under {out}")


if __name__ == "__main__":
    main()
