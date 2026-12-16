"""Read IMSR again and rewrite the three tables of the mice a card can name.

IMSR (https://www.findmice.org) lists the strains of the public repositories. The strain reports of all repositories are
downloaded, reduced to the genes of the cards, and sorted into the kinds of mouse a design may rest on.

  * `imsr_alleles.tsv` names the kinds of mouse per gene (null, conditional, overexpression, point), counting only strains held
    as live mice, sperm, embryos or ovaries.
  * `imsr_strains.tsv` names at most three strains per gene and kind, live mice first and then the repositories in
    alphabetical order, with `total` the number of strains of that kind.
  * `imsr_strain_details.tsv` holds every strain of the knockout, conditional and point kinds whatever state it is held in,
    and of the extra-copy kind only those `imsr_strains.tsv` names.

The kind of an allele is read from MGI where the row carries an MGI allele accession, or where the allele symbol written in
the strain name (or the transgene inside it) is an MGI symbol; otherwise from the strain name (flox for conditional, the
gene as a whole part inside Tg(...) for extra copies). A row MGI does not record is kept only when the strain is orderable.
A transgene counts as extra copies of a gene only when MGI, asked through MouseMine, says that it expresses that gene in
its ordinary form and without a driver line: in Tg(Col2a1-Npr2*B1)2Gar the gene named first is only the promoter. For
the transgenes MGI does not record, frozen/transgene_expressed.tsv is used; one that is in neither is left out.

The rules are those of TSUGIITO-experiments 20261206-01, 20261208-04 and 20261209-01, unchanged.

Inputs : the card indexes of --web; MGI_PhenotypicAllele.rpt (manifest key mgi_phenotypic_allele) under --data-root;
         IMSR and MouseMine, whose answers are kept in --raw and not asked for again
Outputs: imsr_alleles.tsv, imsr_strains.tsv and imsr_strain_details.tsv in --out
No randomness.

python pipeline/refresh/imsr.py --data-root DATA --web WEB --raw RAW/imsr [--out src/tsugiito/data]
"""
import argparse
import csv
import datetime
import gzip
import json
import re
import time
import urllib.parse
from collections import defaultdict
from pathlib import Path

from common import FROZEN, TABLES, ask, card_genes, rows_of, write_table
from inputs import input_path

REPORT = "https://www.findmice.org/report.txt?repositories={}&results={}"
# rows per repository read on 2026-12-06; twice as many are asked for, and a full answer is asked for again with more
REPOSITORIES = {
    "APB": 2288, "CARD": 2279, "CHROMus": 8, "CMMR": 1199, "CRL": 56, "CWR": 10,
    "CYA": 14180, "Cmsu": 384, "EMMA": 9766, "ENV": 60, "GENO": 19, "GPT": 23299,
    "HAR": 3218, "JAX": 13731, "JCL": 45, "KMPC": 568, "MMRRC": 69785, "NIG": 142,
    "ORNL": 906, "RBRC": 6673, "RJ": 33, "RMRC-NLAC": 351, "SMOC": 17515, "TAC": 2725,
    "TIGM": 142543, "UNC": 75, "VCMR": 83,
}
MOUSEMINE = "https://www.mousemine.org/mousemine/service/query/results"
BATCH = 60  # transgenes per MouseMine query
VIEW = ("Allele.primaryIdentifier Allele.symbol Allele.alleleType Allele.molecularNote "
        "Allele.expresses.feature.symbol Allele.expresses.feature.organism.name "
        "Allele.drivenBy.feature.symbol Allele.alleleAttributes.name")
KINDS_OF_MOUSE = ("null", "conditional", "overexpression", "point")
DETAIL_KINDS = ("null", "conditional", "point")
NAMED = 3  # strains named on a card for one kind of mouse
MANUAL = FROZEN / "transgene_expressed.tsv"

ALLELES_HEADER = (
    "# Kinds of mutant mouse that IMSR (https://www.findmice.org) lists for each gene of the cards, read on {read}. Only "
    "strains held as live mice, sperm, embryos or ovaries are counted; an archived strain is not. The kind comes from the "
    "allele attributes in MGI_PhenotypicAllele.rpt where MGI records the allele, and otherwise from the strain name (flox "
    "for conditional, the gene as a whole part inside Tg(...) for extra copies). Reporter, recombinase, gene trap and "
    "unclassified alleles are left out. Every gene of the cards has a row: an empty `kinds` means IMSR lists nothing a "
    "design can use. Built by pipeline/refresh/imsr.py.")
STRAINS_HEADER = (
    f"# Strains that IMSR (https://www.findmice.org) listed for the genes of the cards, read on {{read}}, at most {NAMED} per "
    "gene and kind of mouse. `total` is how many strains of that kind the snapshot holds, so a card can say how many are "
    "not named. Strains held as live mice come first, then the repositories in alphabetical order; `states` lists every "
    "state the repository reports for that strain, and an archived strain is not counted. `url` is the page of that strain "
    "at its own repository. Built by pipeline/refresh/imsr.py.")
DETAILS_HEADER = (
    "# Every strain of the knockout, conditional, point-mutation and checked extra-copy kinds that IMSR listed for the genes "
    "of the cards, whatever state it is held in, read on {read}. tier: 1 live, 2 embryo or sperm, 3 ovaries or ES Cell, 4 "
    "archived, from the best state. allele_type is the MGI allele type where MGI records the allele; strain_name is the "
    "Strain/Stock column of IMSR; background is the part of the strain name before the first allele, 'mixed' for a STOCK "
    "name, empty where the name does not say. Built by pipeline/refresh/imsr.py.")

# An allele can carry several attributes; the first kind that matches decides how the card may use it.
KINDS = (
    ("recombinase", lambda t, a: "Recombinase" in a),
    ("overexpression", lambda t, a: t == "Transgenic" and "Inserted expressed sequence" in a),
    ("conditional", lambda t, a: "Conditional ready" in a),
    ("null", lambda t, a: "Null/knockout" in a),
    ("reporter", lambda t, a: "Reporter" in a),
    ("point", lambda t, a: t.startswith("Chemically induced") or t == "Spontaneous" or t == "Radiation induced"),
    ("gene trap", lambda t, a: t == "Gene trapped"),
)
TG = re.compile(r"Tg\([^)]*\)[0-9]*[A-Za-z]+")
# a strain is only called orderable in these states; "archived" is kept but does not count as orderable
ORDERABLE = {"live", "sperm", "embryo", "ovaries"}
# words that mark a transgene as a reporter or a recombinase rather than extra copies of the gene itself
NOT_EXPRESSED = {"lacz", "gfp", "egfp", "yfp", "cfp", "rfp", "mcherry", "tdtomato", "luc", "luciferase",
                 "cre", "creert2", "flpo", "flp", "dta", "dtr", "rtta", "tta"}


def kind_from_name(allele_symbol, strain, symbol):
    """Classify an allele that MGI does not record, from the vendor or repository name only."""
    text = f"{allele_symbol} {strain}".lower()
    if "flox" in text:
        return "conditional"
    transgene = transgene_of(strain, symbol)
    if transgene:
        parts = {part.lower() for part in re.split(r"[-/,;]", transgene[transgene.index("(") + 1:
                                                                       transgene.index(")")])}
        return "reporter" if parts & NOT_EXPRESSED else "overexpression"
    return "unclassified"


# MGI writes a changed sequence into the symbol: a star for a variant sequence, or an amino-acid substitution
# at the end of the part that names the gene (Trp53R172H, Trp53A135V). The substitution has to end the part, or
# a human symbol such as COL4A3 or SMN2 would be read as one.
SUBSTITUTION = re.compile(r"[A-Z]\d{1,4}[A-Z]$")
BLOCKING = {"Hypomorph": "MGI calls it a hypomorph",
            "Constitutively active": "MGI calls it constitutively active",
            "Humanized sequence": "it carries the human sequence",
            "Inducible": "MGI calls it inducible, so a driver line is needed"}

ALLELE_START = re.compile(r"-(?=\[?(?:[A-Za-z0-9][\w.\-]*<|Tg\(|Gt\(|Del\(|Dp\(|In\(|T\())")
TIERS = {"live": 1, "embryo": 2, "sperm": 2, "ovaries": 3, "ES Cell": 3, "archived": 4}


def background(name):
    """The genetic background a strain name states, or "" when it does not state one plainly."""
    name = name.strip()
    if not name:
        return ""
    if name.startswith("STOCK"):
        return "mixed"
    found = ALLELE_START.search(name)
    if not found or found.start() == 0:
        return ""
    prefix = name[:found.start()]
    return prefix if re.fullmatch(r"[A-Za-z0-9./;:()+\-]+", prefix) and "<" not in prefix else ""


def tier(states):
    """How readily a strain can be had, from the best state a repository holds it in (1 best, 5 unknown)."""
    return min((TIERS.get(state, 5) for state in states), default=5)


def symbols_of(alleles):
    """The allele symbols of a strain; GPT writes its code after the symbol (Irf4<em1Cflox>/Gpt), which belongs
    to the strain and is dropped."""
    return sorted({re.sub(r">/[A-Za-z]+$", ">", symbol) for symbol, _, _ in alleles})


def read_mgi_alleles(path):
    """Return the allele records of MGI by accession and by symbol: (symbol, gene symbol, type, attributes)."""
    by_id, by_symbol = {}, {}
    with path.open(encoding="utf-8", errors="replace", newline="") as handle:
        for row in csv.reader(handle, delimiter="\t"):
            if len(row) < 8 or not row[0].startswith("MGI:"):
                continue
            record = (row[1], row[7], row[3], set(filter(None, row[4].split("|"))))
            by_id[row[0]] = record
            by_symbol[row[1]] = record
    return by_id, by_symbol


def transgene_of(strain, symbol):
    """Return the transgene symbol in `strain` when `symbol` is one of the parts inside its brackets."""
    for candidate in TG.findall(strain):
        inside = candidate[candidate.index("(") + 1:candidate.index(")")]
        if symbol in re.split(r"[-/,;]", inside):
            return candidate
    return None


def kind_of(allele_type, attributes):
    for name, test in KINDS:
        if test(allele_type, attributes):
            return name
    return "other"


def download(raw):
    """One report per repository into `raw`, 2 s apart; a report already there is kept. Returns the day of the reading."""
    raw.mkdir(parents=True, exist_ok=True)
    day = raw / "downloaded_on.txt"
    for name, rows in REPOSITORIES.items():
        target = raw / f"{name}.tsv.gz"
        if target.exists():
            continue
        limit = max(1000, 2 * rows)
        while True:
            body = ask(REPORT.format(name, limit))
            time.sleep(2)
            lines = body.count(b"\n")
            # The service limits strains. Multiple allele and gene rows can describe one strain.
            if not body.startswith(b"Nomenclature\tStrain ID"):
                raise ValueError(f"Unexpected IMSR report header: {name}")
            strains = {row.split(b"\t", 2)[1] for row in body.splitlines()[1:] if b"\t" in row}
            if len(strains) < limit:
                break
            limit *= 4  # the repository has outgrown the limit
        if not body.startswith(b"Nomenclature") or lines < rows / 2:
            raise SystemExit(f"IMSR answered {lines:,} rows for {name}, {rows:,} on 2026-12-06: {body[:80]!r}")
        target.write_bytes(gzip.compress(body, mtime=0))
        print(f"{name}: {lines:,} rows", flush=True)
        day.write_text(datetime.date.today().isoformat() + "\n", encoding="utf-8")
    return day.read_text(encoding="utf-8").strip()


def read_reports(raw, genes, by_id, by_symbol):
    """({gene: {"symbol", "alleles"}}, {(gene, repository, strain): strain name}) of the reports, for the given genes."""
    found = defaultdict(lambda: {"states": set(), "url": "", "kind": "", "allele_type": "", "source": ""})
    names, kept, named, skipped = {}, 0, 0, 0
    for path in sorted(raw.glob("*.tsv.gz")):
        with gzip.open(path, "rt", encoding="utf-8", errors="replace", newline="") as handle:
            for row in csv.DictReader(handle, delimiter="\t"):
                gene_id = (row.get("Gene ID") or "").strip()
                symbol = genes.get(gene_id)
                if not symbol:
                    continue
                allele_id = (row.get("Allele ID") or "").strip()
                strain = (row.get("Strain/Stock") or "").strip()
                state = (row.get("State") or "").strip()
                strain_id, repository = (row.get("Strain ID") or "").strip(), row["Repository"].strip()
                if strain_id:
                    names.setdefault((gene_id, repository, strain_id), strain)
                record = by_id.get(allele_id) if allele_id else None
                if record is None:
                    written = re.search(rf"{re.escape(symbol)}<[^>]+>", strain)
                    if written:
                        record = by_symbol.get(written[0])
                if record is None:
                    transgene = transgene_of(strain, symbol)
                    if transgene:
                        record = by_symbol.get(transgene)
                if record is not None:
                    allele_symbol, allele_gene, allele_type, attributes = record
                    if allele_gene != symbol and not allele_symbol.startswith("Tg("):
                        record = None
                if record is not None:
                    kind, source = kind_of(allele_type, attributes), "mgi"
                    kept += 1
                else:
                    if state not in ORDERABLE:
                        skipped += 1
                        continue
                    allele_symbol = (row.get("Allele Symbol") or "").strip() or strain
                    allele_type = (row.get("Type") or "").strip()
                    kind, source = kind_from_name(allele_symbol, strain, symbol), "name"
                    named += 1
                entry = found[gene_id, allele_symbol, repository, strain_id]
                entry["states"].add(state)
                entry.update(url=(row.get("URL") or "").strip(), kind=kind, allele_type=allele_type, source=source)
    print(f"{kept:,} rows classified from MGI, {named:,} from the strain name, {skipped:,} left out "
          "(no MGI allele and not orderable)")
    snapshot = {gene: {"symbol": symbol, "alleles": []} for gene, symbol in genes.items()}
    for (gene_id, allele, repository, strain), entry in sorted(found.items()):
        states = sorted(state for state in entry["states"] if state)
        snapshot[gene_id]["alleles"].append({
            **entry, "allele": allele, "repository": repository, "strain": strain, "states": states,
            "orderable": bool(set(states) & ORDERABLE)})
    return snapshot, names


def ask_mousemine(accessions):
    """One MouseMine query. Outer joins keep an allele that has no expressed gene, no driver or no attribute."""
    values = "".join(f"<value>{accession}</value>" for accession in accessions)
    xml = (f'<query model="genomic" view="{VIEW}">'
           '<join path="Allele.expresses" style="OUTER"/>'
           '<join path="Allele.drivenBy" style="OUTER"/>'
           '<join path="Allele.alleleAttributes" style="OUTER"/>'
           f'<constraint path="Allele.primaryIdentifier" op="ONE OF">{values}</constraint></query>')
    return json.loads(ask(f"{MOUSEMINE}?{urllib.parse.urlencode({'query': xml, 'format': 'json'})}")).get("results", [])


def group(rows):
    """One record per allele: the genes it expresses (with their organism), its drivers, attributes and note."""
    alleles = {}
    for accession, symbol, allele_type, note, expressed, organism, driver, attribute in rows:
        record = alleles.setdefault(accession, {"allele": symbol, "type": allele_type, "note": note or "",
                                                "expresses": {}, "drivers": set(), "attributes": set()})
        if expressed:
            record["expresses"].setdefault(expressed, organism or "")
        if driver:
            record["drivers"].add(driver)
        if attribute:
            record["attributes"].add(attribute)
    return alleles


def transgene_components(snapshot, by_id, cache):
    """{allele symbol: what it expresses, its drivers and attributes} of the orderable transgenes MGI records."""
    accessions = {record[0]: accession for accession, record in by_id.items()}
    wanted = {accessions.get(allele["allele"]) for gene in snapshot.values() for allele in gene["alleles"]
              if allele["orderable"] and "Tg(" in allele["allele"]} - {None}
    rows = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
    todo = sorted(wanted - set(rows))
    for start in range(0, len(todo), BATCH):
        chunk = todo[start:start + BATCH]
        rows.update({accession: [] for accession in chunk})
        for row in ask_mousemine(chunk):
            rows[row[0]].append(row)
        cache.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        time.sleep(1)
    print(f"{len(wanted):,} transgenes known to MGI, {len(todo):,} asked for at MouseMine")
    return {record["allele"]: record
            for record in group(row for accession in sorted(wanted) for row in rows[accession]).values()}


def insert_of(symbol):
    """What stands inside Tg(...), where MGI names the regulatory element before the expressed sequence."""
    match = re.search(r"Tg\(([^)]*)\)", symbol)
    return match.group(1) if match else ""


def changed_sequence(symbol):
    """Whether the symbol itself says the expressed sequence is not the ordinary one."""
    insert = insert_of(symbol)
    if "*" in insert:
        return True
    return any(SUBSTITUTION.search(part) for part in re.split(r"[-,]", insert) if part)


def verdict(gene, allele, components, manual):
    """(kept, expressed gene, reason) for the claim that this allele gives extra copies of this gene."""
    record = components.get(allele)
    expressed = sorted(record["expresses"]) if record and record["expresses"] else []
    attributes = set(record["attributes"]) if record else set()
    source = "MGI expresses"

    if not expressed:
        row = manual.get(allele)
        if row is None:
            return False, "", "no record of what it expresses"
        source = "read from the symbol (temporary)"
        if not row["expressed_gene"]:
            return False, "", row["reason"]
        expressed = [row["expressed_gene"]]
        if row["wild_type"] == "no":
            return False, row["expressed_gene"], f"not the ordinary sequence: {row['reason']}"
        if row["needs_driver"] == "yes":
            return False, row["expressed_gene"], f"a driver line is needed: {row['reason']}"
        if row["expressed_species"] not in ("", "mouse"):
            return False, row["expressed_gene"], f"it expresses the {row['expressed_species']} gene"

    named = ", ".join(expressed)
    if gene.lower() not in {name.lower() for name in expressed}:
        return False, named, f"it expresses {named}, and the gene is named as the promoter or a tag"
    for attribute, reason in BLOCKING.items():
        if attribute in attributes:
            return False, named, reason
    if changed_sequence(allele):
        return False, named, "the symbol marks a changed sequence"
    return True, named, source


def order(allele):
    """Live mice first, then the repository in alphabetical order."""
    return ("live" not in allele["states"], allele["repository"], allele["strain"])


def tables(snapshot, names, components, manual):
    """The rows of the three tables."""
    allele_rows, strain_rows, detail_rows = [], [], []
    for mgi_id, gene in sorted(snapshot.items()):
        def usable(allele, kind):
            if not allele["orderable"] or allele["kind"] != kind:
                return False
            return kind != "overexpression" or verdict(gene["symbol"], allele["allele"], components, manual)[0]

        kinds, repositories, strains = [], set(), {}
        for allele in gene["alleles"]:
            if allele["kind"] in DETAIL_KINDS:
                entry = strains.setdefault((allele["kind"], allele["repository"], allele["strain"]),
                                           {"states": set(), "url": allele["url"], "alleles": set()})
                entry["states"].update(allele["states"])
                entry["alleles"].add((allele["allele"], allele["allele_type"], allele["source"]))
        for kind in KINDS_OF_MOUSE:
            alleles = sorted((allele for allele in gene["alleles"] if usable(allele, kind)), key=order)
            if not alleles:
                continue
            kinds.append(kind)
            repositories.update(allele["repository"] for allele in alleles)
            first = {}
            for allele in alleles:
                first.setdefault(allele["strain"], allele)
            for rank, allele in enumerate(list(first.values())[:NAMED], start=1):
                states = [state for state in allele["states"] if state in ORDERABLE]
                strain_rows.append([mgi_id, gene["symbol"], kind, rank, len(first), allele["strain"], "|".join(states),
                                    allele["repository"], allele["url"]])
                if kind == "overexpression":
                    entry = strains.setdefault((kind, allele["repository"], allele["strain"]),
                                               {"states": set(), "url": allele["url"], "alleles": set()})
                    entry["states"].update(states)
                    entry["alleles"].update(
                        (a["allele"], a["allele_type"], a["source"]) for a in gene["alleles"]
                        if (a["repository"], a["strain"]) == (allele["repository"], allele["strain"]))
        allele_rows.append([mgi_id, gene["symbol"], ",".join(kinds), ",".join(sorted(repositories))])
        for (kind, repository, strain), entry in strains.items():
            name = names.get((mgi_id, repository, strain), "")
            bg = background(name)
            symbols = symbols_of(entry["alleles"])
            if bg and bg != "mixed":
                symbols = [symbol.removeprefix(f"{bg}-") for symbol in symbols]
            types = sorted({kind_name for _, kind_name, source in entry["alleles"] if source == "mgi" and kind_name})
            detail_rows.append([mgi_id, kind, tier(entry["states"]), repository, strain,
                                "|".join(sorted(state for state in entry["states"] if state)), entry["url"], name, bg,
                                " / ".join(symbols), " / ".join(types)])
    detail_rows.sort(key=lambda row: row[:5])
    return allele_rows, strain_rows, detail_rows


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--web", type=Path, required=True)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=TABLES)
    args = parser.parse_args()
    read = download(args.raw)
    genes = card_genes(args.web)
    by_id, by_symbol = read_mgi_alleles(input_path(args.data_root, "mgi_phenotypic_allele"))
    snapshot, names = read_reports(args.raw, genes, by_id, by_symbol)
    components = transgene_components(snapshot, by_id, args.raw / "mousemine_transgenes.json")
    manual = {row["allele"]: row for row in rows_of(MANUAL)}
    allele_rows, strain_rows, detail_rows = tables(snapshot, names, components, manual)
    write_table(args.out / "imsr_alleles.tsv", ALLELES_HEADER.format(read=read),
                ["mgi_id", "symbol", "kinds", "repositories"], allele_rows)
    write_table(args.out / "imsr_strains.tsv", STRAINS_HEADER.format(read=read),
                ["mgi_id", "symbol", "kind", "rank", "total", "strain", "states", "repository", "url"], strain_rows)
    write_table(args.out / "imsr_strain_details.tsv", DETAILS_HEADER.format(read=read),
                ["mgi_id", "kind", "tier", "repository", "strain", "states", "url", "strain_name", "background",
                 "allele_symbol", "allele_type"], detail_rows)


if __name__ == "__main__":
    main()
