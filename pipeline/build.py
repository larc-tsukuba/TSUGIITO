"""Build card candidates from frozen source snapshots and publish to an output directory."""

import argparse
import csv
import gzip
import json
import re
from collections import defaultdict
from pathlib import Path

import yaml

from cards import FIELDS, PUNCTUATION, evoke, term_level_known_evidence
from expression import cell_profiles
from frozen_builder import build_cards, mgi_id, translate_evidence
from phenotypes import (
    GENE,
    TERM,
    classify_assertions,
    load_literature,
    ontology,
    reference_years,
)
from relations import (
    corum_pairs,
    correlation,
    find_relations,
    load_cell_profiles,
    load_coexpression,
    load_disease,
    load_physical,
    load_relations,
    midrank,
    project_network,
    raw_value,
)
from tables import FROZEN, HERE, ONTOLOGY, pair_key, records, rows
from tsugiito.cli import main as tsugiito_cli
from tsugiito.hypothesis_builder import RELATION_ORDER
from tsugiito.io_handler import read_jsonl

EXCLUDED = re.compile("lethal|lethality|viability", re.I)
COLUMNS = (
    "card_id",
    "mp_term_id",
    "gap",
    "known",
    "organ_ids",
    "top_relation",
    "structure",
    "structure_type",
    "consistency",
    *FIELDS,
)


def config(name):
    return yaml.safe_load((HERE / "config" / f"{name}.yaml").read_text())


def markers_and_genes(data_root):
    markers = {
        r[0]: r[1]
        for r in rows(data_root / "mapping/mgi/raw/MGI_EntrezGene.rpt.txt")
        if len(r) > 2 and r[2] == "O"
    }
    for row in rows(data_root / "mapping/mgi/raw/MRK_List2.rpt.gz"):
        if len(row) > 7 and row[0].startswith("MGI:") and row[7] == "O":
            markers.setdefault(row[0], row[6])
    return markers, {symbol: marker for marker, symbol in markers.items()}


def candidates(
    units,
    literature,
    ancestors,
    strict_double,
    atlas,
    current,
    ctx,
    complexes,
    ligand_ids,
):
    """The G2 ledger uses the surviving legacy layer rules; G3 rows follow in marker order."""
    pathways = ctx["indexes"]["Shared pathway"][2]
    g2, g3, original_g2_genes = [], [], set()
    ref_cache = {}
    for term, group in units.groupby(TERM):
        known = list(group[group.group.eq("G1")].itertuples(index=False))
        for source, dest in (("G2", g2), ("G3", g3)):
            for x in group[group.group.eq(source)].itertuples(index=False):
                for y in known:
                    a, b = x.marker_symbol, y.marker_symbol
                    key = pair_key(current(a), current(b))
                    ids = pair_key(x.marker_accession_id, y.marker_accession_id)
                    if source == "G2":
                        ref_key = (y.marker_accession_id, term)
                        if ref_key not in ref_cache:
                            ref_cache[ref_key] = set().union(
                                *(
                                    refs
                                    for annotation, refs in literature[
                                        y.marker_accession_id
                                    ].items()
                                    if term in ancestors(annotation)
                                )
                            )
                        if ref_cache[ref_key] and ref_cache[ref_key] <= (
                            strict_double.get(ids, set()) | atlas.get(key, set())
                        ):
                            continue
                        original_g2_genes.update((a, b))
                    if EXCLUDED.search(x.mp_term_name):
                        continue
                    layer = (
                        "A"
                        if key in ctx["direct"]
                        else "B"
                        if (
                            pathways.get(key[0], set()) & pathways.get(key[1], set())
                            or key in complexes
                            or ids in ligand_ids
                        )
                        else "C"
                        if ctx["paralogs"].get(key, 0) >= 30
                        else "D"
                    )
                    dest.append(
                        (term, layer, a, b, x.mp_term_name, x.organ_ids, source)
                    )
    return sorted(g2) + g3, original_g2_genes


def score_relations(card_rows, relation_items, ctx, evidence):
    reference, scores = defaultdict(list), defaultdict(dict)

    def current(gene):
        return ctx["canonical"].get(gene, gene)

    for row in card_rows:
        for item in relation_items[row["card_id"]]:
            kind = item["type"]
            raw, tie, label = raw_value(
                kind,
                current(row["gap"]),
                current(row["known"]),
                ctx,
                evidence,
                item["text"],
            )
            scores[row["card_id"]][kind] = ((raw, tie), label)
            reference[kind].append((raw, tie))
    for values in reference.values():
        values.sort()
    for row in card_rows:
        row["relation_strengths"] = json.dumps(
            {
                kind: {
                    "raw": value[0],
                    "strength": midrank(reference[kind], value),
                    "raw_label": label,
                }
                for kind, (value, label) in scores[row["card_id"]].items()
            },
            ensure_ascii=False,
        )


IDENTITY_FIELDS = (
    "mp_term_id",
    "unknown_gene",
    "unknown_mgi",
    "known_gene",
    "known_mgi",
)


def identity(card):
    return tuple(card[key] or "" for key in IDENTITY_FIELDS)


def load_card_ids(path):
    registry, used_ids = {}, set()
    for row in records(path):
        key, card_id = identity(row), row["card_id"]
        if (
            key in registry
            or card_id in used_ids
            or not re.fullmatch(r"A[0-9]{6,}", card_id)
        ):
            raise ValueError(
                f"Invalid or duplicate card identity in {path}: {card_id} {key}"
            )
        registry[key] = card_id
        used_ids.add(card_id)
    return registry


def write_card_ids(path, registry):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow((*IDENTITY_FIELDS, "card_id"))
        for key, card_id in sorted(
            registry.items(), key=lambda entry: int(entry[1][1:])
        ):
            writer.writerow((*key, card_id))


def align_frozen(cards, frozen, audit_path, out, frozen_ids):
    """Link legacy statements by identity and filter the audit by published IDs."""
    original_ids = {
        identity(row): row["card_id"] for row in records(frozen / "card_identities.tsv")
    }
    statements = {
        row["card_id"]: row for row in read_jsonl(frozen / "relations_v02_1.jsonl")
    }
    assert set(original_ids.values()) == statements.keys()
    by_old_id, missing = {}, []
    aligned = out / "aligned_relations.jsonl"
    with aligned.open("w", encoding="utf-8") as stream:
        for card in cards:
            new_id = card["card_id"]
            old_id = original_ids.get(identity(card))
            if old_id is None:
                missing.append(new_id)
                continue
            by_old_id[old_id] = new_id
            stream.write(
                json.dumps(statements[old_id] | {"card_id": new_id}, ensure_ascii=False)
                + "\n"
            )
    audit = json.loads(audit_path.read_text())
    current_ids = {card["card_id"] for card in cards}
    unknown_audit_ids = {cid for row in audit for cid in row["cards"]} - frozen_ids
    if unknown_audit_ids:
        raise ValueError(f"Unregistered audit IDs: {sorted(unknown_audit_ids)}")
    aligned_audit = out / "aligned_audit.json"
    aligned_audit.write_text(
        json.dumps(
            [
                row | {"cards": [cid for cid in row["cards"] if cid in current_ids]}
                for row in audit
            ],
            ensure_ascii=False,
        )
        + "\n"
    )
    (out / "frozen_coverage.json").write_text(
        json.dumps(
            {
                "cards_without_statement": missing,
                "unused_frozen_ids": sorted(statements.keys() - by_old_id.keys()),
                "rekeyed_statements": sum(old != new for old, new in by_old_id.items()),
            },
            indent=2,
        )
        + "\n"
    )
    return aligned, aligned_audit


FINDING_STATUS = {
    "G1": "recorded",
    "G2": "underexplored_annotated_gene",
    "G3": "underexplored_unannotated_gene",
    "G1x": "opposite_direction_only",
    "both": "both_directions",
}


def write_findings(units, names, web):
    """Export classified gene–term findings and link published cards by MGI ID."""
    published = json.loads((web / "cards.json").read_text(encoding="utf-8"))
    card_ids = defaultdict(list)
    for card in published:
        card_ids[card["unknown_mgi"], card["mp_term_id"]].append(card["card_id"])

    genes, terms, findings, organ_names = [], [], [], {}
    gene_indexes, term_indexes = {}, {}
    for unit in units.sort_values([GENE, TERM]).itertuples(index=False):
        gene, term = unit.marker_accession_id, unit.mp_term_id
        if gene not in gene_indexes:
            gene_indexes[gene] = len(genes)
            genes.append([unit.marker_symbol, gene])
        if term not in term_indexes:
            term_indexes[term] = len(terms)
            organs = unit.organ_ids.split("|") if unit.organ_ids else []
            terms.append([term, unit.mp_term_name, organs])
            organ_names.update((organ, names[organ]) for organ in organs)
        ids = (
            sorted(card_ids.pop((gene, term), ()))
            if unit.group in {"G2", "G3"}
            else []
        )
        findings.append(
            [gene_indexes[gene], term_indexes[term], FINDING_STATUS[unit.group], ids]
        )

    if card_ids:
        raise ValueError(
            f"Published cards without an underexplored finding: {sorted(card_ids)}"
        )
    payload = {"genes": genes, "terms": terms, "organ_names": organ_names, "rows": findings}
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    (web / "findings.json").write_bytes((encoded + "\n").encode("utf-8"))


def build(
    data_root,
    profiles_path,
    out,
    frozen=FROZEN,
    ontology_path=ONTOLOGY,
    audit_path=None,
):
    audit_path = audit_path or HERE.parent / "notes/directed_audit.json"
    frozen_registry = frozen / "card_ids.tsv"
    output_registry = out / "card_ids.tsv"
    if output_registry.exists() and output_registry.samefile(frozen_registry):
        raise ValueError(
            "The output registry must be separate from the frozen registry"
        )
    registry = load_card_ids(frozen_registry)
    out.mkdir(parents=True, exist_ok=True)
    if profiles_path is None:
        profiles_path = out / "celltype_expression.parquet"
        cell_profiles(data_root, profiles_path)
    markers, genes = markers_and_genes(data_root)
    aliases, names, _, _ = ontology(ontology_path)

    def initial_current(gene):
        return markers.get(genes.get(gene), gene)

    lit, double, strict_double, atlas = load_literature(
        data_root, markers, aliases, initial_current, frozen
    )
    units, ancestors = classify_assertions(data_root, ontology_path, lit, frozen)
    for label, group in units.groupby("marker_symbol"):
        ids = set(group[GENE])
        if len(ids) == 1:
            genes.setdefault(label, next(iter(ids)))
    canonical = {
        label: markers[marker] for label, marker in genes.items() if marker in markers
    }

    def current(gene):
        return canonical.get(gene, gene)

    by_symbol = defaultdict(lambda: defaultdict(set))
    for marker, annotations in lit.items():
        if marker in markers:
            for term, refs in annotations.items():
                by_symbol[markers[marker]][term].update(refs)
    ctx = dict(
        limits=config("thresholds"),
        templates=config("hypothesis_templates"),
        canonical=canonical,
        genes=genes,
        mp_names=names,
        aliases=aliases,
        literature=by_symbol,
        double=double,
        curated={},
        cells={},
    )
    orth, ligand_ids, scoring = load_relations(
        data_root, ctx, markers, current, ctx["limits"]
    )
    ledger, cell_genes = candidates(
        units,
        lit,
        ancestors,
        strict_double,
        atlas,
        current,
        ctx,
        corum_pairs(data_root, orth),
        ligand_ids,
    )
    print(
        f"{len(units):,} classified units; {len(ledger):,} eligible candidate rows",
        flush=True,
    )
    wanted = {pair_key(current(row[2]), current(row[3])) for row in ledger}
    network = data_root / "interaction/ppi/humannet/raw"
    cdf = list(records(frozen / "fn_negative_cdf.tsv"))
    physical, scoring["intact"] = load_physical(data_root, current, wanted)
    ctx["a8"] = dict(
        settings=config("network"),
        human=project_network(network / "HumanNet-FN.tsv.gz", orth, wanted),
        physical=physical,
        scores=[float(row["score"]) for row in cdf],
        percentiles=[float(row["percentile"]) for row in cdf],
        coexpress={},
        impc={},
        hpo={},
        cells={},
    )
    admitted = {
        key for key in wanted if any(row["gate"] for row in find_relations(*key, ctx))
    }
    cc = project_network(network / "HS-CC.tsv.gz", orth, admitted)
    admitted_genes = {gene for key in admitted for gene in key}
    profiles, ctx["cells"] = load_cell_profiles(
        profiles_path, admitted_genes, current, cell_genes
    )
    impc = defaultdict(set)
    for gene, term in units[["marker_symbol", TERM]].itertuples(index=False, name=None):
        if current(gene) in admitted_genes:
            impc[current(gene)].add(term)
    ctx["a8"].update(
        coexpress=load_coexpression(data_root, admitted, current),
        cells={key: correlation(profiles, *key) for key in admitted},
        hpo=load_disease(data_root, orth)[2],
        impc=impc,
    )
    pmids = {
        p
        for annotations in by_symbol.values()
        for refs in annotations.values()
        for p in refs
    }
    ctx["years"] = reference_years(
        data_root / "phenotype/mgi/raw/mgd.postgres.dump", pmids
    )
    known_evidence = term_level_known_evidence(ctx, ontology_path)
    card_rows, relation_items, groups = [], {}, {}
    frozen_ids = set(registry.values())
    serial = max((int(cid[1:]) for cid in frozen_ids), default=0)
    for term, _, x, y, name, organs, group in ledger:
        key = pair_key(current(x), current(y))
        if key not in admitted:
            continue
        relations = find_relations(x, y, ctx, term)
        card = evoke(x, y, (term, name), ctx, known_evidence, relations)
        if card["既知の根拠"] == "該当する文献注釈なし":
            continue
        if key in cc:
            card["2つを結ぶ根拠"] += (
                f"<br>文献で共に引用される: HS-CC（スコア{cc[key]:.4f}）"
            )
        identifier_key = (
            term,
            x,
            mgi_id(card["未知"]) or "",
            y,
            mgi_id(card["既知"]) or "",
        )
        cid = registry.get(identifier_key)
        if cid is None:
            serial += 1
            cid = registry[identifier_key] = f"A{serial:06d}"
        if cid in groups:
            raise ValueError(f"Duplicate generated card identity: {identifier_key}")
        card_rows.append(
            dict(
                card_id=cid,
                mp_term_id=term,
                gap=x,
                known=y,
                organ_ids=organs or "Unclassified",
                **{
                    k: card[k]
                    for k in (
                        *FIELDS,
                        "top_relation",
                        "structure",
                        "structure_type",
                        "consistency",
                    )
                },
            )
        )
        groups[cid] = group
        relation_items[cid] = [
            item | {"text": translate_evidence(item["text"])}
            for item in relations
            if item["type"] in RELATION_ORDER
        ]
    score_relations(card_rows, relation_items, ctx, scoring)
    table = out / "cards.tsv.gz"
    with gzip.open(table, "wt", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            (*COLUMNS, "relation_strengths"),
            delimiter="\t",
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(card_rows)
    cards = list(build_cards(table, ontology_path))
    intermediate = out / "cards.jsonl"
    with intermediate.open("w", encoding="utf-8") as stream:
        for card in cards:
            card["unknown_group"] = groups[card["card_id"]]
            for field in ("known_evidence", "linking_evidence"):
                for item in card[field]:
                    item["text"] = item["text"].translate(PUNCTUATION).strip()
            stream.write(json.dumps(card, ensure_ascii=False) + "\n")
    write_card_ids(output_registry, registry)
    statements, audit = align_frozen(cards, frozen, audit_path, out, frozen_ids)
    # Join only verified statements. New cards remain publishable without invented text.
    publish(intermediate, statements, audit, out, frozen, ontology_path)
    write_findings(units, names, out / "web")
    print(f"{len(cards):,} cards after literature-evidence filtering", flush=True)


def publish(intermediate, statements, audit, out, frozen, ontology_path):
    from tsugiito.hypothesis_builder import attach_relations, read_accessions

    cards = list(read_jsonl(intermediate))
    ids = {record["card_id"] for record in read_jsonl(statements)}
    attach_relations(
        [card for card in cards if card["card_id"] in ids],
        statements,
        read_accessions(frozen / "uniprot_accessions.tsv"),
    )
    enriched = out / "cards_with_relations.jsonl"
    with enriched.open("w", encoding="utf-8") as stream:
        for card in cards:
            stream.write(json.dumps(card, ensure_ascii=False) + "\n")
    tsugiito_cli(
        [
            "build-web",
            "--cards",
            str(enriched),
            "--ontology",
            str(ontology_path),
            "--directed-audit",
            str(audit),
            "--out",
            str(out / "web"),
        ]
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument(
        "--cell-profiles", type=Path, help="Optional pinned CPM profile table"
    )
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--frozen", type=Path, default=FROZEN)
    parser.add_argument("--ontology", type=Path, default=ONTOLOGY)
    parser.add_argument("--audit", type=Path)
    args = parser.parse_args()
    protected = (HERE.parent / "docs/data").resolve()
    for name in ("cards.json", "findings.json"):
        release = protected / name
        destination = args.out / "web" / name
        if (
            args.out.resolve() == protected
            or destination.resolve() == release
            or (destination.exists() and release.exists() and destination.samefile(release))
        ):
            parser.error("The output must be separate from docs/data")
    build(
        args.data_root,
        args.cell_profiles,
        args.out,
        args.frozen,
        args.ontology,
        args.audit,
    )


if __name__ == "__main__":
    main()
