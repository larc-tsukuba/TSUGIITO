"""Build the optional direct-parent citation index for IMPC detail cards."""
import argparse
import hashlib
import json
from pathlib import Path

from inputs import input_path, manifest_rows
from phenotypes import (
    conditional_literature, hemizygous_literature, heterozygous_literature,
    load_literature, ontology,
)
from tables import HERE, obo


def parent_reports(pairs, terms, literature):
    result = {}
    for gene, term in sorted(pairs):
        for parent in sorted(set(terms[term]["is_a"])):
            # Look only at direct annotations. Propagation would import papers
            # on siblings (including changes in the opposite direction).
            sources = {
                label: sorted(references, key=int)
                for label, annotations in literature.items()
                if (references := annotations.get(gene, {}).get(parent))
            }
            if sources:
                result.setdefault(gene, {}).setdefault(term, []).append(
                    [parent, terms[parent]["name"][0], sources]
                )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="MGI snapshot used to build this site")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    web = HERE.parent / "docs/data"
    manifest = json.loads((web / "manifest.json").read_bytes())
    pairs = {(row["unknown_mgi"], row["mp_term_id"])
             for group in manifest["sets"] for row in json.loads((web / group["index"]).read_bytes())}
    for key in ("mgi_all_impc_em", "mgi_komp_allele", "mgi_eucomm_allele", "mgi_norcomm_allele",
                "mgi_genepheno", "mgi_phenogenomp", "mgi_phenotypic_allele", "mp_obo"):
        path = input_path(HERE.parent if key == "mp_obo" else args.data, key)
        with path.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != manifest_rows()[key]["sha256"]:
                raise ValueError(f"Snapshot mismatch for {key}")
    mp = input_path(HERE.parent, "mp_obo")
    aliases, *_ = ontology(mp)
    # Only the single-gene literature is needed. The marker lookup and
    # symbol conversion in load_literature are for double mutants.
    hom = load_literature(args.data, {}, aliases, str, HERE / "frozen")[0]
    data = parent_reports(pairs, obo(mp), {
        "Homozygote": hom,
        "Heterozygote": heterozygous_literature(args.data, aliases),
        "Hemizygote": hemizygous_literature(args.data, aliases),
        "Conditional knockout": conditional_literature(args.data, aliases),
    })
    target = web / "parent_reports.json"
    output = (json.dumps({"version": manifest["version"], "reports": data},
                         ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    if args.check:
        if target.read_bytes() != output:
            raise ValueError("Stale parent reports")
    else:
        target.write_bytes(output)
    print(f"{sum(map(len, data.values()))}/{len(pairs)} IMPC gene-term pairs with direct parent reports")


if __name__ == "__main__":
    main()
