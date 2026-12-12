"""Test again the gross-pathology calls that IMPC supplies without a statistical test, and rewrite pipeline/frozen/pathology_calls.tsv.

Needed once per IMPC release. Every per-animal gross-pathology record (mutants and controls; 1.8 million, 127 MB, about one hour)
is read from the IMPC experiment core into --raw, centre by centre; a finished part is not asked for again. The release named by
https://www.mousephenotype.org/data/release.json has to be the one of the manifest before and after the reading.

    target   a gene-term finding of the adult pipelines that rests only on gross-pathology calls supplied without a test
    test     one-sided Fisher exact test at the sex IMPC registered the call for, against the control animals of the same
             centre, pipeline, parameter and sex, over all test dates
    level    P < 0.0001, the level IMPC uses for its continuous and categorical analyses
    size     at least 4 mutants, and more than 60 controls (more than 30 for a sex-specific organ)
    verdict  significant when any registered sex passes, not_significant when every registered sex was judged and none passes,
             undecided otherwise: a sex whose numbers fall short leaves the finding unjudged

A finding whose verdict is not_significant loses its basis and makes no card. A finding left undecided keeps its card, which the
page does not show. An animal has the finding when the term or a narrower one (MP ontology, is_a) was recorded for it.

The rules are those of TSUGIITO-experiments 20261207-01, decided by the author on 2026-12-07, unchanged. No randomness.

python pipeline/refresh/pathology_calls.py --data-root DATA --raw RAW/pathology_<release> [--out pipeline/frozen/pathology_calls.tsv]
"""
import argparse
import csv
import datetime
import gzip
import json
import re
import time
import urllib.parse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from math import exp, lgamma
from pathlib import Path

from common import FROZEN, TABLES, ask, write_table
from inputs import input_path, input_version

RELEASE = "https://www.mousephenotype.org/data/release.json"
SOLR = "https://www.ebi.ac.uk/mi/impc/solr/experiment/select"
QUERY = 'procedure_name:"Gross Pathology and Tissue Collection" AND observation_type:(ontological OR categorical)'
FIELDS = [
    "id", "external_sample_id", "specimen_id", "phenotyping_center", "gene_accession_id", "gene_symbol",
    "allele_symbol", "colony_id", "zygosity", "sex", "biological_sample_group", "strain_accession_id",
    "life_stage_name", "pipeline_stable_id", "procedure_stable_id", "parameter_stable_id", "parameter_name",
    "observation_type", "date_of_experiment", "age_in_weeks", "sub_term_id", "sub_term_name", "category",
]
ROWS = 10000
SPLIT_ABOVE = 150000  # a centre with more records is read in parts, by sex and sample group
WORKERS = 6
UNTESTED = "Supplied as data"
PATHOLOGY = "Gross Pathology and Tissue Collection"
LEVEL = 1e-4
MIN_MUTANTS = 4
MIN_CONTROLS = 60
MIN_CONTROLS_SEX_SPECIFIC = 30
# organs only one sex has, for which the release notes ask for more than 30 controls instead of more than 60
SEX_SPECIFIC = {"Testes", "Epididymis", "Seminal vesicle", "Prostate", "Ovary", "Uterus", "Vagina",
                "Mammary gland", "Clitoral gland", "Preputial gland", "Oviduct", "Cervix"}
COLUMNS = ("zygosity", "mgi_id", "symbol", "mp_term_id", "mp_term_name", "status", "sex", "parameter_name",
          "p_one_sided", "mutants", "affected", "controls", "controls_affected")
HEADER = (
    "# The verdict of each IMPC gross-pathology call of release {release} that was supplied without a statistical test, for the "
    "findings that rest on such calls alone. One-sided Fisher exact test at the sex IMPC registered the call for, against the "
    "wild-type animals of the same centre, pipeline, parameter and sex, over all test dates; P < 0.0001; at least 4 mutants and "
    "more than 60 controls (more than 30 for a sex-specific organ). `significant` where any registered sex passes, "
    "`not_significant` where every registered sex was judged and none passes, `undecided` otherwise, which includes a finding "
    "whose other registered sex has too few animals, so an undecided row can carry a P of its own. The columns after the status "
    "are the group that decided it: the smallest P where one was computed, otherwise the largest group of animals. Per-animal "
    "records read from the IMPC API on {read} by pipeline/refresh/pathology_calls.py.")

# The same adult filter as pipeline/phenotypes.py (adult()).
EMBRYO_PROCEDURE = re.compile(r"_(?:EV[LMOP]|GE[LMOP]|GP[LMOP]|EMA|EMB|EMO)_")
EMBRYO_AGE = re.compile(r"\bE\d+(?:\.\d+)?\b")
EXCLUDED_NAME = re.compile(r"embry|late[ _-]*adult", re.I)


def is_adult(row):
    names = row["pipeline_name"] + " " + row["procedure_name"]
    return not (
        EXCLUDED_NAME.search(names)
        or EMBRYO_PROCEDURE.search(row["procedure_stable_id"])
        or EMBRYO_AGE.search(row["procedure_name"])
    )


def ontology(path):
    """(aliases, children) of mp.obo; aliases map an alt_id to the primary id."""
    aliases, children, term = {}, defaultdict(set), None
    with open(path, encoding="utf-8") as stream:
        for line in stream:
            line = line.rstrip("\n")
            if line.startswith("["):
                term = None
            elif line.startswith("id: MP:"):
                term = line[4:]
            elif term and line.startswith("alt_id: "):
                aliases[line[8:]] = term
            elif term and line.startswith("is_a: MP:"):
                children[line[6:16]].add(term)
    return aliases, children


def descendants(term, children):
    """The term and every narrower term."""
    found, stack = {term}, [term]
    while stack:
        new = children.get(stack.pop(), set()) - found
        found |= new
        stack.extend(new)
    return frozenset(found)


def log_choose(n, k):
    return lgamma(n + 1) - lgamma(k + 1) - lgamma(n - k + 1)


def fisher_greater(a, n1, b, n2):
    """One-sided Fisher exact P that mutants (a of n1) have the finding more often than controls (b of n2)."""
    if n1 == 0:
        return 1.0
    total, hits = n1 + n2, a + b
    low, high = a, min(hits, n1)
    if low > high:
        return 1.0
    terms = [log_choose(hits, x) + log_choose(total - hits, n1 - x) - log_choose(total, n1) for x in range(low, high + 1)]
    top = max(terms)
    return min(1.0, exp(top) * sum(exp(term - top) for term in terms))



# --- reading the records ---------------------------------------------------------------------------------------------------------

def query(**params):
    return json.loads(ask(f"{SOLR}?{urllib.parse.urlencode({'q': QUERY, 'wt': 'json', **params})}", timeout=600, tries=6))


def count(**params):
    return query(rows=0, **params)["response"]["numFound"]


def partitions():
    """[(file name, filter, records)], each centre whole or, when large, by sex and sample group."""
    values = query(rows=0, **{"facet": "true", "facet.field": "phenotyping_center", "facet.limit": -1,
                              "facet.mincount": 1})["facet_counts"]["facet_fields"]["phenotyping_center"]
    parts = []
    for centre, n in zip(values[::2], values[1::2]):
        name, centre_filter = re.sub(r"[^\w-]", "_", centre), f'phenotyping_center:"{centre}"'
        if n <= SPLIT_ABOVE:
            parts.append((name, centre_filter, n))
            continue
        for sex, sex_filter in (("female", "sex:female"), ("male", "sex:male"), ("other", "-sex:(female OR male)")):
            for group in ("experimental", "control"):
                part = f"{centre_filter} AND biological_sample_group:{group} AND {sex_filter}"
                if size := count(fq=part):
                    parts.append((f"{name}_{sex}_{group}", part, size))
    return parts


def cell(value):
    return "|".join(map(str, value)) if isinstance(value, list) else "" if value is None else str(value)


def download(raw, name, part, expected):
    """One part, paged with a cursor sorted by the unique key, so it is complete and has no duplicates."""
    path = raw / f"{name}.tsv.gz"
    if path.exists():
        return
    cursor, written, temporary = "*", 0, path.with_suffix(".part")
    with gzip.open(temporary, "wt", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(FIELDS)
        while True:
            answer = query(fq=part, fl=",".join(FIELDS), rows=ROWS, sort="id asc", cursorMark=cursor)
            docs = answer["response"]["docs"]
            writer.writerows([[cell(doc.get(field)) for field in FIELDS] for doc in docs])
            written += len(docs)
            if answer["nextCursorMark"] == cursor:
                break
            cursor = answer["nextCursorMark"]
    if written != expected:
        raise SystemExit(f"{name}: {written:,} records read, {expected:,} counted")
    temporary.replace(path)
    print(f"{datetime.datetime.now():%H:%M} {name}: {written:,} records", flush=True)


def check_release(release):
    served = json.loads(ask(RELEASE))["dataReleaseVersion"]
    if served != release:
        raise SystemExit(f"IMPC serves release {served}, the manifest names {release}")


def read_records(raw, release):
    """Read every record into `raw` unless that was done. Returns the day of the reading."""
    day = raw / "downloaded_on.txt"
    if not day.exists():
        raw.mkdir(parents=True, exist_ok=True)
        check_release(release)
        parts, total = partitions(), count()
        if sum(n for *_, n in parts) != total:
            raise SystemExit(f"the parts hold {sum(n for *_, n in parts):,} records, the query {total:,}")
        print(f"{len(parts)} parts, {total:,} records", flush=True)
        parts.sort(key=lambda part: -part[2])  # the slowest parts start early
        with ThreadPoolExecutor(WORKERS) as pool:
            list(pool.map(lambda part: download(raw, *part), parts))
        check_release(release)
        day.write_text(datetime.date.today().isoformat() + "\n", encoding="utf-8")
    return day.read_text(encoding="utf-8").strip()


# --- the test --------------------------------------------------------------------------------------------------------------------

def animals(raw, aliases):
    """(mutant groups, control pools), each {key: {animal: the MP terms recorded for it}}."""
    mutants, controls = defaultdict(lambda: defaultdict(set)), defaultdict(lambda: defaultdict(set))
    for path in sorted(raw.glob("*.tsv.gz")):
        with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream, delimiter="\t"):
                terms = {aliases.get(term, term) for term in row["sub_term_id"].split("|") if term.startswith("MP:")}
                where = row["pipeline_stable_id"], row["parameter_stable_id"], row["sex"]
                if row["biological_sample_group"] == "experimental":
                    group = mutants[row["colony_id"], row["zygosity"], *where]
                else:
                    group = controls[row["phenotyping_center"], *where]
                group[row["specimen_id"] or row["external_sample_id"]].update(terms)
    return mutants, controls


def untested_calls(path, aliases):
    """{(zygosity, gene, term): its adult pathology calls} of the findings no statistical test stands behind."""
    tested, calls = set(), defaultdict(list)
    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if not (row["resource_name"] == "IMPC" and row["marker_accession_id"].startswith("MGI:")
                    and row["mp_term_id"].startswith("MP:") and is_adult(row)):
                continue
            unit = row["zygosity"], row["marker_accession_id"], aliases.get(row["mp_term_id"], row["mp_term_id"])
            if row["statistical_method"] != UNTESTED:
                tested.add(unit)
            elif row["procedure_name"] == PATHOLOGY:
                calls[unit].append(row)
    return {unit: rows for unit, rows in calls.items() if unit not in tested}


def affected(group, wanted):
    return sum(1 for terms in group.values() if terms & wanted)


def verdicts(calls, mutants, controls, children):
    """One row per finding: its status and the group of animals that decided it."""
    table = []
    for (zygosity, gene, term), rows in sorted(calls.items()):
        wanted, groups = descendants(term, children), []
        for row in rows:
            where = row["pipeline_stable_id"], row["parameter_stable_id"], row["sex"]
            mutant = mutants.get((row["colony_id"], row["zygosity"], *where), {})
            control = controls.get((row["phenotyping_center"], *where), {})
            a, n1, b, n2 = affected(mutant, wanted), len(mutant), affected(control, wanted), len(control)
            enough = n1 >= MIN_MUTANTS and n2 > (
                MIN_CONTROLS_SEX_SPECIFIC if row["parameter_name"] in SEX_SPECIFIC else MIN_CONTROLS)
            groups.append((fisher_greater(a, n1, b, n2) if enough else None, n1, a, n2, b, row))
        judged = [group for group in groups if group[0] is not None]
        if judged:
            p, n1, a, n2, b, row = min(judged, key=lambda group: group[0])
            status = "significant" if p < LEVEL else "not_significant" if len(judged) == len(groups) else "undecided"
        else:
            p, n1, a, n2, b, row = max(groups, key=lambda group: group[1])
            status = "undecided"
        table.append([zygosity, gene, row["marker_symbol"], term, row["mp_term_name"], status, row["sex"],
                      row["parameter_name"], "" if p is None else f"{p:.3g}", n1, a, n2, b])
    return table


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--ontology", type=Path, default=TABLES / "mp.obo")
    parser.add_argument("--out", type=Path, default=FROZEN / "pathology_calls.tsv")
    args = parser.parse_args()
    release = input_version("impc_assertions")
    read = read_records(args.raw, release)
    aliases, children = ontology(args.ontology)
    calls = untested_calls(input_path(args.data_root, "impc_assertions"), aliases)
    table = verdicts(calls, *animals(args.raw, aliases), children)
    write_table(args.out, HEADER.format(release=release, read=read), COLUMNS, table)
    for status, n in Counter(row[5] for row in table).most_common():
        print(f"  {status}: {n:,}")


if __name__ == "__main__":
    main()
