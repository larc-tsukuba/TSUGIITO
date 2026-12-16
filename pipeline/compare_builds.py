"""Compare the page data of a new build with the previous build: what changed, why cards are gone, and whether to stop.

Inputs : the web data directory and the side tables (src/tsugiito/data) of the previous and of the new build; the new data root and
         data manifest; the result of monitor.py; config/stop_conditions.yaml
Outputs: OUT/comparison.json     every value and the stop conditions that were met
         OUT/vanished_cards.tsv  the cards that are gone, with the reason
         OUT/new_cards.tsv       the cards that are new
Exit status 3 when a stop condition is met. No randomness.

python pipeline/compare_builds.py --old-web W --new-web W --old-tables T --new-tables T --data-root DATA --monitor monitor.json --out OUT
"""
import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd
import yaml

from page_counts import rows_of
from tables import HERE, pair_key

LIMITS = HERE / "config" / "stop_conditions.yaml"
IDENTITY = ("mp_term_id", "unknown_mgi", "known_mgi")
COLUMNS = ("card_id", "mp_term_id", "mp_term_name", "unknown_gene", "unknown_mgi", "known_gene", "known_mgi", "evidence_score")


def read_cards(web):
    """{card id: the index entry with its set}."""
    cards = {}
    for path in sorted(web.glob("cards*_index.json")):
        for card in json.loads(path.read_text(encoding="utf-8")):
            cards[card["card_id"]] = card | {"set": path.name.removesuffix("_index.json")}
    return cards


def read_findings(web):
    """{(gene, term): the states MGI knows the finding in} over all finding files."""
    states = defaultdict(set)
    for path in sorted(web.glob("findings*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for row in data["rows"]:
            states[data["genes"][row[0]][1], data["terms"][row[1]][0]].add(row[2])
    return states


def evidence_pairs(cards):
    """{evidence type: the gene pairs of the cards it links}."""
    pairs = defaultdict(set)
    for card in cards.values():
        for item in card["linking_evidence"]:
            if "weight" in item:
                pairs[item["type"]].add(pair_key(card["unknown_mgi"], card["known_mgi"]))
    return pairs


def change_pct(old, new):
    return round(100 * (new - old) / old, 2) if old else (100.0 if new else 0.0)


def reason(card, findings, genes, evidence):
    """Why a card is gone. `evidence` is display_group and the linking evidence of the pair on the new data."""
    if card["unknown_mgi"] not in genes or card["known_mgi"] not in genes:
        return "a gene was withdrawn or merged in MGI"
    states = findings.get((card["unknown_mgi"], card["mp_term_id"]), set())
    if not states:
        return "the IMPC finding is gone"
    if not any(state.startswith("underexplored") for state in states):
        return "MGI now reports the opposite phenotype" if states == {"opposite_direction_only"} else \
            "MGI now reports the phenotype"
    group, items = evidence
    if not items:
        return "no evidence links the two genes any more"
    if card["card_id"][0] in "MNP" and group is None:
        return "the evidence score fell below the threshold"
    return "the report of the known gene no longer qualifies"


def pair_evidence(data_root, cards):
    """({(unknown, known) MGI IDs: (display group, linking evidence)} on the new data, the MGI IDs in use)."""
    from build import markers_and_genes
    from monitor import evidence_of, linking
    from tsugiito.hypothesis_builder import display_group

    markers, genes = markers_and_genes(data_root)
    wanted = {(card["unknown_mgi"], card["known_mgi"]) for card in cards}
    symbols = {pair: pair_key(markers[pair[0]], markers[pair[1]]) for pair in wanted if pair[0] in markers and pair[1] in markers}
    if not symbols:
        return {}, set(markers)
    ctx, scoring = evidence_of(data_root, set(symbols.values()), markers, genes)
    items = {pair: linking(key, ctx, scoring) for pair, key in symbols.items()}
    return {pair: (display_group({"linking_evidence": found}) if found else None, found)
            for pair, found in items.items()}, set(markers)


def unread(web, tables, cards):
    """{what was read: percent of the genes (or gene and term pairs) of the cards it is missing for}."""
    genes = {card[f"{role}_mgi"] for card in cards.values() for role in ("unknown", "known")}
    strains = {row["mgi_id"] for row in rows_of(tables / "imsr_alleles.tsv")}
    unknown = {card["unknown_mgi"] for card in cards.values()}
    datasets = {gene for gene in unknown if (path := web / "impc_datasets" / f"{gene.split(':')[1]}.json").exists()
                and path.stat().st_size > 5}
    papers = json.loads((web / "research_topics.json").read_text(encoding="utf-8"))
    ranked = {(card[f"{role}_mgi"]) for card in cards.values() for role in ("unknown", "known")
              if card["mp_term_id"] in papers["terms"]}
    return {"strains": round(100 * len(genes - strains) / len(genes), 2),
            "IMPC dataset pages": round(100 * len(unknown - datasets) / len(unknown), 2),
            "research topics": round(100 * len(ranked - papers["genes"].keys()) / len(ranked), 2)}


def table_rows(tables):
    import gzip
    sizes = {}
    for name in ("imsr_strain_details.tsv", "mgi_notes.tsv.gz", "impc_dataset_ids.tsv.gz", "impc_parameters.tsv",
                 "research_topics.tsv.gz"):
        opener = gzip.open if name.endswith(".gz") else open
        with opener(tables / name, "rt", encoding="utf-8") as stream:
            sizes[name] = sum(1 for _ in stream)
    return sizes


def stops(result, limits):
    """The stop conditions that are met, as (number, sentence)."""
    met = []
    for name, (old, new, change) in result["sets"].items():
        if abs(change) > limits["card_set_change_pct"]:
            met.append((2, f"{name}: {old:,} to {new:,} cards ({change:+}%)"))
    if result["vanished_pct"] > limits["vanished_cards_pct"]:
        met.append((3, f"{result['vanished']:,} cards are gone ({result['vanished_pct']}%)"))
    for name, (old, new, change) in result["evidence_pairs"].items():
        if old and (not new or change < -limits["evidence_pairs_loss_pct"]):
            met.append((4, f"{name}: {old:,} to {new:,} gene pairs ({change:+}%)"))
    if result["score_correlation"] < limits["score_correlation"]:
        met.append((5, f"score correlation {result['score_correlation']}"))
    if result["comparison_pairs_pct"] > limits["comparison_pairs_pct"]:
        met.append((6, f"{result['comparison_pairs_pct']}% of the comparison pairs reach the threshold"))
    for card_id in result["reused_ids"]:
        met.append((7, f"{card_id} now names another pair"))
    if result["largest_file_mb"] > limits["largest_file_mb"]:
        met.append((8, f"{result['largest_file']} has {result['largest_file_mb']} MB"))
    for name, share in result["unread_pct"].items():
        if share > limits["unread_genes_pct"]:
            met.append((9, f"{name}: missing for {share}%"))
    for name, (old, new, change) in result["side_tables"].items():
        if change < -limits["side_table_loss_pct"]:
            met.append((9, f"{name}: {old:,} to {new:,} rows ({change:+}%)"))
    return met


def compare(args, limits):
    old, new = read_cards(args.old_web), read_cards(args.new_web)
    both, gone, fresh = old.keys() & new.keys(), sorted(old.keys() - new.keys()), sorted(new.keys() - old.keys())
    sets = {name: Counter(card["set"] for card in cards.values()) for name, cards in (("old", old), ("new", new))}
    pairs = {name: evidence_pairs(cards) for name, cards in (("old", old), ("new", new))}
    scores = pd.DataFrame([(old[i]["evidence_score"], new[i]["evidence_score"]) for i in sorted(both)], columns=["old", "new"])
    rho = scores.old.corr(scores.new, method="spearman") if len(scores) > 1 else 1.0
    largest = max((path for path in args.new_web.rglob("*") if path.is_file() and not (
        path.name.startswith("cards") and "_index" not in path.name)), key=lambda path: path.stat().st_size)
    tables = {name: table_rows(path) for name, path in (("old", args.old_tables), ("new", args.new_tables))}
    result = {
        "cards": [len(old), len(new)], "new_cards": len(fresh), "vanished": len(gone),
        "vanished_pct": round(100 * len(gone) / len(old), 2),
        "sets": {name: [sets["old"][name], sets["new"][name], change_pct(sets["old"][name], sets["new"][name])]
                 for name in sorted(sets["old"].keys() | sets["new"].keys())},
        "evidence_pairs": {kind: [len(pairs["old"][kind]), len(pairs["new"][kind]),
                                  change_pct(len(pairs["old"][kind]), len(pairs["new"][kind]))]
                           for kind in sorted(pairs["old"].keys() | pairs["new"].keys())},
        "score_correlation": round(float(rho), 4),
        "changed_scores": int((scores.old != scores.new).sum()),
        "comparison_pairs_pct": json.loads(args.monitor.read_text(encoding="utf-8"))["comparison"],
        "reused_ids": sorted(i for i in both if any(old[i][field] != new[i][field] for field in IDENTITY)),
        "largest_file": largest.relative_to(args.new_web).as_posix(),
        "largest_file_mb": round(largest.stat().st_size / 1e6, 1),
        "unread_pct": unread(args.new_web, args.new_tables, new),
        "side_tables": {name: [tables["old"][name], tables["new"][name], change_pct(tables["old"][name], tables["new"][name])]
                        for name in tables["old"]},
    }
    lost = [old[i] for i in gone]
    evidence, genes = pair_evidence(args.data_root, lost) if lost else ({}, set())
    findings = read_findings(args.new_web)
    for card in lost:
        card["reason"] = reason(card, findings, genes, evidence.get((card["unknown_mgi"], card["known_mgi"]), (None, [])))
    result["reasons"] = dict(Counter(card["reason"] for card in lost).most_common())
    result["stops"] = stops(result, limits)
    return result, lost, [new[i] for i in fresh]


def write_cards(path, cards, extra=()):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, (*COLUMNS, *extra), delimiter="\t", lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(cards)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("old-web", "new-web", "old-tables", "new-tables", "data-root", "monitor", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    result, gone, fresh = compare(args, yaml.safe_load(LIMITS.read_text(encoding="utf-8")))
    args.out.mkdir(parents=True, exist_ok=True)
    write_cards(args.out / "vanished_cards.tsv", gone, ("reason",))
    write_cards(args.out / "new_cards.tsv", fresh)
    (args.out / "comparison.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=1, ensure_ascii=False))
    if result["stops"]:
        raise SystemExit(3)


if __name__ == "__main__":
    main()
