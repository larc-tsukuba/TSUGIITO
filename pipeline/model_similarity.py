"""Generate a model-specific PhenoDigm index for the IMPC side of comparison rows."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
from urllib.request import urlopen

import pandas as pd

from inputs import input_path, manifest_rows
from phenotypes import adult, life_stage_table, ontology
from tables import HERE

SOURCE = ("https://www.ebi.ac.uk/mi/impc/solr/phenodigm/select?rows=150000"
          "&q=type:disease_model_summary%20AND%20model_source:IMPC%20AND%20disease_id:ORPHA*"
          "&wt=json&fl=marker_id,model_id,disease_id,disease_model_avg_norm,disease_model_max_norm")
STAGES = {"Early adult": "early", "Middle-aged adult": "middle", "Late adult": "late", "Embryo": "embryo"}
ZYGOSITY = {"homozygote": "hom", "heterozygote": "het", "hemizygote": "hem"}


def associations(base, extension):
    identifiers = defaultdict(set)
    for data in (base, extension):
        for disease, entry in data["diseases"].items():
            if disease.startswith("ORPHA:"):
                for link in entry["links"]:
                    identifiers[link["id"]].add(disease)
    return {gene: set().union(*(identifiers[g["id"]] for g in mapped))
            for gene, mapped in base["genes"].items()}


def model_scores(response):
    if len(response["docs"]) != response["numFound"] or not response["numFound"]:
        raise ValueError("Incomplete PhenoDigm response")
    records = defaultdict(dict)
    for row in response["docs"]:
        key = row["marker_id"], row["model_id"]
        disease = row["disease_id"]
        if not disease.startswith("ORPHA:"):
            raise ValueError("Unexpected disease ID")
        avg, best = row["disease_model_avg_norm"], row["disease_model_max_norm"]
        if not (0 <= avg <= 100 and 0 <= best <= 100):
            raise ValueError("Invalid PhenoDigm component")
        value = round((avg + best) / 2, 2)
        if records[key].setdefault(disease, value) != value:
            raise ValueError("Conflicting scores for one model and disease")
    return records


def measured_models(path, aliases):
    stages = life_stage_table()
    fields = ["marker_accession_id", "mp_term_id", "allele_accession_id", "zygosity",
              "pipeline_stable_id", "procedure_stable_id", "pipeline_name", "procedure_name", "resource_name"]
    for chunk in pd.read_csv(path, usecols=fields, dtype=str, keep_default_na=False, chunksize=100000):
        frame = chunk.loc[chunk.resource_name.eq("IMPC")].copy()
        frame["group"] = "other"
        for zygosity in ("homozygote", "heterozygote"):
            frame.loc[adult(frame, zygosity), "group"] = zygosity
        for gene, mp, allele, zyg, pipeline, procedure, group in frame[fields[:6]+["group"]].drop_duplicates().itertuples(index=False, name=None):
            stage = stages.get((pipeline, re.sub(r"_\d+$", "", procedure)))
            if stage in STAGES and zyg in ZYGOSITY:
                yield (gene, aliases.get(mp, mp), group), f"{allele}#{ZYGOSITY[zyg]}#{STAGES[stage]}"


def join_models(pairs, diseases, scores, measurements):
    matches = {}
    for key, model in measurements:
        if key not in pairs:
            continue
        gene, term, group = key
        for disease, value in scores.get((gene, model), {}).items():
            if disease in diseases.get(pairs[key], ()):
                row = matches.setdefault("|".join(key), {})
                row.setdefault(disease, {})[model] = value
    return matches


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("cache", type=Path, help="Local copy of the IMPC Solr response")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.fetch and not args.cache.exists():
        args.cache.write_bytes(urlopen(SOURCE, timeout=90).read())
    source = json.loads(args.cache.read_bytes())["response"]
    web = HERE.parent / "docs/data"

    def read(name):
        return json.loads((web / name).read_bytes())

    manifest = read("manifest.json")
    pairs = {(c["unknown_mgi"], c["mp_term_id"], "other" if c.get("known_rule") == "any"
              else c.get("unknown_zygosity", "homozygote")): c["unknown_gene"]
             for group in manifest["sets"] for c in read(group["index"])}
    aliases, *_ = ontology(input_path(HERE.parent, "mp_obo"))
    path = input_path(args.data, "impc_assertions")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != manifest_rows()["impc_assertions"]["sha256"]:
            raise ValueError("Unexpected IMPC assertions")
    results = join_models(pairs, associations(read("disease.json"), read("disease_extension.json")),
                          model_scores(source), measured_models(path, aliases))
    output = (json.dumps({"version": manifest["version"], "scores": results},
                         separators=(",", ":"), sort_keys=True) + "\n").encode()
    file = web / "model_similarity.json"
    if args.check:
        if file.read_bytes() != output:
            raise ValueError("Stale similarity index")
    else:
        file.write_bytes(output)
    print(f"{len(results)}/{len(pairs)} gene-term-model groups, {len(output)} bytes")


if __name__ == "__main__":
    main()
