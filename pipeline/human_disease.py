"""Build docs/data/disease.json from pinned Orphadata Science and MGI data.

Usage: python pipeline/human_disease.py [--fetch] [--check]
See human_disease.md for sources, selection rules and refresh instructions.
No scores, ranks, card exports or scientific inputs are modified.
"""

import argparse
import csv
import hashlib
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "2026-12-14"
ORPHA = "https://www.orphadata.com/data/xml/"
MGI = "https://www.informatics.jax.org/downloads/reports/"
INPUTS = {
    "en_product1.xml": (ORPHA, "ac15922c32b6cb61aad3a6a6e9087dcab51fbd337d41ffd4d59a914715c09174"),
    "en_product6.xml": (ORPHA, "0cc79a5415d59757ba15c559be18cb79bb620a3c08ff0f2773dd978eb7cecc87"),
    "HOM_MouseHumanSequence.rpt": (MGI, "6682da058a9459a6236a65dd0c99d1f7ac02fa04d1ea0f68f6b2875f6e34457b"),
}
CAUSAL = {
    "Disease-causing germline mutation(s) in",
    "Disease-causing germline mutation(s) (loss of function) in",
    "Disease-causing germline mutation(s) (gain of function) in",
    "Disease-causing somatic mutation(s) in",
}
SOURCE = (
    "Orphadata Science: Free access data from Orphanet. © INSERM 1999. "
    f"https://sciences.orphadata.com/ Data version {VERSION}. "
    "Filtered and joined to MGI (The Jackson Laboratory) human–mouse orthology "
    f"from the Alliance of Genome Resources, {VERSION}. CC BY 4.0 "
    "https://creativecommons.org/licenses/by/4.0/"
)


def check_inputs(cache, fetch):
    """Never overwrite a cached snapshot with a different release."""
    for name, (origin, expected) in INPUTS.items():
        path = cache / name
        if fetch and not path.exists():
            with urllib.request.urlopen(origin + name, timeout=180) as stream:
                data = stream.read()
        else:
            data = path.read_bytes()
        actual = hashlib.sha256(data).hexdigest()
        if actual != expected:
            raise ValueError(f"{path}: unexpected SHA-256 {actual}. Check release and terms before updating.")
        if not path.exists():
            cache.mkdir(exist_ok=True, parents=True)
            path.write_bytes(data)


def web_genes(web):
    """Index the mouse symbols already used by the site, including cardless findings."""
    symbols = {}

    def add(symbol, mgi):
        if not re.fullmatch(r"MGI:\d+", mgi) or symbols.setdefault(symbol, mgi) != mgi:
            raise ValueError(f"Missing or inconsistent MGI identifier for {symbol}: {mgi}")

    for name in ("findings", "findings_het", "findings_any"):
        table = json.loads((web / f"{name}.json").read_bytes())
        undecided = {tuple(pair) for pair in table["undecided"]}
        for gene, term, *_ in table["rows"]:
            symbol, mgi = table["genes"][gene]
            if (mgi, table["terms"][term][0]) not in undecided:
                add(symbol, mgi)
    for suffix in ("", "_any", "_het", "_mgi", "_mgi_het", "_wide", "_wide_het"):
        for row in json.loads((web / f"cards{suffix}_index.json").read_bytes()):
            if row.get("impc_recheck") != "undecided":
                add(row["known_gene"], row["known_mgi"])
                if symbols.get(row["unknown_gene"]) != row["unknown_mgi"]:
                    raise ValueError(f"Card without a searchable IMPC gene: {row['card_id']}")
    return symbols


def orthologs(rows, symbols):
    """Join MGI IDs to HGNC IDs only within an explicit class. Do not take transitive closure."""
    mice = defaultdict(set)
    humans = defaultdict(set)
    names = {}
    for row in rows:
        key = row["DB Class Key"]
        if row["NCBI Taxon ID"] == "10090":
            mice[key].add(row["Mouse MGI ID"])
        elif row["NCBI Taxon ID"] == "9606":
            hgnc = row["HGNC ID"]
            if not re.fullmatch(r"HGNC:\d+", hgnc) or names.setdefault(hgnc, row["Symbol"]) != row["Symbol"]:
                raise ValueError(f"Missing or inconsistent human gene identifier: {hgnc}")
            humans[key].add(hgnc)
    mapped = defaultdict(set)
    for key in mice.keys() & humans.keys():
        if len(mice[key]) > 1 and len(humans[key]) > 1:
            raise ValueError(f"Check pairwise links for many-to-many class {key}")
        for mgi in mice[key]:
            mapped[mgi].update(humans[key])
    return {
        symbol: [{"id": gene, "symbol": names[gene]} for gene in sorted(mapped[mgi])]
        for symbol, mgi in sorted(symbols.items())
    }


def disorders(path):
    root = ET.parse(path).getroot()
    if (root.get("date", "").split(" ")[0] != VERSION
            or root.findtext("Availability/Licence/ShortIdentifier") != "CC-BY-4.0"):
        raise ValueError(f"Check release and licence: {path}")
    entries = root.find("DisorderList")
    if entries is None or not len(entries) or len(entries) != int(entries.get("count")):
        raise ValueError(f"Invalid disorder list in {path}")
    return entries


def select_diseases(terms, records, mapped):
    """Retain active Orphanet disorders and subtypes with curated causal variants."""
    active = {
        term.findtext("OrphaCode"): term
        for term in terms if term.findtext("Active") == "true"
    }
    diseases = {}
    for record in records:
        code = record.findtext("OrphaCode")
        if (code not in active or record.findtext("DisorderGroup/Name") not in {"Disorder", "Subtype of disorder"}
                or record.findtext("DisorderType/Name") == "Biological anomaly"):
            continue
        url = f"https://www.orpha.net/en/disease/detail/{code}"
        refs = defaultdict(set)
        for assoc in record.findall("DisorderGeneAssociationList/DisorderGeneAssociation"):
            kind = assoc.findtext("Type/Name")
            if kind not in CAUSAL:
                continue
            for x in assoc.findall("Gene/GeneExternalReferenceSourceAssociationList/"
                                   "GeneExternalReferenceSourceAssociation"):
                if x.findtext("ExternalReferenceSource/Source") != "HGNC":
                    continue
                gene = "HGNC:" + x.findtext("Reference")
                if gene in mapped:
                    # Do not repair malformed references or turn nine-digit typos into PubMed links.
                    references = assoc.findtext("SourceOfValidation", "").split("_")
                    refs[gene, kind].update(
                        match[1] for part in references
                        if (match := re.fullmatch(r"([1-9][0-9]{0,7})\[PMID\]", part.strip()))
                    )
        if not refs:
            continue
        term = active[code]
        name = term.findtext("Name").strip()
        aliases = {x.text.strip() for x in term.findall("SynonymList/Synonym") if x.text}
        aliases.add(record.findtext("Name").strip())
        diseases[f"ORPHA:{code}"] = {
            "name": name,
            "aliases": sorted(aliases - {name, ""}),
            "url": url,
            "links": [
                {"id": gene, "type": kind, "assessment": kind, "priority": 1,
                 "url": url, "pmids": sorted(pmids, key=int)}
                for (gene, kind), pmids in sorted(refs.items())
            ],
        }
    return dict(sorted(diseases.items()))


def build(web, cache):
    symbols = web_genes(web)
    with (cache / "HOM_MouseHumanSequence.rpt").open(encoding="utf-8", newline="") as stream:
        genes = orthologs(csv.DictReader(stream, delimiter="\t"), symbols)
    mapped = {g["id"] for group in genes.values() for g in group}
    diseases = select_diseases(disorders(cache / "en_product1.xml"), disorders(cache / "en_product6.xml"), mapped)
    if not diseases:
        raise ValueError("No diseases mapped. Check source formats.")
    return {"version": VERSION, "source": SOURCE, "genes": genes, "diseases": diseases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, default=ROOT / "docs/data")
    parser.add_argument("--cache", type=Path, default=ROOT / ".cache/disease")
    parser.add_argument("--fetch", action="store_true", help="Download missing files, checking SHA-256 before saving")
    parser.add_argument("--check", action="store_true", help="Rebuild in memory and require identical output")
    args = parser.parse_args()
    check_inputs(args.cache, args.fetch)
    payload = build(args.web, args.cache)
    path = args.web / "disease.json"
    content = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    if args.check:
        if path.read_bytes() != content:
            sys.exit(f"Outdated {path}")
    else:
        path.write_bytes(content)
    print(f"{len(payload['genes'])} mouse genes, {len(payload['diseases'])} diseases, "
          f"{len(content)} bytes, SHA-256 {hashlib.sha256(content).hexdigest()}")


if __name__ == "__main__":
    main()
