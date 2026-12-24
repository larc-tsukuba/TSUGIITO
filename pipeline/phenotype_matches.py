"""Build the optional row-match index and the on-demand human phenotype catalogue.

Use the audited 20261223-01-phenotype-coverage export (TSUGIITO-experiments
5d3fbda9, sources.py, hashes.json and cache/), with the same hp.obo.
Only direct disease annotations and explicit Mondo equivalents enter that
export. It excludes negations, absent observations and non-phenotype branches.
Neither ICD text mining nor inferred diagnostic criteria are used here.
"""
import argparse
import csv
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def normalize(name):
    # Keep type II diabetes mellitus from being treated as a symptom of type 2 diabetes mellitus.
    text = re.sub(r"\btype[ -]+(iii|ii|iv|i)\b",
                  lambda m: "type " + {"i": "1", "ii": "2", "iii": "3", "iv": "4"}[m[1]], name.casefold())
    return re.sub(r"[\W_]", "", text)


def synonyms(path):
    """Compare exact synonyms as well as preferred labels without changing HPO."""
    names = {}
    for block in path.read_text(encoding="utf-8").split("\n[Term]\n")[1:]:
        term = block.splitlines()[0][4:]
        names[term] = {normalize(s) for s in re.findall(r'^synonym: "([^"]+)" EXACT ', block, re.M)}
    return names


def collect(diseases, annotations, labels, aliases):
    terms = {}
    overlap = Counter()
    for disease, (name, _, _) in diseases.items():
        rows = {}
        record = annotations[disease]
        own = normalize(name)
        for bit, source in enumerate(("ha", "op", "dm")):
            for h in record[source]:
                if own == normalize(labels[h]) or own in aliases.get(h, ()):
                    continue
                rows[h] = rows.get(h, 0) | (1 << bit)
        for h in record["crit"]:
            if rows.get(h, 0) & 2:
                rows[h] |= 8
        curated = {h for h, flags in rows.items() if flags & 3}
        ai = {h for h, flags in rows.items() if flags & 4}
        if curated and ai:
            overlap["shared"] += 1
            overlap["agreement"] += bool(curated & ai)
            overlap["terms"] += len(ai)
            overlap["common"] += len(curated & ai)
        if rows:
            terms[disease] = rows
    if 2 * overlap["agreement"] <= overlap["shared"]:
        raise ValueError("Review supplemental source agreement before rebuilding")
    print("Source overlap after exclusions", dict(overlap))
    return terms


def hpo_parents(ontology):
    parents = {}
    for block in ontology.read_text(encoding="utf-8").split("\n[Term]\n")[1:]:
        term = block.splitlines()[0][4:]
        parents[term] = set(re.findall(r"^is_a: (HP:\d+)", block, re.M))
    return parents


def match_context(matches, links, labels, parents):
    names = {}
    paths = {}
    for mp, diseases in matches.items():
        exact, _ = links[mp]
        for direct, near in diseases.values():
            for h in direct + near:
                names[h] = labels[h]
            for h in near:
                for mapped in sorted(exact):
                    if h in parents.get(mapped, ()):
                        kind = "broader"
                    elif mapped in parents.get(h, ()):
                        kind = "narrower"
                    else:
                        continue
                    names[mapped] = labels[mapped]
                    paths.setdefault(mp, {})[h] = [kind, mapped]
                    break
                else:
                    # The other accepted near links are curated MGI broad/narrow mappings.
                    paths.setdefault(mp, {})[h] = ["mapped"]
    return {"names": names, "paths": paths}


# Pin the intermediate inputs too. The source hashes alone cannot detect a
# stale export generated with different annotation or mapping rules.
CACHE_SHA256 = {
    "catalog": "07a31f6a129b02b30d8a10b42a6bd4f1fa439f7ad53dc957f39e17b27db8e0c3",
    "default": "e7373be3721cf4f7f3af656467dba86344fc60376fe03a9b478a16588142f0a6",
    "links": "b9f5115c97bbf831afdecce3535d6d2c39518289d0f273ea51440606d658b8bf",
    "hp": "bbf6e0833be1ac89a5bd739bcd8c388bb4d5b2a7bf618fd1e985f5f05319bacc",
    "annotations": "4adde7198eec1bd2323f555db3bf7dc8467c24ea3216aed3a7428c50b378893d",
    "diseases": "a51f64f1df394802f02b4faf3394449be3034b66b30a49437d76de91ba7b76b9",
}


# The card catalogue omits recorded findings. Pin the full IMPC inputs separately.
FINDING_HASHES = {
    "findings": "df43c994c584dba615782768cb6589580596d1b1eb91bedc904561716feeffff",
    "findings_het": "ed55e5d7a4f73c86d13f99a584a4bfb4e42f63b298805d02b959942464848849",
    "findings_any": "587edeebb666402653ba81348cf35f562ffe7d719eb37e63e03a2cff22d8de00",
    "other_reports": "3cb3a4ada7dc2175d39ac0b8b24a196f6bc25ea8d877a2c00f69c9175de2d62d",
}


def annotation_counts(terms, parents):
    """Count each curated disease once per HPO term, including descendants."""
    counts = Counter()
    total = 0
    for rows in terms.values():
        pending = [h for h, flags in rows.items() if flags & 3]
        if not pending:
            continue
        total += 1
        seen = set()
        while pending:
            h = pending.pop()
            if h not in seen:
                seen.add(h)
                pending.extend(parents.get(h, ()))
        counts.update(seen)
    return total, counts


def citations(mp, reports, others):
    # "same" is the pipeline's same-direction set, including more specific MP terms.
    groups = {}
    for model, report in [("", reports), *sorted(others.items())]:
        for term, name, pmids in report.get("same", []):
            if pmids:
                groups.setdefault((model, term, name), set()).update(pmids)
    return [{"model": model, "term": term, "name": name, "pmids": sorted(ids, key=int)}
            for (model, term, name), ids in sorted(groups.items(), key=lambda row: (
                bool(row[0][0]), row[0][1] != mp, row[0]))]


def gene_profiles(data, cards, links, terms, parents):
    """Additional direct matches are context only and never enter the row ranking."""
    for name, digest in FINDING_HASHES.items():
        if sha256((data / (name + ".json")).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Review the IMPC input for {name}")
    total, counts = annotation_counts(terms, parents)
    diseases = {}
    for path in sorted(data.glob("cards*index.json")):
        for row in read(path):
            card = cards[row["card_id"]]
            if card[6] != "hidden" and card[4]:
                diseases.setdefault(row["unknown_mgi"], set()).update(card[4])
    other = read(data / "other_reports.json")
    profiles = {}
    for source in ("findings", "findings_het", "findings_any"):
        findings = read(data / (source + ".json"))
        excluded = set(map(tuple, findings["undecided"]))
        for i, j, _, _, *report in findings["rows"]:
            gene = findings["genes"][i][1]
            mp, name = findings["terms"][j][:2]
            if gene not in diseases or mp not in links or (gene, mp) in excluded:
                continue
            for disease in diseases[gene]:
                annotations = terms.get(disease, {})
                hits = {h: counts[h] for h in links[mp][0] if annotations.get(h, 0) & 3
                        and 100 * counts[h] <= total}
                if not hits:
                    continue
                rows = profiles.setdefault(gene, {}).setdefault(disease, {})
                entry = rows.setdefault(mp, {"mp": mp, "name": name, "hits": hits,
                                             "extra": source == "findings_any", "papers": []})
                refs = citations(mp, report[0] if report else {}, other.get(gene, {}).get(mp, {}))
                for ref in refs:
                    if ref not in entry["papers"]:
                        entry["papers"].append(ref)
    for group in profiles.values():
        for disease, rows in group.items():
            group[disease] = sorted(rows.values(), key=lambda r: (
                not any(terms[disease][h] & 8 for h in r["hits"]), min(r["hits"].values()), r["mp"]))
    return {"profiles": profiles, "annotatedDiseases": total}


def disease_pages(diseases, terms, hpoa):
    """HPO disease pages use native ORPHA annotations, not merged Mondo equivalents."""
    native = set()
    with hpoa.open(encoding="utf8") as handle:
        for row in csv.DictReader((line for line in handle if not line.startswith("#")), delimiter="\t"):
            key = row["database_id"].replace("ORPHANET:", "ORPHA:")
            if (key.startswith("ORPHA:") and row["qualifier"] != "NOT"
                    and terms.get(key, {}).get(row["hpo_id"], 0) & 1):
                native.add(key)
    # Only reviewed equivalents from the audited catalogue are eligible for a redirect.
    return {key: key if key in native else mondo
            for key, (_, mondo, _) in diseases.items() if key in native or mondo}


def build(audit, ontology, data):
    hashes = read(audit / "hashes.json")
    hpoa = ontology.with_name("phenotype.hpoa")
    inputs = [ontology, hpoa, data / "manifest.json", data / "disease.json",
              data / "disease_extension.json", *data.glob("cards*index.json")]
    for source in inputs:
        if sha256(source.read_bytes()).hexdigest() != hashes[source.name]:
            raise ValueError(f"Rebuild the audited input for {source.name}")
    cache = audit / "cache"
    for key, expected in CACHE_SHA256.items():
        if sha256((cache / (key + ".json")).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Unexpected audited cache file: {key}.json")
    labels = read(cache / "hp.json")
    diseases = read(cache / "diseases.json")
    terms = collect(diseases, read(cache / "annotations.json"), labels, synonyms(ontology))
    links = {m: tuple(map(set, pair)) for m, pair in read(cache / "links.json").items() if any(pair)}
    cards = read(cache / "catalog.json")
    # Compare the row phenotype to each disease on either side of a card.
    # The browser keeps gene attribution separate when ranking and displaying hits.
    matches = {}
    mapped = set()
    for _, mp, _, _, left, right, _ in cards.values():
        if mp not in links:
            continue
        mapped.add(mp)
        exact, related = links[mp]
        for disease in set(left).union(right):
            available = terms.get(disease, {}).keys()
            direct = exact & available
            near = related & available
            if direct or near:
                matches.setdefault(mp, {})[disease] = [sorted(direct), sorted(near)]
    counts = Counter()
    for disease, group in read(cache / "default.json").items():
        for _, ids, _ in group:
            card = cards[ids[0]]
            mp = card[1]
            if disease not in card[4]:
                continue
            hit = matches.get(mp, {}).get(disease)
            if hit:
                counts["exact" if hit[0] else "related"] += 1
            elif disease not in terms:
                counts["no annotations"] += 1
            elif mp not in mapped:
                counts["no mapping"] += 1
            else:
                counts["no overlap"] += 1
    flags = {}
    for rows in matches.values():
        for disease, (direct, near) in rows.items():
            for h in direct + near:
                flags.setdefault(disease, {})[h] = terms[disease][h]
    parents = hpo_parents(ontology)
    index = {**match_context(matches, links, labels, parents),
             **gene_profiles(data, cards, links, terms, parents),
             "diseasePages": disease_pages(diseases, terms, hpoa),
             "flags": flags, "schema": 2,
             "matches": matches, "mapped": sorted(mapped),
             "counts": {key: len(value) for key, value in terms.items()}}
    # The inline gene profiles can include observations without a card.
    for group in index["profiles"].values():
        for disease, rows in group.items():
            for row in rows:
                for h in row["hits"]:
                    index["names"][h] = labels[h]
                    flags.setdefault(disease, {})[h] = terms[disease][h]
    # Include terms on the mapping path even if no disease annotates them directly.
    used = set(index["names"]).union(*terms.values())
    details = {"terms": terms, "labels": {h: labels[h] for h in used}}
    version = read(data / "manifest.json")["version"]
    for name, payload in [("phenotype_matches", index), ("human_phenotypes", details)]:
        path = data / (name + ".json")
        path.write_text(json.dumps({"version": version, "data": payload}, sort_keys=True,
                                   ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
        print(name, path.stat().st_size, "bytes")
    print("Covered diseases", len(terms), "/", len(diseases), "Default rows", dict(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path)
    parser.add_argument("ontology", type=Path)
    args = parser.parse_args()
    build(args.audit, args.ontology, Path(__file__).resolve().parents[1] / "docs/data")
