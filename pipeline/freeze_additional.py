"""Pin the allele mapping of TSUGIITO-experiments 20261214-06 and exact-ID IMSR records."""
import csv
import gzip
import sys
from pathlib import Path
from collections import defaultdict

HERE = Path(__file__).resolve().parent


def freeze(pilot, output):
    sys.path.insert(0, str(pilot))
    import analyze
    from prepare import RAW, IMSR
    genes = dict(analyze.read("genes.tsv"))
    _, _, chosen, _ = analyze.classify(genes)
    loci = {r[0]: r[6] for r in analyze.rows(RAW / "MGI_PhenotypicAllele.rpt")}
    with (output / "additional_alleles.tsv").open("w", encoding="utf8", newline="") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow("allele gene kind function symbol origin attributes source point locus".split())
        for aid, values in sorted(chosen.items()):
            writer.writerow([aid, *values, loci[aid]])
    stocks = defaultdict(set)
    files = sorted(IMSR.glob("*.tsv.gz"))
    assert len(files) == 27
    for path in files:
        with gzip.open(path, "rt", encoding="utf8", errors="replace") as f:
            for line in f:
                r = line.rstrip("\r\n").split("\t")
                if len(r) >= 14 and r[7] in chosen:
                    url = r[13] if r[13].startswith(("https://", "http://")) else ""
                    stocks[r[7], r[3], r[1], url].add(r[4])
    with (output / "additional_stocks.tsv").open("w", encoding="utf8", newline="") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow("allele repository stock state url".split())
        for (aid, repo, stock, url), states in sorted(stocks.items()):
            writer.writerow([aid, repo, stock, "|".join(sorted(states)), url])


if __name__ == "__main__":
    freeze(Path(sys.argv[1]).resolve(), HERE / "frozen")
