"""Build card candidates from frozen source snapshots and publish to an output directory."""

import argparse
import csv
import gzip
import io
import json
import re
from collections import defaultdict
from datetime import date
from pathlib import Path

import pandas as pd
import yaml
import additional_alleles
from aggregate_cache import fingerprint, reuse

from cards import FIELDS, PUNCTUATION, evoke, term_level_known_evidence
from expression import cell_profiles
from frozen_builder import build_cards, mgi_id, translate_evidence
from phenotypes import (
    GENE,
    TERM,
    apply_pathology_verdicts,
    classify_assertions,
    conditional_literature,
    hemizygous_literature,
    heterozygous_literature,
    impc_conditions,
    known_findings,
    reported_findings,
    load_literature,
    ontology,
    reference_years,
    supporting_reports,
)
from relations import (
    corum_pairs,
    evidence_sources,
    find_relations,
    load_cell_profiles,
    load_complexes,
    load_coexpression,
    load_disease,
    load_physical,
    load_relations,
    load_string,
    pair_evidence,
    midrank,
    raw_value,
)
from tables import FROZEN, HERE, ONTOLOGY, pair_key, records, rows
from tsugiito.cli import main as tsugiito_cli
from tsugiito.hypothesis_builder import RELATION_ORDER, design_relation, display_group, with_experiment
from tsugiito.io_handler import read_jsonl
from tsugiito.web_data import write_web_data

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
    known_units=None,
):
    """The G2 ledger uses the surviving legacy layer rules; G3 rows follow in marker order."""
    pathways = ctx["indexes"]["Shared pathway"][2]
    g2, g3, original_g2_genes = [], [], set()
    ref_cache = {}
    known_units = units if known_units is None else known_units
    known_by_term = {
        term: list(group.itertuples(index=False))
        for term, group in known_units[known_units.group.eq("G1")].groupby(TERM)
    }
    for term, group in units.groupby(TERM):
        known = known_by_term.get(term, [])
        for source, dest in (("G2", g2), ("G3", g3)):
            for x in group[group.group.eq(source)].itertuples(index=False):
                for y in known:
                    if x.marker_accession_id == y.marker_accession_id:
                        continue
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


def relation_sources(kind, gap, known, ctx, evidence):
    """Databases and PMIDs behind one relation type of a gene pair (the relation_sources column)."""
    databases, pmids = evidence_sources(
        kind, ctx["canonical"].get(gap, gap), ctx["canonical"].get(known, known), ctx, evidence
    )
    return {"databases": databases, "pmids": sorted((p for p in pmids if p.isdigit()), key=int)}


def score_relations(card_rows, relation_items, ctx, evidence, reference=None):
    """Percentile of each relation among the homozygous cards, whose values are returned.

    Heterozygous cards are placed on that same scale, so they never change it.
    """
    given = reference
    reference, scores, sources = defaultdict(list), defaultdict(dict), defaultdict(dict)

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
            sources[row["card_id"]][kind] = relation_sources(kind, row["gap"], row["known"], ctx, evidence)
    for kind, values in reference.items():
        values.sort()
        if given and given.get(kind):
            reference[kind] = given[kind]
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
        row["relation_sources"] = json.dumps(sources[row["card_id"]], ensure_ascii=False)
    return reference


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
            or not re.fullmatch(r"[AHKLMNP][0-9]{6,}", card_id)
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
    # the version 0.3 statements: the version 0.2 texts with the shared sentence trimmed to the common ground
    # (notes/relation_protocol.md, "Version 0.3"); relations_v02_1.jsonl is kept as the record of version 0.2
    statements = {
        row["card_id"]: row for row in read_jsonl(frozen / "relations_v03.jsonl")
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


def write_findings(units, names, web, suffix="", extra=None):
    """Export classified gene–term findings and link published cards by MGI ID."""
    published = json.loads((web / f"cards{suffix}.json").read_text(encoding="utf-8"))
    card_ids = defaultdict(list)
    for card in published:
        card_ids[card["unknown_mgi"], card["mp_term_id"]].append(card["card_id"])

    genes, terms, findings, organ_names = [], [], [], {}
    gene_indexes, term_indexes = {}, {}
    # findings the re-test of the untested gross-pathology calls could not judge: the page hides them unless the
    # reader asks for them, so it needs them by gene and term, as `also_homozygous` is given
    undecided = []
    for unit in units.sort_values([GENE, TERM]).itertuples(index=False):
        gene, term = unit.marker_accession_id, unit.mp_term_id
        if getattr(unit, "recheck", "") == "undecided":
            undecided.append([gene, term])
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
        row = [gene_indexes[gene], term_indexes[term], FINDING_STATUS[unit.group], ids]
        if unit.reports:
            row.append(unit.reports)
        findings.append(row)

    if card_ids:
        raise ValueError(
            f"Published cards without an underexplored finding: {sorted(card_ids)}"
        )
    payload = {"genes": genes, "terms": terms, "organ_names": organ_names, "rows": findings,
               "undecided": undecided}
    payload.update(extra or {})
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    (web / f"findings{suffix}.json").write_bytes((encoded + "\n").encode("utf-8"))


def undecided_keys(units):
    """The (gene, term) findings whose IMPC gross-pathology call the re-test could not judge, so that the cards
    of those findings can say so and the page can keep them out of the way (`pathology_verdicts`)."""
    if "recheck" not in units:
        return set()
    chosen = units[units.recheck.eq("undecided")]
    return set(chosen[[GENE, TERM]].itertuples(index=False, name=None))


def pmid_terms(literature, *, cited=True):
    """Partition aggregated gene–term annotations, retaining the source data for display."""
    result = {}
    for gene, annotations in literature.items():
        terms = {term: refs for term, refs in annotations.items() if bool(refs) == cited}
        if terms:
            result[gene] = terms
    return result


def heterozygous_units(
    data_root, ontology_path, lit, frozen, units, ancestors, names, aliases
):
    """Heterozygous findings, and the findings (gene, term) that homozygotes show as well.

    Findings shown by both are listed once, with the homozygous ones. A finding is reported when
    MGI reports it for the knockout or for a heterozygote of the gene.
    """
    het, _ = classify_assertions(
        data_root, ontology_path, lit, frozen, zygosity="heterozygote"
    )
    homozygous = set(units[[GENE, TERM]].itertuples(index=False, name=None))
    shared = [key in homozygous for key in zip(het[GENE], het[TERM])]
    shared_keys = sorted(zip(het[GENE][shared], het[TERM][shared]))
    het = het[[not flag for flag in shared]].reset_index(drop=True)
    reported = pmid_terms(heterozygous_literature(data_root, aliases))
    groups, reports = [], []
    for unit in het.itertuples(index=False):
        records = [
            [term, names.get(term, term), sorted(refs, key=int)]
            for term, refs in reported.get(unit.marker_accession_id, {}).items()
            if unit.mp_term_id in ancestors(term)
        ]
        group, found = unit.group, dict(unit.reports)
        if records:
            group = {"G2": "G1", "G3": "G1", "G1x": "both"}.get(group, group)
            merged = {}
            for term, name, refs in [*found.get("same", []), *records]:
                merged.setdefault((term, name), set()).update(refs)
            found["same"] = [
                [term, name, sorted(refs, key=int)]
                for (term, name), refs in sorted(
                    merged.items(), key=lambda e: (e[0][0] != unit.mp_term_id, e[0][1])
                )
            ]
        groups.append(group)
        reports.append(found)
    het["group"], het["reports"] = groups, reports
    return het, shared_keys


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
    raw_classes = {
        "Homozygote": lit,
        "Heterozygote": heterozygous_literature(data_root, aliases),
        "Hemizygote": hemizygous_literature(data_root, aliases),
        "Conditional knockout": conditional_literature(data_root, aliases),
    }
    classes = {label: pmid_terms(data) for label, data in raw_classes.items()}
    lit = classes["Homozygote"]
    units, ancestors = classify_assertions(data_root, ontology_path, lit, frozen)
    het_units, shared_units = heterozygous_units(
        data_root, ontology_path, lit, frozen, units, ancestors, names, aliases
    )
    both = pd.concat([units, het_units])
    for label, group in both.groupby("marker_symbol"):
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
        recheck={
            "homozygote": undecided_keys(units),
            "heterozygote": undecided_keys(het_units),
        },
    )
    orth, ligand_ids, scoring = load_relations(
        data_root, ctx, markers, current, ctx["limits"]
    )
    mapping = fingerprint(sorted(orth.items()))
    complexes = reuse("corum", "corum", mapping, lambda: corum_pairs(data_root, orth))
    ledger, cell_genes = candidates(
        units,
        lit,
        ancestors,
        strict_double,
        atlas,
        current,
        ctx,
        complexes,
        ligand_ids,
    )
    het_ledger, _ = candidates(
        het_units,
        lit,
        ancestors,
        strict_double,
        atlas,
        current,
        ctx,
        complexes,
        ligand_ids,
        known_units=units,
    )
    # Known genes found by IMPC in any zygosity, sex or life stage, and reported in MGI for the
    # knockout, the heterozygote or a conditional knockout. The current known findings keep their cards.
    conditions, symbols = impc_conditions(data_root, ontology_path)
    # the re-test of the untested gross-pathology calls decides these findings too: a call it rejected leaves the
    # conditions, and a finding of nothing but calls it could not judge is marked for the page to hide
    conditions, unjudged = apply_pathology_verdicts(conditions, frozen, aliases)
    # the cards of groups 3 to 5 have no zygosity of their own, and their findings are none of the adult
    # units, so naming those findings under both zygosities cannot reach another card
    for keys in ctx["recheck"].values():
        keys |= unjudged
    wide_lit = defaultdict(lambda: defaultdict(set))
    for source in classes.values():
        for marker, annotations in source.items():
            for term, refs in annotations.items():
                wide_lit[marker][term].update(refs)
    known = known_findings(conditions, symbols, wide_lit, ontology_path, frozen)
    # Unknown genes of groups 3 to 5: nothing reported in MGI for any kind of mouse
    unreported = set(
        known.loc[known.group.isin(["G2", "G3"]), [GENE, TERM]].itertuples(
            index=False, name=None
        )
    )
    current_units = pd.concat([units, het_units])
    listed = set(current_units[[GENE, TERM]].itertuples(index=False, name=None))
    further = known[
        pd.Series(
            [key not in listed for key in zip(known[GENE], known[TERM])],
            index=known.index,
            dtype=bool,
        )
        & ~known.mp_term_name.str.contains(EXCLUDED)
    ].copy()
    further["marker_symbol"] = further[GENE].map(markers).fillna(further.marker_symbol)
    # findings of nothing but calls the re-test could not judge, so that their cards say so (`undecided_keys`
    # carries the same for the adult findings)
    further["recheck"] = [
        "undecided" if key in unjudged else ""
        for key in zip(further[GENE], further[TERM])
    ]
    opposite = opposite_terms(frozen)
    write_other_reports(
        pd.concat([current_units, further]), unreported, classes, frozen, ancestors, names,
        out / "web", raw_classes,
    )
    further["reports"] = [
        {}
        if unit.group in {"G2", "G3"}
        else supporting_reports(
            unit.marker_accession_id,
            unit.mp_term_id,
            wide_lit,
            opposite,
            ancestors,
            names,
        )
        for unit in further.itertuples(index=False)
    ]
    base_known = set(
        units.loc[units.group.eq("G1"), [GENE, TERM]].itertuples(index=False, name=None)
    )
    known = known[
        known[GENE].isin(markers)
        & pd.Series(
            [key not in base_known for key in zip(known[GENE], known[TERM])],
            index=known.index,
        )
    ].assign(marker_symbol=lambda frame: frame[GENE].map(markers))
    wide_by_symbol = defaultdict(lambda: defaultdict(set))
    for marker, annotations in wide_lit.items():
        if marker in markers:
            for term, refs in annotations.items():
                wide_by_symbol[markers[marker]][term].update(refs)
    # The same pairs without any IMPC finding for the known gene
    mgi_only = reported_findings(
        conditions, symbols, wide_lit, ontology_path, frozen
    )
    mgi_known = mgi_only[mgi_only[GENE].isin(markers)].assign(
        marker_symbol=lambda frame: frame[GENE].map(markers)
    )
    mgi_only = mgi_known[
        pd.Series(
            [key not in conditions for key in zip(mgi_only[GENE], mgi_only[TERM])],
            index=mgi_known.index,
            dtype=bool,
        )
    ]

    def without_reports(frame):
        kept = [key in unreported for key in zip(frame[GENE], frame[TERM])]
        return frame[pd.Series(kept, index=frame.index, dtype=bool)]

    wide_ledgers = [
        candidates(
            without_reports(x_units),
            wide_lit,
            ancestors,
            strict_double,
            atlas,
            current,
            ctx,
            complexes,
            ligand_ids,
            known_units=known_rows,
        )[0]
        for known_rows, x_units in (
            (known, units),
            (known, het_units),
            (mgi_only, units),
            (mgi_only, het_units),
            # group 5: findings in embryos, late adults or hemizygotes
            (mgi_known, further[further[GENE].isin(markers)]),
        )
    ]
    print(
        f"{known.group.eq('G1').sum():,} further known findings",
        flush=True,
    )
    print(
        f"{len(units):,} classified units; {len(ledger):,} eligible candidate rows",
        flush=True,
    )
    # Freeze the Unknown side before considering additional linked-gene alleles.
    extra, allele_details = additional_alleles.read_evidence(data_root, frozen, aliases)
    extra_keys = set()
    if extra:
        impc_targets, mgi_targets, all_targets = additional_alleles.additional_targets(
            conditions, markers, wide_lit, extra, ancestors, ontology_path, frozen
        )
        for destination, source, targets in zip(
            wide_ledgers,
            (units, het_units, units, het_units, further[further[GENE].isin(markers)]),
            (impc_targets, impc_targets, mgi_targets, mgi_targets, all_targets),
        ):
            additional, _ = candidates(
                without_reports(source), extra, ancestors, strict_double, atlas,
                current, ctx, complexes, ligand_ids, known_units=targets,
            )
            extra_keys.update((current(y), term) for term, _, _, y, *_ in additional)
            destination.extend(additional)
    wanted = {pair_key(current(row[2]), current(row[3])) for row in (row for rows_ in (ledger, het_ledger, *wide_ledgers) for row in rows_)}
    ctx["a8"] = dict(
        settings=config("network"),
        **pair_evidence(data_root, current, wanted, orth, canonical, scoring),
        impc={},
        hpo={},
    )
    admitted = {
        key for key in wanted if any(row["gate"] for row in find_relations(*key, ctx))
    }
    admitted_genes = {gene for key in admitted for gene in key}
    _, ctx["cells"] = load_cell_profiles(
        profiles_path, admitted_genes, current, cell_genes
    )
    impc = defaultdict(set)
    for gene, term in units[["marker_symbol", TERM]].itertuples(index=False, name=None):
        if current(gene) in admitted_genes:
            impc[current(gene)].add(term)
    hpo = reuse("disease", "gencc orphanet hpo_annotations hpo_genes_to_disease", mapping,
                lambda: load_disease(data_root, orth)[2])
    ctx["a8"].update(hpo=hpo, impc=impc)
    pmids = {
        p
        for annotations in wide_by_symbol.values()
        for refs in annotations.values()
        for p in refs
    }
    pmids.update(p for terms in extra.values() for refs in terms.values() for p in refs)
    ctx["years"] = reuse("years", "mgi_postgres_dump", sorted(pmids), lambda: reference_years(
        data_root / "phenotype/mgi/raw/mgd.postgres.dump", pmids
    ))
    known_evidence = term_level_known_evidence(ctx, ontology_path)
    shared = (ctx, current, admitted, known_evidence, ontology_path)
    frozen_ids = set(registry.values())
    cards, reference = make_cards(ledger, registry, "A", scoring, None, out, *shared)
    write_card_ids(output_registry, registry)
    statements, audit = align_frozen(cards, frozen, audit_path, out, frozen_ids)
    # Join only verified statements. New cards remain publishable without invented text.
    publish(out / "cards.jsonl", statements, audit, out, frozen, ontology_path)
    write_findings(units, names, out / "web")
    print(f"{len(cards):,} cards after literature-evidence filtering", flush=True)

    # Heterozygous cards have their own files, identifiers and ranks; they never alter the cards above.
    het_out = out / "het"
    het_out.mkdir(exist_ok=True)
    frozen_het = frozen / "card_ids_het.tsv"
    het_registry = load_card_ids(frozen_het) if frozen_het.exists() else {}
    het_cards, _ = make_cards(
        het_ledger, het_registry, "H", scoring, reference, het_out, *shared
    )
    write_card_ids(out / "card_ids_het.tsv", het_registry)
    tsugiito_cli(
        [
            "build-web",
            "--cards",
            str(het_out / "cards.jsonl"),
            "--ontology",
            str(ontology_path),
            "--out",
            str(het_out / "web"),
        ]
    )
    for name in ("cards", "hypothesis_levels"):
        (het_out / "web" / f"{name}.json").replace(out / "web" / f"{name}_het.json")
    write_findings(
        het_units,
        names,
        out / "web",
        suffix="_het",
        extra={"also_homozygous": shared_units},
    )
    print(f"{len(het_cards):,} heterozygous cards", flush=True)

    # Cards of groups 3 to 5 (sets K to P): own files, identifiers and ranks.
    wide_ctx = {**ctx, "literature": wide_by_symbol}
    extra_ctx = {**ctx, "literature": {markers[g]: terms for g, terms in extra.items() if g in markers}}

    def linked_evidence(x, y, term, context):
        source = extra_ctx if (current(y), term) in extra_keys else context
        return known_evidence(x, y, term, source)

    for prefix, suffix, wide_ledger in zip(
        "KLMNP", ("_wide", "_wide_het", "_mgi", "_mgi_het", "_any"), wide_ledgers
    ):
        wide_out = out / suffix.strip("_")
        wide_out.mkdir(exist_ok=True)
        frozen_ids_path = frozen / f"card_ids{suffix}.tsv"
        wide_registry = load_card_ids(frozen_ids_path) if frozen_ids_path.exists() else {}
        wide_cards, _ = make_cards(
            wide_ledger,
            wide_registry,
            prefix,
            scoring,
            reference,
            wide_out,
            wide_ctx,
            current, admitted, linked_evidence, ontology_path,
            display_rule=prefix in "MNP",
        )
        write_card_ids(out / f"card_ids{suffix}.tsv", wide_registry)
        tsugiito_cli(
            [
                "build-web",
                "--cards",
                str(wide_out / "cards.jsonl"),
                "--ontology",
                str(ontology_path),
                "--out",
                str(wide_out / "web"),
            ]
        )
        web_cards = json.loads((wide_out / "web/cards.json").read_text(encoding="utf-8"))
        for card in web_cards:
            add_known_reports(card, classes, ancestors, names, ctx["double"], current)
            if (current(card["known_gene"]), card["mp_term_id"]) in extra_keys:
                additional_alleles.attach(card, extra, allele_details, ancestors, names, ctx["double"], current)
            # `build-web` wrote the experiments before the reports above existed, and the known gene's zygosity
            # and the order of the experiments both follow from them (hypothesis_builder.known_het,
            # tissue_first), so the experiments are written again now that the card carries its reports
            if not card.get("variant_types"):
                experiment = with_experiment(card)
                card["designs"] = experiment["designs"]
                card["prediction"] = (
                    experiment["prediction"] if not card["designs"] and design_relation(card) else ""
                )
            if prefix in "MNP":
                # the same rule as make_cards, now on the web evidence: a card that only the protein-family
                # evidence lifts over the threshold goes to the separate tab
                group = display_group(card)
                if group is None:
                    raise ValueError(f"{card['card_id']} passed the display rule in make_cards but not on its web evidence")
                if group == "family":
                    card["family_tab"] = True
        encoded = json.dumps(web_cards, ensure_ascii=False, separators=(",", ":"))
        (out / "web" / f"cards{suffix}.json").write_bytes((encoded + "\n").encode("utf-8"))
        (wide_out / "web/hypothesis_levels.json").replace(
            out / "web" / f"hypothesis_levels{suffix}.json"
        )
        print(f"{len(web_cards):,} cards of groups 3 to 5 ({prefix})", flush=True)
    write_findings(further, names, out / "web", suffix="_any")
    write_conditions(conditions, out / "web")
    # The page does not fetch the card files above: it fetches a light index of each set and, when a reader
    # opens a card, that one card's own file (tsugiito.web_data). The whole cards stay here as the complete
    # data of the build, which is what a release deposits.
    sets = {name: json.loads((out / "web" / f"{name}.json").read_text(encoding="utf-8"))
            for name in ("cards", "cards_het", "cards_wide", "cards_wide_het", "cards_mgi", "cards_mgi_het",
                         "cards_any")}
    # Apply the same rule to all seven sets after directed-evidence review.
    from evidence_policy import prepare_sets, write_sets
    sets = prepare_sets(sets, data_root)
    write_sets(sets, out / "web")
    split = write_web_data(sets, out / "web", built=date.today().isoformat())
    print(f"{split['cards']:,} cards in {split['files']:,} files for the page: "
          f"{split['index bytes'] / 1048576:.1f} MB of index, "
          f"{split['detail bytes'] / 1048576:.1f} MB of card detail", flush=True)


def add_known_reports(card, classes, ancestors, names, double, current):
    """Show the known gene's MGI reports by genotype, since many of these cards rest on a heterozygous,
    hemizygous or conditional knockout instead of a homozygous one."""
    papers_of_double = double.get(
        pair_key(current(card["unknown_gene"]), current(card["known_gene"])), set()
    )
    term = card["mp_term_id"]
    card["known_rule"] = {"M": "mgi", "N": "mgi", "P": "any"}.get(card["card_id"][0], "wide")
    card["known_reports"] = {}
    for label, literature in classes.items():
        entries = [
            [reported, names.get(reported, reported), sorted(refs - papers_of_double, key=int)]
            for reported, refs in literature.get(card["known_mgi"], {}).items()
            if term in ancestors(reported) and refs - papers_of_double
        ]
        if entries:
            card["known_reports"][label] = sorted(
                entries, key=lambda e: (e[0] != term, e[1], e[0])
            )


def opposite_terms(frozen):
    opposite = defaultdict(set)
    pairs = pd.read_parquet(
        frozen / "opposite_terms.parquet", columns=["increased_id", "decreased_id"]
    )
    for a, b in pairs.itertuples(index=False, name=None):
        opposite[a].add(b)
        opposite[b].add(a)
    return opposite


def write_other_reports(units, unreported, classes, frozen, ancestors, names, web, raw_classes=None):
    """MGI reports of other kinds of mice for findings that the published rule calls not yet reported.

    {gene: {term: {kind of mouse: {"same" or "opposite": [[term, name, [PMID, ...]], ...]}}}}
    """
    opposite = opposite_terms(frozen)
    found = defaultdict(dict)
    uncited = {label: pmid_terms(data, cited=False) for label, data in (raw_classes or {}).items()}
    for unit in units[units.group.isin(["G2", "G3"])].itertuples(index=False):
        key = unit.marker_accession_id, unit.mp_term_id
        reports = {
            label: matched
            for label, literature in classes.items()
            if key not in unreported and (matched := supporting_reports(*key, literature, opposite, ancestors, names))
        }
        # Preserve context without using these records for eligibility or ranking.
        for label, literature in uncited.items():
            if matched := supporting_reports(*key, literature, opposite, ancestors, names):
                reports[f"MGI annotation without PMID ({label})"] = matched
        if reports:
            found[key[0]][key[1]] = reports
    web.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(found, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    (web / "other_reports.json").write_bytes((encoded + "\n").encode("utf-8"))


def write_conditions(conditions, web):
    """Zygosity, sex and life stage of each IMPC finding: {gene: {term: [index, ...]}}."""
    labels = sorted({row for rows_ in conditions.values() for row in rows_})
    index = {row: i for i, row in enumerate(labels)}
    genes = defaultdict(dict)
    for (gene, term), found in sorted(conditions.items()):
        genes[gene][term] = sorted(index[row] for row in found)
    encoded = json.dumps({"conditions": labels, "genes": genes}, separators=(",", ":"))
    (web / "impc_conditions.json").write_bytes((encoded + "\n").encode("utf-8"))


def make_cards(
    ledger,
    registry,
    prefix,
    scoring,
    reference,
    out,
    ctx,
    current,
    admitted,
    known_evidence,
    ontology_path,
    display_rule=False,
):
    """Write the cards of one set (A, K, M: homozygous unknown gene; H, L, N: heterozygous) to out/cards.jsonl.

    With display_rule (sets M, N, P) a candidate is kept only when hypothesis_builder.display_group admits it,
    before it gets an identifier, so the registry holds only published cards."""
    card_rows, relation_items, groups = [], {}, {}
    serial = max((int(cid[1:]) for cid in registry.values()), default=0)
    # (term, unknown MGI ID, known MGI ID) -> registered key: a gene that MGI has renamed keeps its card IDs
    registered = {(key[0], key[2], key[4]): key for key in registry if key[2] and key[4]}
    for term, _, x, y, name, organs, group in ledger:
        key = pair_key(current(x), current(y))
        if key not in admitted:
            continue
        relations = find_relations(x, y, ctx, term)
        if display_rule:
            kinds = dict.fromkeys(item["type"] for item in relations if item["type"] in RELATION_ORDER)
            linking = [{"type": kind, **relation_sources(kind, x, y, ctx, scoring)} for kind in kinds]
            if display_group({"linking_evidence": linking}) is None:
                continue
        card = evoke(x, y, (term, name), ctx, known_evidence, relations)
        if card["既知の根拠"] == "該当する文献注釈なし":
            continue
        identifier_key = (
            term,
            x,
            mgi_id(card["未知"]) or "",
            y,
            mgi_id(card["既知"]) or "",
        )
        cid = registry.get(identifier_key)
        if cid is None and (former := registered.get((identifier_key[0], identifier_key[2], identifier_key[4]))):
            cid = registry.pop(former, None)
            if cid is not None:
                registry[identifier_key] = cid
        if cid is None:
            serial += 1
            cid = registry[identifier_key] = f"{prefix}{serial:06d}"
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
    reference = score_relations(
        card_rows, relation_items, ctx, scoring, reference
    )
    table = out / "cards.tsv.gz"
    # mtime=0 keeps the gzip header, and so the file, identical between rebuilds of the same inputs
    with (
        gzip.GzipFile(table, "wb", mtime=0) as raw,
        io.TextIOWrapper(raw, encoding="utf-8", newline="") as stream,
    ):
        writer = csv.DictWriter(
            stream,
            (*COLUMNS, "relation_strengths", "relation_sources"),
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
            if prefix in "HLN":
                card["unknown_zygosity"] = "heterozygote"
            zygosity = "heterozygote" if prefix in "HLN" else "homozygote"
            if (card["unknown_mgi"], card["mp_term_id"]) in ctx["recheck"][zygosity]:
                # the IMPC call behind this finding carries no statistical test and too few animals were
                # recorded to judge it; the page keeps such a card out of the way (`pathology_verdicts`)
                card["impc_recheck"] = "undecided"
            for field in ("known_evidence", "linking_evidence"):
                for item in card[field]:
                    item["text"] = re.sub(r" {2,}", " ", item["text"].translate(PUNCTUATION)).strip()
            stream.write(json.dumps(card, ensure_ascii=False) + "\n")
    return cards, reference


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
    for name in (
        "cards.json",
        "findings.json",
        "cards_het.json",
        "findings_het.json",
        "hypothesis_levels_het.json",
        "cards_wide.json",
        "cards_wide_het.json",
        "hypothesis_levels_wide.json",
        "hypothesis_levels_wide_het.json",
        "cards_mgi.json",
        "cards_mgi_het.json",
        "hypothesis_levels_mgi.json",
        "hypothesis_levels_mgi_het.json",
        "cards_any.json",
        "findings_any.json",
        "hypothesis_levels_any.json",
        "other_reports.json",
        "impc_conditions.json",
        "cards_index.json",
        "cards_het_index.json",
        "cards_wide_index.json",
        "cards_wide_het_index.json",
        "cards_mgi_index.json",
        "cards_mgi_het_index.json",
        "cards_any_index.json",
        "card_text.json",
        "manifest.json",
    ):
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
