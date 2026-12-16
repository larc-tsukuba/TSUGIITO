"""Classify adult homozygous and heterozygous IMPC assertions with eligible MGI literature."""

import csv
import mmap
import re
import zlib
from collections import defaultdict
from functools import cache

import pandas as pd

from inputs import input_path
from tables import HERE, obo, rows, pair_key, pmids, records

ROOT_TERM = "MP:0000001"
GENE = "marker_accession_id"
TERM = "mp_term_id"
NAMES = ["pipeline_name", "procedure_name"]
PROCEDURE = "procedure_stable_id"
ORIGINS = ("Spontaneous", "Chemically induced", "Targeted", "Endonuclease-mediated")
CHUNK = 150_000
LIFE_STAGES = HERE / "config/life_stage.tsv"
SEXES = {"male": "Male", "female": "Female", "not_considered": "Combined analysis"}
# Alleles that also add a product (toxin, activated protein) are not plain loss of function
GAIN = {
    "Inserted expressed sequence",
    "Constitutively active",
    "Dominant negative",
    "Humanized sequence",
}


def adult(frame, zygosity="homozygote"):
    excluded = (
        frame[NAMES]
        .apply(
            lambda col: col.str.contains(r"embry|late[ _-]*adult", case=False, na=False)
        )
        .any(axis=1)
    )
    embryonic_procedure = frame[PROCEDURE].str.contains(
        r"_(?:EV[LMOP]|GE[LMOP]|GP[LMOP]|EMA|EMB|EMO)_", na=False
    )
    embryonic_age = frame.procedure_name.str.contains(r"\bE\d+(?:\.\d+)?\b", na=False)
    return frame.zygosity.eq(zygosity) & ~(
        excluded | embryonic_procedure | embryonic_age
    )


def ontology(path):
    terms = obo(path)
    aliases = {a: t for t, fields in terms.items() for a in fields["alt_id"]}
    names = {t: fields["name"][0] for t, fields in terms.items()}
    parents = {t: fields["is_a"] for t, fields in terms.items()}
    top = {t for t, p in parents.items() if ROOT_TERM in p}

    @cache
    def ancestors(term):
        term = aliases.get(term, term)
        return frozenset({term}).union(*(ancestors(p) for p in parents.get(term, ())))

    return aliases, names, top, ancestors


def classify(units, lit, opposite, ancestors, names, allow_parent=False):
    @cache
    def expanded(gene):
        return set().union(*(ancestors(t) for t in lit.get(gene, ())))

    def direction(term):
        return frozenset(
            re.findall(r"\b(?:increased|decreased)\b", names.get(term, "").lower())
        )

    groups = []
    for gene, term in units[[GENE, TERM]].itertuples(index=False, name=None):
        exact = lit.get(gene, set())
        same = term in expanded(gene)
        reverse = bool(opposite.get(term, set()) & expanded(gene))
        if allow_parent and not same and direction(term):
            same = any(
                direction(t) == direction(term)
                for t in exact & (ancestors(term) - {term})
            )
        groups.append(
            "both"
            if same and reverse
            else "G1"
            if same
            else "G1x"
            if reverse
            else "G2"
            if exact
            else "G3"
        )
    return groups


def supporting_reports(gene, term, literature, opposite, ancestors, names):
    """List the MGI terms that support a finding's status, with their PMIDs.

    "same" holds the finding's term (first) or more specific terms; "opposite" holds
    the opposite term or more specific ones. PMIDs may be empty.
    """
    reverse = opposite.get(term, set())
    matched = {"same": [], "opposite": []}
    for reported, references in literature.get(gene, {}).items():
        lineage = ancestors(reported)
        entry = [
            reported,
            names.get(reported, reported),
            sorted(references, key=int),
        ]
        if term in lineage:
            matched["same"].append(entry)
        if reverse & lineage:
            matched["opposite"].append(entry)
    exact = {term, *reverse}
    return {
        side: sorted(entries, key=lambda e: (e[0] not in exact, e[1], e[0]))
        for side, entries in matched.items()
        if entries
    }


def dump_rows(archive, table):
    """Read the COPY data of one table in this PostgreSQL v1.16 custom archive."""
    if archive[:8] != b"PGDMP\x01\x10\x00":
        raise ValueError("Unexpected PostgreSQL archive format")
    start = archive.find(f"COPY mgd.{table} ".encode(), 0, 2_000_000)
    marker = b"\x01\x01\x00\x00\x00\x02"
    tag = archive.find(marker, start, start + 2048)
    if start < 0 or tag < 0:
        raise ValueError(f"Missing COPY offset for {table}")
    offset = int.from_bytes(
        archive[tag + len(marker) : tag + len(marker) + 8], "little"
    )
    if archive[offset : offset + 2] != b"\x01\x00":
        raise ValueError(f"Invalid archive data block for {table}")
    offset += 6
    inflater = zlib.decompressobj()
    remainder = b""
    while True:
        if archive[offset] != 0:
            raise ValueError(f"Invalid compressed chunk size for {table}")
        size = int.from_bytes(archive[offset + 1 : offset + 5], "little")
        offset += 5
        if not size:
            break
        chunk = inflater.decompress(archive[offset : offset + size])
        offset += size
        *lines, remainder = (remainder + chunk).split(b"\n")
        for line in lines:
            if line and line != b"\\.":
                yield line.split(b"\t")
    if not inflater.eof or remainder:
        raise ValueError(f"Incomplete COPY data for {table}")


def reference_years(archive_path, pmid_set):
    ids = {str(p).encode() for p in pmid_set if str(p).isdigit()}
    with (
        archive_path.open("rb") as stream,
        mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as archive,
    ):
        logical = {
            r[0]
            for r in dump_rows(archive, "acc_logicaldb")
            if b"pubmed" in r[1].lower()
        }
        if len(logical) != 1:
            raise ValueError("Could not uniquely identify the PubMed database")
        objects = {}
        for row in dump_rows(archive, "acc_accession"):
            if row[4] in logical and row[1] in ids:
                objects.setdefault(row[5], set()).add(row[1].decode())
        years = {}
        for row in dump_rows(archive, "bib_refs"):
            if row[0] in objects and row[9].isdigit():
                for pmid in objects[row[0]]:
                    years.setdefault(pmid, set()).add(int(row[9]))
    return {p: next(iter(values)) for p, values in years.items() if len(values) == 1}


def allele_papers(archive_path):
    """{allele symbol: (MGI allele id, number of papers)}, for every mutant allele of MGI.

    The papers are the references MGI links to the allele that carry a PubMed identifier, each counted once whatever
    MGI links it for: the list under "All references" on the MGI page of the allele, without the data submissions."""
    allele_type, reference_type, mgi = b"11", b"1", b"1"
    with (
        archive_path.open("rb") as stream,
        mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as archive,
    ):
        pubmed = {r[0] for r in dump_rows(archive, "acc_logicaldb") if r[1].lower() == b"pubmed"}
        if len(pubmed) != 1:
            raise ValueError("Could not uniquely identify the PubMed database")
        papers, ids = set(), {}
        for row in dump_rows(archive, "acc_accession"):
            if row[6] == reference_type and row[4] in pubmed:
                papers.add(row[5])
            elif row[6] == allele_type and row[4] == mgi and row[8] == b"1":
                ids[row[5]] = row[1].decode()
        linked = defaultdict(set)
        for row in dump_rows(archive, "mgi_reference_assoc"):
            if row[3] == allele_type and row[1] in papers:
                linked[row[2]].add(row[1])
        return {
            row[8].decode(): (ids[row[0]], len(linked.get(row[0], ())))
            for row in dump_rows(archive, "all_allele")
            if row[0] in ids and row[10] == b"0"
        }


def annotated_alleles(data_root, aliases):
    """{(gene, MP term, PMID): alleles of that gene in the genotypes MGI annotated with the term from that paper}.

    Alleles that pass the filter of the published phenotypes come first: the others, such as the floxed allele of a
    conditional knockout, are named only where the paper has none of those for the term."""
    base = data_root / "phenotype/mgi/raw"
    eligible, _ = eligible_alleles(base)
    passing, others = defaultdict(set), defaultdict(set)
    for _, symbols, aid, _, term, references, marker, *_ in rows(base / "MGI_GenePheno.rpt"):
        for symbol in symbols.split("|"):
            if symbol == "+" or symbol.endswith("<+>"):
                continue
            found = passing if eligible.get(aid) == (marker, symbol) else others
            for paper in references.split("|"):
                found[marker, aliases.get(term, term), paper].add(symbol)
    gene_of = {row[1]: row[6] for row in rows(base / "MGI_PhenotypicAllele.rpt") if len(row) > 6}
    for composition, _, _, term, references, *_ in rows(base / "MGI_PhenoGenoMP.rpt"):
        for locus in split_outside_brackets(composition, ","):
            for symbol in split_outside_brackets(locus, "/"):
                if marker := gene_of.get(symbol):
                    for paper in references.split("|"):
                        others[marker, aliases.get(term, term), paper].add(symbol)
    return {key: passing.get(key) or others[key] for key in {*passing, *others}}


def eligible_alleles(base):
    """Loss-of-function alleles made outside the IMPC consortium, and strict null alleles."""
    excluded = set()
    for name, column in (
        ("ALL_IMPC_EM", 0),
        ("KOMP_Allele", 2),
        ("EUCOMM_Allele", 2),
        ("NorCOMM_Allele", 2),
    ):
        excluded.update(
            row[column]
            for row in rows(base / f"{name}.rpt")
            if len(row) > column and row[column].startswith("MGI:")
        )

    eligible, strict_null = {}, {}
    consortium = re.compile(r"\((?:KOMP|EUCOMM|IMPC|NorCOMM|NCOM)|Wtsi|Vlcg", re.I)
    for aid, symbol, _, origin, attribute, _, marker, *_ in rows(
        base / "MGI_PhenotypicAllele.rpt"
    ):
        tags = {tag.strip() for tag in attribute.split("|")}
        if (
            aid.startswith("MGI:")
            and "Null/knockout" in tags
            and "Recombinase" not in tags
        ):
            strict_null[symbol] = marker
        blank = not attribute.strip() and any(
            origin == allowed or origin.startswith(allowed + " (")
            for allowed in ORIGINS
        )
        if (
            aid.startswith("MGI:")
            and aid not in excluded
            and not consortium.search(symbol)
            and "Recombinase" not in tags
        ):
            if tags & {"Null/knockout", "Hypomorph"} or blank:
                eligible[aid] = (marker, symbol)
    return eligible, strict_null


def heterozygous_literature(data_root, aliases):
    """Phenotypes of single-gene heterozygotes (one eligible allele over wild type) in MGI."""
    base = data_root / "phenotype/mgi/raw"
    eligible, _ = eligible_alleles(base)
    genotypes, annotations = defaultdict(set), defaultdict(set)
    for genotype, symbol, aid, _, term, reference, marker, gid, *_ in rows(
        base / "MGI_GenePheno.rpt"
    ):
        genotypes[gid].add((genotype, symbol, aid, marker))
        if term.startswith("MP:") and term != "MP:0002169":
            annotations[gid].add((aliases.get(term, term), reference))
    literature = defaultdict(lambda: defaultdict(set))
    for gid, entries in genotypes.items():
        if len(entries) != 1:
            continue
        ((genotype, symbol, aid, marker),) = entries
        copies = genotype.split("/")
        wild = [c for c in copies if c == "+" or c.endswith("<+>")]
        mutant = [c for c in copies if c not in wild]
        # MGI lists both copies in the symbol column, e.g. "Kdr<+>|Kdr<tm1Jrt>"
        if (
            len(wild) == 1
            and len(mutant) == 1
            and set(symbol.split("|")) == set(copies)
            and eligible.get(aid) == (marker, mutant[0])
        ):
            for term, references in annotations[gid]:
                literature[marker][term].update(
                    p for p in references.split("|") if re.fullmatch(r"[1-9]\d*", p)
                )
    return literature


def hemizygous_literature(data_root, aliases):
    """Phenotypes of single-gene hemizygous males (one eligible allele over Y) in MGI."""
    base = data_root / "phenotype/mgi/raw"
    eligible, _ = eligible_alleles(base)
    genotypes, annotations = defaultdict(set), defaultdict(set)
    for genotype, symbol, aid, _, term, reference, marker, gid, *_ in rows(
        base / "MGI_GenePheno.rpt"
    ):
        genotypes[gid].add((genotype, symbol, aid, marker))
        if term.startswith("MP:") and term != "MP:0002169":
            annotations[gid].add((aliases.get(term, term), reference))
    literature = defaultdict(lambda: defaultdict(set))
    for gid, entries in genotypes.items():
        if len(entries) != 1:
            continue
        ((genotype, symbol, aid, marker),) = entries
        if genotype.split("/") == [symbol, "Y"] and eligible.get(aid) == (marker, symbol):
            for term, references in annotations[gid]:
                literature[marker][term].update(
                    p for p in references.split("|") if re.fullmatch(r"[1-9]\d*", p)
                )
    return literature


def split_outside_brackets(text, separator):
    """Split on a separator that is not inside <> or (), as in "Tg(Pax6-cre,GFP)2Pgr/0"."""
    parts, depth, start = [], 0, 0
    for i, char in enumerate(text):
        if char in "<(":
            depth += 1
        elif char in ">)":
            depth -= 1
        elif char == separator and depth == 0:
            parts.append(text[start:i])
            start = i + 1
    return [*parts, text[start:]]


def conditional_literature(data_root, aliases):
    """Phenotypes of conditional knockouts of one gene in MGI, with papers.

    Both copies carry loss-of-function alleles, at least one is conditional-ready, and the only
    other locus carries a recombinase. Genotypes whose recombinase is not recorded are left out.
    """
    base = data_root / "phenotype/mgi/raw"
    alleles = {
        row[1]: ({tag.strip() for tag in row[4].split("|")}, row[6])
        for row in rows(base / "MGI_PhenotypicAllele.rpt")
    }

    def recombinase(symbol):
        tags = alleles.get(symbol, (set(), ""))[0]
        return "Recombinase" in tags or bool(re.search(r"Tg\(.*cre", symbol, re.I))

    literature = defaultdict(lambda: defaultdict(set))
    for composition, _, _, term, references, *_ in rows(base / "MGI_PhenoGenoMP.rpt"):
        if not term.startswith("MP:") or term == "MP:0002169":
            continue
        loci = [
            split_outside_brackets(locus, "/")
            for locus in split_outside_brackets(composition, ",")
        ]
        target = [locus for locus in loci if not any(map(recombinase, locus))]
        if len(target) != 1 or len(target) == len(loci) or len(target[0]) != 2:
            continue
        found = [alleles.get(symbol) for symbol in target[0]]
        if not all(found) or len({marker for _, marker in found}) != 1:
            continue
        tags = [tag for tag, _ in found]
        if (
            all(
                t & {"Null/knockout", "Hypomorph", "Conditional ready"} and not t & GAIN
                for t in tags
            )
            and any("Conditional ready" in t for t in tags)
            and found[0][1].startswith("MGI:")
        ):
            literature[found[0][1]][aliases.get(term, term)].update(
                p for p in references.split("|") if re.fullmatch(r"[1-9]\d*", p)
            )
    return literature


def life_stage_table():
    return {
        (row["pipeline_stable_id"], row["procedure"]): row["life_stage"]
        for row in records(LIFE_STAGES)
    }


def impc_conditions(data_root, ontology_path):
    """Every IMPC finding with the zygosity, sex and life stage of each call behind it.

    Returns {(gene, term): set of (zygosity, sex, life stage)} and the gene symbols.
    """
    aliases, *_ = ontology(ontology_path)
    stages = life_stage_table()
    path = input_path(data_root, "impc_assertions")
    columns = [GENE, TERM, "marker_symbol", "resource_name", "zygosity", "sex"]
    columns += ["pipeline_stable_id", PROCEDURE]
    frame = pd.read_csv(path, usecols=columns, dtype=str, keep_default_na=False)
    frame = frame[
        frame.resource_name.eq("IMPC")
        & frame[GENE].str.startswith("MGI:")
        & frame[TERM].str.startswith("MP:")
    ]
    found, symbols = defaultdict(set), {}
    for gene, term, symbol, zygosity, sex, pipeline, procedure in frame[
        [GENE, TERM, "marker_symbol", "zygosity", "sex", "pipeline_stable_id", PROCEDURE]
    ].itertuples(index=False, name=None):
        stage = stages.get((pipeline, re.sub(r"_\d+$", "", procedure)), "Unknown")
        found[gene, aliases.get(term, term)].add(
            (zygosity.capitalize(), SEXES.get(sex, "Unknown"), stage)
        )
        symbols.setdefault(gene, symbol)
    return found, symbols


def known_findings(
    conditions, symbols, literature, ontology_path, frozen
):
    """Findings in any IMPC genotype, sex and life stage, classified against the given literature."""
    _, names, top, ancestors = ontology(ontology_path)
    opposite = defaultdict(set)
    pairs = pd.read_parquet(
        frozen / "opposite_terms.parquet", columns=["increased_id", "decreased_id"]
    )
    for a, b in pairs.itertuples(index=False, name=None):
        opposite[a].add(b)
        opposite[b].add(a)
    units = pd.DataFrame(sorted(conditions), columns=[GENE, TERM])
    units["marker_symbol"] = units[GENE].map(symbols)
    units["group"] = classify(units, literature, opposite, ancestors, names)
    units["organ_ids"] = units[TERM].map(lambda t: "|".join(sorted(ancestors(t) & top)))
    units["mp_term_name"] = units[TERM].map(names).fillna(units[TERM])
    return units


def reported_findings(conditions, symbols, literature, ontology_path, frozen):
    """Gene–phenotype pairs reported in MGI for the IMPC terms; an IMPC finding is not required."""
    _, _, _, ancestors = ontology(ontology_path)
    terms = {term for _, term in conditions}
    reported = {
        (gene, term)
        for gene, annotations in literature.items()
        for annotation, refs in annotations.items()
        if refs
        for term in ancestors(annotation) & terms
    }
    return known_findings(
        dict.fromkeys(reported),
        {gene: symbols.get(gene, gene) for gene, _ in reported},
        literature,
        ontology_path,
        frozen,
    )


def load_literature(data_root, markers, aliases, current, frozen):
    base = data_root / "phenotype/mgi/raw"
    eligible, strict_null = eligible_alleles(base)

    genotypes, annotations = defaultdict(set), defaultdict(set)
    for genotype, symbol, aid, _, term, reference, marker, gid, *_ in rows(
        base / "MGI_GenePheno.rpt"
    ):
        genotypes[gid].add((genotype, symbol, aid, marker))
        if term.startswith("MP:") and term != "MP:0002169":
            annotations[gid].add((aliases.get(term, term), reference))

    literature = defaultdict(lambda: defaultdict(set))
    double = defaultdict(set)
    for gid, entries in genotypes.items():
        genotypes_here, symbols, aids, ids = map(set, zip(*entries))
        if len(ids) == 2 and ids <= markers.keys():
            double[pair_key(*(markers[g] for g in ids))].update(
                p
                for _, refs in annotations[gid]
                for p in refs.split("|")
                if p.isdigit()
            )
        if len(ids) != 1 or len(genotypes_here) != 1:
            continue
        (marker,) = ids
        (genotype,) = genotypes_here
        copies = genotype.split("/")
        if (
            len(copies) == 2
            and set(copies) == symbols
            and len(aids) == len(symbols)
            and all(
                eligible.get(aid) == (marker, symbol) for _, symbol, aid, _ in entries
            )
        ):
            for term, references in annotations[gid]:
                literature[marker][term].update(
                    p for p in references.split("|") if re.fullmatch(r"[1-9]\d*", p)
                )

    strict_double = defaultdict(set)
    for composition, _, _, _, reference, *_ in rows(base / "MGI_PhenoGenoMP.rpt"):
        loci = [locus.split("/") for locus in composition.split(",")]
        if len(loci) == 2 and all(
            len(p) == 2 and p[0] == p[1] and p[0] in strict_null for p in loci
        ):
            x, y = (strict_null[p[0]] for p in loci)
            if x != y:
                strict_double[pair_key(x, y)].update(pmids(reference))

    atlas = defaultdict(set)
    for row in records(frozen / "double_mutant_references.tsv"):
        key = pair_key(current(row["gene_a"]), current(row["gene_b"]))
        atlas[key].update(pmids(row["pmid"]))
        double[key].update(pmids(row["pmid"]))
    return literature, double, strict_double, atlas


def pathology_verdicts(frozen, zygosity, aliases):
    """{(gene, term): verdict} for the findings that rest only on IMPC gross-pathology calls supplied without a
    statistical test, as TSUGIITO re-tested them (`frozen/pathology_calls.tsv`; lines starting with # are
    provenance, and the file itself states the criterion). `not_significant` means the finding loses its basis;
    `undecided` that too few animals were recorded to judge it, which the page treats as a card to hide unless
    the reader asks for it. Only the zygosity asked for is returned, under the primary term ids."""
    with open(frozen / "pathology_calls.tsv", encoding="utf-8", newline="") as handle:
        lines = [line for line in handle if not line.startswith("#")]
    return {
        (row["mgi_id"], aliases.get(row["mp_term_id"], row["mp_term_id"])): row["status"]
        for row in csv.DictReader(lines, delimiter="\t")
        if row["zygosity"] == zygosity
    }


# life stages left out of the adult findings the re-test covered (`adult`), so their calls keep their standing
RETEST_OUTSIDE = {"Embryo", "Late adult"}
RETEST_ZYGOSITIES = ("homozygote", "heterozygote", "hemizygote")


def apply_pathology_verdicts(conditions, frozen, aliases):
    """Take the calls the re-test rejected out of the IMPC conditions, and name the findings whose every remaining
    call it could not judge.

    `conditions` is {(gene, term): set of (zygosity, sex, life stage)} from `impc_conditions`. A finding left with
    no call at all drops out, which is what keeps the rejected findings out of the cards of the further known
    genes as well. Returns the conditions that remain and the findings to mark (`pathology_verdicts`).
    """
    verdicts = {}
    for zygosity in RETEST_ZYGOSITIES:
        for (gene, term), status in pathology_verdicts(frozen, zygosity, aliases).items():
            verdicts[zygosity, gene, term] = status
    kept, undecided = {}, set()
    for (gene, term), calls in conditions.items():
        left = {
            call: ""
            if call[2] in RETEST_OUTSIDE
            else verdicts.get((call[0].lower(), gene, term), "")
            for call in calls
        }
        left = {call: status for call, status in left.items() if status != "not_significant"}
        if not left:
            continue
        kept[gene, term] = set(left)
        if all(status == "undecided" for status in left.values()):
            undecided.add((gene, term))
    return kept, undecided


def classify_assertions(
    data_root, ontology_path, literature, frozen, zygosity="homozygote"
):
    aliases, names, top, ancestors = ontology(ontology_path)
    opposite = defaultdict(set)
    pairs = pd.read_parquet(
        frozen / "opposite_terms.parquet", columns=["increased_id", "decreased_id"]
    )
    for a, b in pairs.itertuples(index=False, name=None):
        opposite[a].add(b)
        opposite[b].add(a)
    assertions = input_path(data_root, "impc_assertions")
    columns = [
        GENE,
        TERM,
        "marker_symbol",
        "resource_name",
        "zygosity",
        PROCEDURE,
        *NAMES,
    ]
    parts = []
    for chunk in pd.read_csv(
        assertions, usecols=columns, dtype=str, keep_default_na=False, chunksize=CHUNK
    ):
        parts.append(
            chunk.loc[
                adult(chunk, zygosity)
                & chunk[GENE].str.startswith("MGI:")
                & chunk[TERM].str.startswith("MP:")
                & chunk.resource_name.eq("IMPC")
            ]
        )
    calls = pd.concat(parts, ignore_index=True)
    calls[TERM] = calls[TERM].replace(aliases)
    units = calls.groupby([GENE, TERM], sort=True).marker_symbol.first().reset_index()
    verdicts = pathology_verdicts(frozen, zygosity, aliases)
    keys = list(units[[GENE, TERM]].itertuples(index=False, name=None))
    kept = [verdicts.get(key) != "not_significant" for key in keys]
    dropped = len(kept) - sum(kept)
    units = units[kept].reset_index(drop=True)
    units["recheck"] = [
        "undecided" if verdicts.get(key) == "undecided" else ""
        for key in units[[GENE, TERM]].itertuples(index=False, name=None)
    ]
    print(
        f"{dropped:,} {zygosity} findings dropped and "
        f"{sum(units.recheck.eq('undecided')):,} left undecided by the re-test of the gross-pathology calls "
        f"that carry no statistical test"
    )
    units["group"] = classify(units, literature, opposite, ancestors, names)
    units["reports"] = [
        supporting_reports(gene, term, literature, opposite, ancestors, names)
        for gene, term in units[[GENE, TERM]].itertuples(index=False, name=None)
    ]
    units["organ_ids"] = units[TERM].map(
        lambda term: "|".join(sorted(ancestors(term) & top))
    )
    units["mp_term_name"] = units[TERM].map(names).fillna(units[TERM])
    return units, ancestors
