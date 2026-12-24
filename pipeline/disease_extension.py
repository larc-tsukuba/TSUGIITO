"""Rebuild the clinical validity and association overlay without changing any mouse card."""
import argparse
from collections import defaultdict
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import urllib.request
import zipfile

from mondo_index import HUMAN, SOURCE, VERSION, load_mondo, fetch

ROOT = Path(__file__).resolve().parents[1]
INPUTS = {
    "clingen.csv": ("https://search.clinicalgenome.org/kb/gene-validity/download",
                    "ca27f67cb3b5bfbe27b9759d8717700422c72a4407a7f620ffcd4acc2d0a0235"),
    "hgnc.tsv": ("https://storage.googleapis.com/public-download-files/hgnc/tsv/tsv/hgnc_complete_set.txt",
                 "fc4222387a3a348f28f535ceb61155ac4924812ce980af51b7a36c9db09a2165"),
    "gwas.zip": ("https://ftp.ebi.ac.uk/pub/databases/gwas/releases/latest/"
                 "gwas-catalog-associations_ontology-annotated-full.zip",
                 "9b05ae5a97e4a6346ef7252a8822142d9fbb850fa45d9749a0977c9b948bc4ba"),
}
CODING = {"missense_variant", "stop_gained", "stop_lost", "start_lost",
          "frameshift_variant", "inframe_deletion", "inframe_insertion"}
VALIDITY = {"Definitive": 1, "Strong": 2, "Moderate": 3}


def checked(cache, download):
    for file, (url, checksum) in INPUTS.items():
        path = cache / file
        if not path.exists() and download:
            cache.mkdir(parents=True, exist_ok=True)
            temp = path.with_suffix(".part")
            with urllib.request.urlopen(url, timeout=180) as stream, temp.open("wb") as out:
                shutil.copyfileobj(stream, out, 2**20)
            if hashlib.sha256(temp.read_bytes()).hexdigest() != checksum:
                raise ValueError(f"New {file} release: review conditions and mapping before refresh")
            temp.replace(path)
        if hashlib.sha256(path.read_bytes()).hexdigest() != checksum:
            raise ValueError(f"Unexpected input: {file}")


def gene_ids(path):
    genes = defaultdict(list)
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if row["status"] == "Approved" and row["ensembl_gene_id"]:
                genes[row["ensembl_gene_id"]].append((row["symbol"], row["hgnc_id"]))
    return {k: v[0] for k,v in genes.items() if len(v) == 1}


def clinical(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(line for line in f if not line.startswith(
            ('"CLINGEN ', '"FILE CREATED:', '"WEBPAGE:', '"++++')))
        for row in rows:
            grade = row["CLASSIFICATION"]
            if grade not in VALIDITY:
                continue
            url = row["ONLINE REPORT"]
            if not url.startswith("https://search.clinicalgenome.org/"):
                raise ValueError(url)
            yield row["DISEASE ID (MONDO)"], dict(id=row["GENE ID (HGNC)"], source="ClinGen",
                assessment=grade, type=row["MOI"], date=row["CLASSIFICATION DATE"][:10],
                url=url, priority=VALIDITY[grade])


def association(row, genes, efo):
    if row["CONTEXT"] not in CODING or row["INTERGENIC"] != "0":
        return
    symbol, gene = genes.get(row["SNP_GENE_IDS"], (None, None))
    if not gene or not (symbol == row["REPORTED GENE(S)"] == row["MAPPED_GENE"]):
        return
    pmid, study, snp = row["PUBMEDID"], row["STUDY ACCESSION"], row["SNPS"]
    if not (re.fullmatch(r"[1-9]\d{0,7}", pmid) and re.fullmatch(r"GCST\d+", study)
            and re.fullmatch(r"rs\d+", snp) and 0 < float(row["P-VALUE"] or 0) < 5e-8):
        return
    match = re.fullmatch(r"https?://[^,\s]+/(MONDO|EFO)_(\d+)", row["MAPPED_TRAIT_URI"])
    if not match:
        return
    term = ":".join(match.groups())
    if term.startswith("EFO:"):
        term = efo.get(term)
    if term:
        return term, dict(id=gene, source="GWAS", type=row["CONTEXT"], assessment="Variant association",
                          priority=4, study=study, rs=snp, p=row["P-VALUE"], pmids=[pmid],
                          url="https://www.ebi.ac.uk/gwas/studies/" + study)


def associations(path, genes, efo):
    with zipfile.ZipFile(path) as z:
        name, = z.namelist()
        with z.open(name) as raw:
            f = io.TextIOWrapper(raw, encoding="utf-8-sig")
            columns = next(f).rstrip("\r\n").split("\t")
            idx = columns.index("CONTEXT")
            for line in f:
                fields = line.rstrip("\r\n").split("\t")
                if len(fields) != len(columns) or fields[idx] not in CODING:
                    continue
                result = association(dict(zip(columns, fields)), genes, efo)
                if result:
                    yield result


def build(base, cache, mondo):
    mapped = {gene["id"] for refs in base["genes"].values() for gene in refs}
    old = base["diseases"]
    efo = {ref:k for k,node in mondo.items() for ref in node["exact"] if ref.startswith("EFO:")}
    redirects = {k:ref for k,node in mondo.items() for ref in node["exact"] if ref in old}
    assert len(redirects) == len(set(redirects.values()))
    extra = {}
    seen = set()

    def ensure(mid):
        term = redirects.get(mid, mid)
        if term not in extra:
            node = mondo[mid]
            extra[term] = dict(mondo=mid, name=node["name"], aliases=node["aliases"],
                               url="https://monarchinitiative.org/disease/" + mid, links=[])
        return extra[term]

    for mid in redirects:
        ensure(mid)
    for records in (clinical(cache / "clingen.csv"),
                    associations(cache / "gwas.zip", gene_ids(cache / "hgnc.tsv"), efo)):
        for mid, record in records:
            if mid not in mondo or record["id"] not in mapped:
                continue
            key = (mid,json.dumps(record,sort_keys=True))
            if key not in seen:
                ensure(mid)["links"].append(record)
                seen.add(key)
    for item in extra.values():
        item["links"].sort(key=lambda x: (x["priority"],x["id"],x["url"]))
    return extra


def hierarchy(extra, mondo):
    """Propagate membership up is_a, never gene evidence. Retain multiple specialties."""
    members = defaultdict(set)
    for did, entry in extra.items():
        pending = [entry["mondo"]]
        while pending:
            key = pending.pop()
            if did not in members[key]:
                members[key].add(did)
                pending.extend(mondo[key]["parents"])
    headings = {"MONDO:7770006", "MONDO:7770007", "MONDO:7770008"}
    # Include direct children of human disease as well (e.g. acute disease).
    roots = {k for k in members if k not in headings and
             (headings | {HUMAN}).intersection(mondo[k]["parents"])}
    nodes = {}
    for key, ids in sorted(members.items()):
        if key in headings or key == HUMAN or (len(ids) < 2 and key not in roots):
            continue
        term = mondo[key]
        nodes[key] = dict(name=term["name"], aliases=term["aliases"], ids=sorted(ids), children=[])
    for key in nodes:
        for parent in mondo[key]["parents"]:
            if parent in nodes:
                nodes[parent]["children"].append(key)
    return dict(categories=sorted(roots), nodes=nodes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT/".cache/clinical")
    parser.add_argument("--web", type=Path, default=ROOT/"docs/data")
    parser.add_argument("--mondo", type=Path, default=ROOT/".cache/mondo/mondo.obo")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    checked(args.cache, args.fetch)
    if args.fetch:
        fetch(args.mondo)
    mondo = load_mondo(args.mondo)
    base = json.loads((args.web/"disease.json").read_text(encoding="utf-8"))
    extra = build(base, args.cache, mondo)
    payload = dict(baseVersion=base["version"], version=VERSION, diseases=extra,
                   tree=hierarchy(extra, mondo), source=SOURCE,
                   versions={"ClinGen":"2026-12-19", "GWAS":"2026-12-08", "HGNC":"2026-12-18"})
    content = (json.dumps(payload, ensure_ascii=False, separators=(",",":"), sort_keys=True)+"\n").encode()
    path = args.web/"disease_extension.json"
    if args.check:
        if path.read_bytes() != content:
            raise SystemExit("Rebuilt extension differs from the website")
    else:
        path.write_bytes(content)
    print("Disease IDs:",len(extra.keys() | base["diseases"].keys()),"bytes:",len(content),
          "sha256:",hashlib.sha256(content).hexdigest())


if __name__ == "__main__":
    main()
