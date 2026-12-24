"""Write the data of the MCP server: the cards of docs/data cut into small files, so that one question reads a few of them.

Output, written anew in mcp/data:
  release.json    version, IMPC release, the lists of cards, and the fields of the rows below
  terms.json      [MP ID, name, shown cards, untested cards] of every phenotype with a card
  gene/<symbol>   cards of a gene in both roles, its IMPC findings, mouse strains and MGI descriptions
  term/<number>   cards of a phenotype, in the order of the site
  card/<bucket>   full cards, 25 to a file
The rows come from pipeline/downloads.py, which also writes the table for upload, so both say the same. No randomness.

python mcp/build_data.py
"""
import json
import shutil
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "pipeline"))
import downloads  # noqa: E402

OUT = HERE / "data"
BUCKET = 25  # cards per file; src/server.js reads the same number from release.json
MOST_FILES = 20000  # files a Worker may hold on the free plan of Cloudflare
ROW = ["card_id", "list_number", "rank_in_list", "untested", "phenotype", "mp_id", "unknown_gene", "linked_known_gene",
       "evidence_score", "link_types"]


def write(name, content):
    path = OUT / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="")


def main():
    manifest = downloads.load("manifest.json")
    release = manifest.get("release") or manifest["built"]
    conditions, other, research = (downloads.load(f"{name}.json") for name in ("impc_conditions", "other_reports", "research_topics"))
    cards = downloads.shown_cards()
    symbols = {c[f"{role}_mgi"]: c[f"{role}_gene"] for c in cards for role in ("unknown", "known")}
    rows, crosses = downloads.card_tables(release, conditions, other, research)
    shutil.rmtree(OUT, ignore_errors=True)

    genes = defaultdict(lambda: {"unknown": [], "known": [], "findings": [], "strains": [], "descriptions": []})
    terms, buckets, crosses_of = defaultdict(list), defaultdict(dict), defaultdict(list)
    for cross in crosses:
        crosses_of[cross["card_id"]].append({"cross": cross["cross"], "possible_outcomes": cross["possible_outcomes"].split(" | ")})
    for row in rows:
        untested = row["shown_by_default"] == "no"
        score = round(float(row["evidence_score"]), 2)
        short = [row["card_id"], row["list_number"], row["rank_in_list"], int(untested), row["phenotype"], row["mp_id"],
                 row["unknown_gene"], row["linked_known_gene"], score, row["link_types"].split("; ")]
        genes[row["unknown_gene"]]["unknown"].append(short)
        genes[row["linked_known_gene"]]["known"].append(short)
        terms[row["mp_id"]].append(short)
        full = {key: value for key, value in row.items() if value != "" and key not in ("release", "shown_by_default", "linking_pmids")}
        full |= {"untested": untested, "evidence_score": score, "linking_evidence": row["linking_evidence"].split(" | "),
                 "link_types": short[-1], "crosses": crosses_of[row["card_id"]]}
        buckets[f"{row['card_id'][0]}{int(row['card_id'][1:]) // BUCKET}"][row["card_id"]] = full
    for finding in downloads.finding_table(release, cards, conditions, other, research):
        symbol = finding["gene"]
        genes[symbol]["mgi_id"] = finding["gene_mgi_id"]
        genes[symbol]["findings"].append({key: finding[key] for key in (
            "phenotype", "mp_id", "finding_in", "impc_conditions", "status_in_mgi", "cards", "gene_papers",
            "phenotype_similarity_to_gene_papers", "phenotype_research_topics", "mgi_reports", "other_mgi_reports") if finding[key] != ""})
    for mgi, symbol in symbols.items():
        genes[symbol]["mgi_id"] = mgi
    for strain in downloads.strain_table(symbols):
        genes[strain["gene"]]["strains"].append({key: strain[key] for key in (
            "kind_of_allele", "allele", "papers_linked_to_allele_in_mgi", "background", "held_as", "repository", "stock", "url")})
    for line in downloads.description_table(symbols):
        genes[line["gene"]]["descriptions"].append([line["phenotype"], line["pmid"], line["curator_description"]])

    files = {f"gene/g_{symbol.lower()}": {"gene": symbol, **entry} for symbol, entry in genes.items()}
    files |= {f"term/{mp.removeprefix('MP:')}": term for mp, term in terms.items()}
    files |= {f"card/{bucket}": held for bucket, held in buckets.items()}
    files["terms"] = sorted(([mp, term[0][4], sum(not c[3] for c in term), sum(c[3] for c in term)] for mp, term in terms.items()),
                            key=lambda term: term[1])
    files["release"] = {"release": release, "impc": manifest.get("impc", ""), "imsr_read": downloads.load("card_text.json")["imsr_read"],
                        "bucket": BUCKET, "row": ROW,
                        "lists": {n: f"{label}: {meaning}" for n, label, meaning in [*downloads.LISTS.values(), downloads.FAMILY_LIST]}}
    if len(files) > MOST_FILES:
        raise SystemExit(f"{len(files)} files are more than a Worker may hold; raise BUCKET")
    if len({name.lower() for name in files}) != len(files):
        raise SystemExit("two genes share a file name")
    for name, content in files.items():
        write(name, content)
    sizes = {path: path.stat().st_size for path in OUT.rglob("*.json")}
    largest = max(sizes, key=sizes.get)
    print(f"{release}: {len(rows)} cards, {len(genes)} genes, {len(terms)} phenotypes; {len(files)} files, "
          f"{sum(sizes.values()) / 1e6:.0f} MB, largest {largest.relative_to(OUT).as_posix()} {sizes[largest] / 1e3:.0f} KB")


if __name__ == "__main__":
    main()
