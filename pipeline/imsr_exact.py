"""Match measured and cited allele IDs to the monthly full IMSR repository reports."""
import argparse
import csv
import gzip
import json
import re
from collections import defaultdict
from pathlib import Path

from inputs import input_path
from tables import ONTOLOGY

MATERIAL = {"live", "sperm", "embryo", "ovaries"}


def measured(data, names):
    aliases = {}
    for block in ONTOLOGY.read_text(encoding="utf8").split("[Term]"):
        ids = re.findall(r"^id: (MP:\d+)", block, re.M)
        if ids:
            for alt in re.findall(r"^alt_id: (MP:\d+)", block, re.M):
                aliases[alt] = ids[0]
    calls, pending = defaultdict(set), defaultdict(set)
    with gzip.open(input_path(data, "impc_assertions"), "rt", encoding="utf8") as f:
        for r in csv.DictReader(f):
            if r["resource_name"] != "IMPC":
                continue
            other = (r["zygosity"] not in ("homozygote", "heterozygote")
                    or re.search(r"embry|late[ _-]*adult", r["pipeline_name"]+" "+r["procedure_name"], re.I)
                    or re.search(r"_(?:EV[LMOP]|GE[LMOP]|GP[LMOP]|EMA|EMB|EMO)_", r["procedure_stable_id"])
                    or re.search(r"\bE\d+(?:\.\d+)?\b", r["procedure_name"]))
            mp = r["mp_term_id"]
            key = (r["marker_accession_id"], aliases.get(mp, mp), "other" if other else r["zygosity"])
            aid = r["allele_accession_id"]
            if re.fullmatch(r"MGI:\d+", aid):
                calls[key].add(aid)
                names.setdefault(aid, r["allele_symbol"])
            elif aid.startswith("NOT-RELEASED"):
                pending[key].add(r["allele_symbol"])
    return calls, pending


def cited_alleles(detail, gene_notes):
    """Alleles the cited papers used, by the rule of citedAlleles and knownItems in docs/index.html."""
    if detail.get("source_alleles"):
        return {row["symbol"] for row in detail["source_alleles"] if row["pmids"]}
    lines = set()
    text = "; ".join(entry["text"] for entry in detail["known_evidence"])
    for segment in re.split(r";\s*(?=[^;]*\[PMID )|;\s*(?=[^\[;]+$)", text):
        term = re.sub(r"\.$", "", re.split(r"\.\s*\[PMID", segment)[0]).strip()
        lines |= {f"{term}|{pmid}" for pmid in re.findall(r"PMID (\d+)", segment)}
    return {allele for allele, keys in gene_notes.get("alleles", {}).items() if lines & set(keys)}


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def identify(data, web):
    alleles, names, loci = defaultdict(set), {}, {}
    with input_path(data, "mgi_phenotypic_allele").open(encoding="utf8") as stream:
        for line in stream:
            row = line.rstrip("\r\n").split("\t")
            if row[0].startswith("MGI:"):
                alleles[row[1]].add(row[0])
                names[row[0]], loci[row[0]] = row[1], row[6]
    calls, pending = measured(data, names)
    shards, notes = defaultdict(dict), {}
    for entry in load(web / "manifest.json")["sets"]:
        for card in load(web / entry["index"]):
            if card.get("impc_recheck") == "undecided":
                continue
            cid, gene = card["card_id"], card["known_mgi"]
            detail = load(web / "details" / cid[:3] / (cid + ".json"))
            group = "other" if entry["name"] == "cards_any" else card.get("unknown_zygosity", "homozygote")
            key = card["unknown_mgi"], card["mp_term_id"], group
            if detail.get("source_alleles"):
                ids = {x["allele"] for x in detail["source_alleles"] if x["pmids"]}
            else:
                if gene not in notes:
                    path = web / "notes" / (gene.split(":")[1] + ".json")
                    notes[gene] = load(path) if path.exists() else {}
                ids = set()
                for symbol in cited_alleles(detail, notes[gene]):
                    found = alleles[symbol]
                    if len(found) > 1:
                        found = {aid for aid in found if loci[aid] == gene}
                    if len(found) != 1:
                        raise ValueError(f"Ambiguous cited allele: {cid} {symbol}")
                    ids.update(found)
            if not ids or not (calls[key] or pending[key]):
                raise ValueError(f"Incomplete allele lookup: {cid}")
            shards[cid[:3]][cid] = [sorted(calls[key]), sorted(ids), sorted(pending[key])]
    return shards, names


def cre_overflow():
    """Only Cre alleles with additional stocks beyond the three in the default table."""
    path = Path(__file__).resolve().parents[1] / "src/tsugiito/data/imsr_cre_strains.tsv"
    with path.open(encoding="utf8") as stream:
        rows = csv.DictReader((line for line in stream if not line.startswith("#")), delimiter="\t")
        return {r["mgi_id"]: int(r["total"]) for r in rows if int(r["total"]) > 3}


def write_cre_more(web, totals, stocks):
    extra = {}
    for aid, total in totals.items():
        # Same grouping and order as refresh/imsr_cre.py.
        held = defaultdict(set)
        for (repo, number, _, url), states in stocks[aid].items():
            if forms := states & MATERIAL:
                held[repo, number, url].update(forms)
        ordered = sorted(held, key=lambda key: ("live" not in held[key], key[0], key[1]))
        if len(ordered) != total:
            raise ValueError(f"Inconsistent IMSR count for Cre line {aid}")
        extra[aid] = [[*key, sorted(held[key])] for key in ordered[3:]]
    dest = web / "imsr_more"
    dest.mkdir(exist_ok=True)
    (dest / "cre.json").write_bytes((json.dumps(extra, sort_keys=True, separators=(",", ":")) + "\n").encode())


def write(web, raw, shards, names):
    reports = sorted(raw.glob("*.tsv.gz"))
    if len(reports) != 27:
        raise ValueError("Expected all 27 IMSR reports")
    day = (raw / "downloaded_on.txt").read_text().strip()
    wanted = {a for cards in shards.values() for x, y, _ in cards.values() for a in x + y}
    totals = cre_overflow()
    stocks = defaultdict(lambda: defaultdict(set))
    for report in reports:
        with gzip.open(report, "rt", encoding="utf8", errors="replace") as stream:
            for line in stream:
                f = line.rstrip("\r\n").split("\t")
                if len(f) >= 14 and (f[7] in wanted or f[7] in totals):
                    url = f[13] if f[13].startswith(("https://", "http://")) else ""
                    stocks[f[7]][f[3], f[1], f[2], url].add(f[4])

    def order(item):
        key, states = item
        return "live" not in states, not bool(states & MATERIAL), key

    def records(a):
        return [names.get(a, a), [[*k, sorted(ss)] for k, ss in sorted(stocks[a].items(), key=order)]]

    if not wanted.intersection(stocks):
        raise ValueError("No IMSR allele matches in the reports")
    write_cre_more(web, totals, stocks)
    out = web / "imsr_exact"
    out.mkdir(exist_ok=True)
    version = load(web / "manifest.json")["version"]
    for prefix, cards in shards.items():
        ids = sorted({a for x, y, _ in cards.values() for a in x + y})
        obj = dict(date=day, version=version, cards=cards, alleles={a: records(a) for a in ids})
        (out / (prefix + ".json")).write_text(json.dumps(obj, separators=(",", ":")) + "\n", encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for key in ("--data-root", "--web", "--raw"):
        parser.add_argument(key, type=Path, required=True)
    args = parser.parse_args()
    write(args.web, args.raw, *identify(args.data_root, args.web))
