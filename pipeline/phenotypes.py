"""Classify adult homozygous IMPC assertions with eligible MGI literature."""

import mmap
import re
import zlib
from collections import defaultdict
from functools import cache

import pandas as pd

from tables import obo, rows, pair_key, pmids, records

ROOT_TERM = "MP:0000001"
GENE = "marker_accession_id"
TERM = "mp_term_id"
NAMES = ["pipeline_name", "procedure_name"]
PROCEDURE = "procedure_stable_id"
ORIGINS = ("Spontaneous", "Chemically induced", "Targeted", "Endonuclease-mediated")
CHUNK = 150_000


def adult(frame):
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
    return frame.zygosity.eq("homozygote") & ~(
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


def load_literature(data_root, markers, aliases, current, frozen):
    base = data_root / "phenotype/mgi/raw"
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


def classify_assertions(data_root, ontology_path, literature, frozen):
    aliases, names, top, ancestors = ontology(ontology_path)
    opposite = defaultdict(set)
    pairs = pd.read_parquet(
        frozen / "opposite_terms.parquet", columns=["increased_id", "decreased_id"]
    )
    for a, b in pairs.itertuples(index=False, name=None):
        opposite[a].add(b)
        opposite[b].add(a)
    assertions = (
        data_root
        / "phenotype/impc/raw/release-25.0/genotype-phenotype-assertions-ALL.csv.gz"
    )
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
                adult(chunk)
                & chunk[GENE].str.startswith("MGI:")
                & chunk[TERM].str.startswith("MP:")
                & chunk.resource_name.eq("IMPC")
            ]
        )
    calls = pd.concat(parts, ignore_index=True)
    calls[TERM] = calls[TERM].replace(aliases)
    units = calls.groupby([GENE, TERM], sort=True).marker_symbol.first().reset_index()
    units["group"] = classify(units, literature, opposite, ancestors, names)
    units["organ_ids"] = units[TERM].map(
        lambda term: "|".join(sorted(ancestors(term) & top))
    )
    units["mp_term_name"] = units[TERM].map(names).fillna(units[TERM])
    return units, ancestors
