"""Watch whether the fixed evidence weights and display threshold still hold on the current databases.

The weights and the threshold (2.72) were set on 1,182 gene pairs with a reported double mutant and on comparison pairs, in which one
gene of the pair was replaced by another gene with as many papers. They do not change with an update, but the databases grow,
and more pairs of unrelated genes can reach the threshold. This script scores the same pairs with the evidence of a data root, by
the functions and the rule of the build (`hypothesis_builder.display_group`, protein-family evidence left out), and reports the
share that reaches the threshold.

Inputs : frozen/monitor_pairs.tsv.gz (MGI IDs of each pair, whether it is `reported` or a `comparison` pair, and in how many rows
         of TSUGIITO-experiments 20261203-03 it stands); the data root of the build
Output : --out, {"comparison": percent, "reported": percent, "evidence": {evidence type: percent of comparison pairs}, ...}
The rows are weighted as in the experiment: every reported pair was compared in both orientations with 50 pairs each. A pair with
a gene MGI has withdrawn counts as a pair without evidence. No randomness.

python pipeline/monitor.py --data-root DATA --out monitor.json
"""
import argparse
import json
from collections import Counter
from pathlib import Path

import pandas as pd

from build import config, markers_and_genes, relation_sources
from relations import find_relations, load_complexes, load_coexpression, load_physical, load_relations, load_string
from tables import FROZEN, pair_key
from tsugiito.hypothesis_builder import RELATION_ORDER, display_group

PAIRS = FROZEN / "monitor_pairs.tsv.gz"


def evidence_of(data_root, keys, markers, genes):
    """(the context of the build for the given symbol pairs, the references of the curated sources)."""
    def current(gene):  # the pairs carry current symbols, so a label stands for itself, as in the build
        return gene

    ctx = dict(limits=config("thresholds"), canonical={}, genes=genes, mp_names={}, aliases={}, curated={}, cells={})
    orth, _, scoring = load_relations(data_root, ctx, markers, current, ctx["limits"])
    physical, scoring["intact"] = load_physical(data_root, current, keys, orth)
    ctx["a8"] = dict(settings=config("network"), physical=physical, complexes=load_complexes(data_root, orth, current, keys),
                     string=load_string(data_root, keys, current), coexpress=load_coexpression(data_root, keys, current),
                     impc={}, hpo={})
    return ctx, scoring


def linking(key, ctx, scoring):
    """The linking evidence of a pair, as a card carries it."""
    kinds = dict.fromkeys(row["type"] for row in find_relations(*key, ctx) if row["type"] in RELATION_ORDER)
    return [{"type": kind, **relation_sources(kind, *key, ctx, scoring)} for kind in kinds]


def shares(pairs, found):
    """The result from the rows (kind, n, pair of symbols or None) and {pair: (shown, evidence types)}."""
    result, kinds = {}, Counter()
    for kind, group in pairs.groupby("kind"):
        total = int(group.n.sum())
        shown = sum(n for n, key in zip(group.n, group.key) if key in found and found[key][0])
        result[kind], result[f"{kind}_rows"] = round(100 * shown / total, 4), total
        if kind == "comparison":
            for n, key in zip(group.n, group.key):
                kinds.update({evidence: n for evidence in found.get(key, (False, ()))[1]})
            result["evidence"] = {evidence: round(100 * n / total, 4) for evidence, n in sorted(kinds.items())}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--pairs", type=Path, default=PAIRS)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    pairs = pd.read_csv(args.pairs, sep="\t", comment="#")
    markers, genes = markers_and_genes(args.data_root)
    symbols = [(markers.get(a), markers.get(b)) for a, b in zip(pairs.mgi_a, pairs.mgi_b)]
    pairs["key"] = [pair_key(*pair) if all(pair) else None for pair in symbols]
    keys = set(pairs.key.dropna())
    ctx, scoring = evidence_of(args.data_root, keys, markers, genes)
    found = {}
    for key in keys:
        items = linking(key, ctx, scoring)
        if items:
            found[key] = display_group({"linking_evidence": items}) == "cards", [item["type"] for item in items]
    result = shares(pairs, found) | {"pairs_with_a_withdrawn_gene": int(pairs.key.isna().sum())}
    args.out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
