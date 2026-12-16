"""Single-allele literature for the linked gene only. Never classify IMPC gaps with these records."""
import re
from collections import defaultdict

from phenotypes import GENE, TERM, eligible_alleles, reported_findings
from tables import records, rows, pair_key

LABELS = {"TG": "Transgene / inserted sequence", "point": "Point mutation",
          "active": "Constitutively active", "other": "Other mutation"}


def read_evidence(data_root, frozen, aliases):
    """Re-read phenotype annotations; only accept unchanged alleles from the reviewed mapping."""
    mapping = frozen / "additional_alleles.tsv"
    extra = defaultdict(lambda: defaultdict(set))
    details = defaultdict(list)
    if not mapping.exists():
        return extra, details
    raw = data_root / "phenotype/mgi/raw"
    eligible, _ = eligible_alleles(raw)
    by_id = {r["allele"]: r for r in records(mapping)}
    symbols = defaultdict(set)
    valid = {}
    for aid, symbol, _, origin, attributes, _, locus, *_ in rows(raw / "MGI_PhenotypicAllele.rpt"):
        if not aid.startswith("MGI:"):
            continue
        symbols[symbol].add(aid)
        row = by_id.get(aid)
        if row and aid not in eligible and (symbol, origin, attributes, locus) == (
            row["symbol"], row["origin"], row["attributes"], row["locus"]
        ):
            valid[aid] = row
    stocks = defaultdict(list)
    for r in records(frozen / "additional_stocks.tsv"):
        stocks[r["allele"]].append([r[k] for k in ("repository", "stock", "state", "url")])
    for genotype, syms, _, term, references, _, gid, *_ in rows(raw / "MGI_PhenoGenoMP.rpt"):
        mutant = {s for s in syms.split("|") if s and s not in {"0", "+"} and not re.fullmatch(r".+<\+>", s)}
        if len(mutant) != 1 or not term.startswith("MP:") or term == "MP:0002169":
            continue
        ids = symbols[next(iter(mutant))]
        if len(ids) != 1:
            continue
        aid = next(iter(ids))
        if aid not in valid:
            continue
        refs = {p for p in references.split("|") if re.fullmatch("[1-9][0-9]*", p)}
        if not refs:
            continue
        row = valid[aid]
        gene = row["gene"]
        term = aliases.get(term, term)
        extra[gene][term].update(refs)
        info = {k: row[k] for k in ("allele", "symbol", "kind", "function", "source", "attributes")}
        details[gene, term].append((refs, dict(info, point=row["point"] == "1", genotype=genotype,
                                                genotype_id=gid, mp=term, stocks=stocks[aid])))
    return extra, details


def additional_targets(conditions, markers, wide, extra, ancestors, ontology, frozen):
    """An existing same-direction report takes precedence. Opposite reports still disqualify a target."""
    combined = defaultdict(lambda: defaultdict(set))
    for src in (wide, extra):
        for gene, annotations in src.items():
            for term, refs in annotations.items():
                combined[gene][term].update(refs)
    existing = {(g, t) for g, annotations in wide.items() for mp in annotations for t in ancestors(mp)}
    known = reported_findings(conditions, markers, combined, ontology, frozen)
    keys = list(zip(known[GENE], known[TERM]))
    known = known.loc[[g in markers and (g, t) not in existing for g, t in keys]].copy()
    known["marker_symbol"] = known[GENE].map(markers)
    present = [k in conditions for k in zip(known[GENE], known[TERM])]
    return known.loc[present], known.loc[[not p for p in present]], known


def attach(card, extra, details, ancestors, names, double, current):
    """Keep genotype, phenotype, citation and stock joined at the allele, not the gene."""
    gene, target = card["known_mgi"], card["mp_term_id"]
    excluded = double.get(pair_key(current(card["unknown_gene"]), current(card["known_gene"])), set())
    items = []
    reports = defaultdict(lambda: defaultdict(set))
    for term in extra[gene]:
        if target not in ancestors(term):
            continue
        for refs, info in details[gene, term]:
            independent = refs - excluded
            if independent:
                reports[LABELS[info["kind"]]][term].update(independent)
                items.append(dict(info, pmids=sorted(independent, key=int)))
    if not items:
        raise ValueError(f'No independent allele support for {card["card_id"]}')
    card["known_reports"] = {
        label: [[mp, names[mp], sorted(terms[mp], key=int)] for mp in sorted(terms)]
        for label, terms in sorted(reports.items())
    }
    card["source_alleles"] = sorted(items, key=lambda r: (
        r["mp"] != target, r["mp"], not bool(r["stocks"]), r["symbol"], r["genotype_id"], r["pmids"]
    ))
    card["variant_types"] = sorted({r["kind"] for r in items})
    # A null cross is not a reconstruction of a transgene or an altered protein.
    card.update(designs=[], prediction="")
