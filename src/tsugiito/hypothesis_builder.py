"""Convert precomputed hypothesis cards to ranked JSONL records."""

import csv
import gzip
import json
import re
from collections import defaultdict
from functools import lru_cache
from itertools import combinations
from pathlib import Path

from . import io_handler

RELATION_ORDER = (
    "Direct relation", "Curated path", "Ligand–receptor", "Transcriptional regulation", "Protein family",
    "Shared GO-MF", "Shared GO-CC", "Shared pathway", "Protein complex", "Physical interaction",
    "Experimental protein links", "Co-expression",
)
# a protein complex, a physical interaction and an experimental STRING link are counted as one type: they record
# the same kind of evidence, proteins that bind
COUNTED_AS = {"Protein complex": "Physical interaction", "Experimental protein links": "Physical interaction"}


def count_types(types):
    """Number of relation types of a card, with the types of COUNTED_AS counted as one."""
    return len({COUNTED_AS.get(t, t) for t in set(types).intersection(RELATION_ORDER)})


def strength_sum(strengths):
    """Sum of the percentiles of a card's relation types; types counted as one add the larger percentile once."""
    best = {}
    for kind in RELATION_ORDER:
        if kind in strengths:
            group = COUNTED_AS.get(kind, kind)
            best[group] = max(strengths[kind], best.get(group, 0.0))
    return sum(best.values())


LABELS = {
    "不明": "Unknown", "想定できない": "Cannot infer", "並列": "Parallel",
    "活性化": "Activation", "抑制": "Inhibition",
}

LINES = re.compile(r"<br\s*/?>", re.IGNORECASE)

EVIDENCE_PHRASES = (
    (r"共通用語(1)件", r"\1 shared term"),
    (r"共通用語([0-9]+)件", r"\1 shared terms"),
    (r"ほかの構成遺伝子：\s*", "other member genes: "),
    (r"(上流|下流)側の([^は]+)は([^の]+)の([^、。；]+)", r"\1 \2 is \4 of \3"),
    (r"上流(?= )", "upstream"),
    (r"下流(?= )", "downstream"),
    (r"リガンド", "ligand"),
    (r"受容体", "receptor"),
    (r"文献の共引用を含む", "includes literature co-citation"),
    (r"Ensemblのパラログ", "Ensembl paralogs"),
    (r"配列の一致率", "sequence identity "),
    (r"該当する文献注釈なし", "No relevant literature annotations"),
    (r"PMIDの記録なし", "no PMID recorded"),
    (r"年の記録なし", "year not recorded"),
    (r"（([0-9]{4})年）", r" (\1)"),
    (r"([→⊣])（([＋−])）", r"\1 (\2) "),
    (r"→（符号不明）", "→ (sign unknown) "),
    (r"〔([^〕]+)〕", r" [\1]"),
    (r"(?<=[\w)])（", " ("),
    (r"。(?=\[PMID )", ". "),
    (r"。(?=\s*$)", "."),
    (r"。\s*", "; "),
    (r"、\s*", ", "),
    (r"；\s*", "; "),
)
EVIDENCE_CHARACTERS = str.maketrans("（）＋％", "()+%")


def translate_evidence(text):
    """Translate fixed evidence templates while preserving their captured values."""
    for pattern, replacement in EVIDENCE_PHRASES:
        text = re.sub(pattern, replacement, text)
    return text.translate(EVIDENCE_CHARACTERS)
















MEASURE_TABLE = Path(__file__).resolve().parent / "data" / "continuous_measures.tsv"
PARAMETER_TABLE = Path(__file__).resolve().parent / "data" / "impc_parameters.tsv"
ALLELE_TABLE = Path(__file__).resolve().parent / "data" / "imsr_alleles.tsv"
STRAIN_TABLE = Path(__file__).resolve().parent / "data" / "imsr_strains.tsv"
NO_MOUSE = "IMSR lists no {k} mouse, so this relation cannot be tested by a cross with the strains IMSR lists."


def read_measures(path=MEASURE_TABLE):
    """{MP term: (parameter name, procedure name)} from the measure table; lines starting with # are provenance."""
    with open(path, encoding="utf-8", newline="") as handle:
        lines = [line for line in handle if not line.startswith("#")]
    return {row["mp_term_id"]: (row["parameter_name"], row["procedure_name"])
            for row in csv.DictReader(lines, delimiter="\t")}


def read_alleles(path=ALLELE_TABLE):
    """{MGI identifier: the kinds of mouse IMSR lists}; lines starting with # are provenance."""
    with open(path, encoding="utf-8", newline="") as handle:
        lines = [line for line in handle if not line.startswith("#")]
    return {row["mgi_id"]: frozenset(row["kinds"].split(",")) for row in csv.DictReader(lines, delimiter="\t")}


def read_parameters(path=PARAMETER_TABLE):
    """{(MGI identifier, MP term): (parameter name, data type)} of the call IMPC made for that gene and term;
    lines starting with # are provenance."""
    with open(path, encoding="utf-8", newline="") as handle:
        lines = [line for line in handle if not line.startswith("#")]
    return {(row["mgi_id"], row["mp_term_id"]): (row["parameter_name"], row["data_type"])
            for row in csv.DictReader(lines, delimiter="	")}


@lru_cache(maxsize=None)
def release_measures():
    return read_measures(MEASURE_TABLE)


@lru_cache(maxsize=None)
def release_parameters():
    return read_parameters(PARAMETER_TABLE)


def strain_snapshot_date(path=STRAIN_TABLE):
    """The day IMSR was read, from the provenance comment of the strain table, so that the page and the table
    cannot disagree about it: what a card says about a strain holds for that day alone."""
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if not line.startswith("#"):
                break
            if found := re.search(r"\d{4}-\d{2}-\d{2}", line):
                return found.group()
    raise ValueError(f"The provenance comment of {path} names no day")


def read_strains(path=STRAIN_TABLE):
    """{(MGI identifier, kind): the strains IMSR listed}; lines starting with # are provenance.

    Each entry holds the few strains the table names, in the order it names them, and `total`, how many strains
    of that kind the snapshot held. The difference is what a card reports as not named.
    """
    with open(path, encoding="utf-8", newline="") as handle:
        lines = [line for line in handle if not line.startswith("#")]
    strains = {}
    for row in csv.DictReader(lines, delimiter="\t"):
        entry = strains.setdefault((row["mgi_id"], row["kind"]), {"total": int(row["total"]), "strains": []})
        entry["strains"].append({"strain": row["strain"], "states": row["states"].split("|"),
                                 "repository": row["repository"], "url": row["url"]})
    return strains


@lru_cache(maxsize=None)
def release_alleles():
    return read_alleles(ALLELE_TABLE)


@lru_cache(maxsize=None)
def release_strains():
    return read_strains(STRAIN_TABLE)


def mice(card, side, kind):
    """The strains a card names for one experiment: which gene to order, of which kind, and where they are held.

    `side` is "known" or "unknown". Returns None when the gene has no strain of that kind in the snapshot, which
    is how a card says nothing rather than claiming that no mouse exists.
    """
    mgi_id = card.get(f"{side}_mgi")
    entry = release_strains().get((mgi_id, kind))
    if entry is None:
        return None
    return {"gene": card[f"{side}_gene"], "mgi": mgi_id, "kind": kind,
            "total": entry["total"], "strains": entry["strains"]}


def measured(card):
    """What to read in the cross, as (verb, name): the IMPC parameter whose own significant call of this gene
    produced the finding, and the verb that fits it.

    Which parameter produced a call belongs to the gene and the term together, not to the term alone, so the
    gene's own one comes first. Where IMPC has no row for the pair, the term-level table of continuous
    parameters answers, and failing that the phenotype itself is named. A parameter IMPC records as a measured
    value is measured; one it scores, such as a gross-pathology observation of an organ, is scored. A card asks
    for no number where IMPC recorded none: a phenotype can be the presence of an abnormality as much as a
    value, and the cross reads it as IMPC reads it.
    """
    entry = release_parameters().get((card.get("unknown_mgi"), card.get("mp_term_id")))
    if entry:
        name, data_type = entry
        return ("measure" if data_type == "unidimensional" else "score"), name
    measure = release_measures().get(card.get("mp_term_id"))
    if measure:
        return "measure", measure[0]
    return "score", card["mp_term_name"]


def carrier(card):
    """The mouse the researcher already has: the underexplored gene in the zygosity IMPC recorded."""
    if card.get("unknown_zygosity") == "heterozygote":
        return f"heterozygous {card['unknown_gene']} knockout"
    return f"{card['unknown_gene']} knockout"


def genotype(gene, kind, het=False):
    """The genotype in the short form a reader can scan: Maf +/-, Irf4 -/-, Irf4 fl/fl, Tg(Maf).

    The gene symbol carries the alleles, as MGI writes an allele symbol (nomenclature rules 3.1.2 and 3.1.3:
    the mutant symbol and the wild-type + are superscripts of the gene symbol); the web page sets the symbol
    in italics and raises the alleles. A transgene is a random insertion and not an allele of the gene, so it
    takes the form MGI gives it (rule 4.1) and no italics.
    """
    if kind == "null":
        return f"{gene} +/−" if het else f"{gene} −/−"
    if kind == "conditional":
        return f"{gene} fl/fl"
    return f"Tg({gene})"


def mouse(card, side, kind, het=False):
    """One mouse of a cross: its genotype, the IMSR page of its gene, and the strains the snapshot named."""
    mgi_id = card.get(f"{side}_mgi")
    entry = release_strains().get((mgi_id, kind))
    return {"label": genotype(card[f"{side}_gene"], kind, het), "mgi": mgi_id,
            "strains": entry["strains"] if entry else [], "total": entry["total"] if entry else 0}


def known_het(card):
    """Whether the known gene keeps one working copy in the cross: the zygosity its phenotype was reported in.

    `known_reports` holds the MGI reports of the card's phenotype by the genotype each was made in, so a
    phenotype reported in homozygotes is compared in homozygotes and one reported only in heterozygotes is
    compared in heterozygotes: the cross then asks what the evidence the card cites actually recorded. A report
    in a hemizygote or in a conditional knockout names no zygosity this cross can set, so those keep the
    zygosity of the underexplored gene, as before.

    The same null strain is ordered either way, because IMSR records the kind of mouse and not the zygosity
    (`release_strains` is keyed by kind): this decides which littermates to compare, not which mouse to order.

    A card without the field at all is one of the sets of groups 1 and 2, which are built from the homozygous
    literature alone (the `Homozygote` class of pipeline/build.py), so the known gene is homozygous there. The
    cards of groups 3 to 5 get `known_reports` after `build-web` has run, and the pipeline recomputes their
    designs once it has been added.
    """
    reports = card.get("known_reports")
    if reports is None:  # groups 1 and 2: homozygous reports are the only literature behind them
        return False
    if "Homozygote" in reports:
        return False
    if "Heterozygote" in reports:
        return True
    return card.get("unknown_zygosity") == "heterozygote"


# the kinds of report that name a zygosity a cross of two whole-animal mutants can set
SETTABLE_ZYGOSITY = ("Homozygote", "Heterozygote")


def tissue_first(card):
    """Whether the tissue-limited experiment (the floxed allele and a Cre line) comes before the whole-animal
    cross.

    The experiment the cited evidence was recorded in leads. Where a paper reports the phenotype in homozygotes
    or in heterozygotes, the whole-animal cross can be made in that zygosity, so it leads. Where the papers
    report it in neither, as in a conditional knockout or a hemizygote, no whole-animal zygosity follows from
    them, and the tissue-limited experiment leads instead. The whole-animal cross stays, as the next
    experiment, since IMSR lists a knockout line for the gene either way.

    A card without `known_reports` is one of the sets of groups 1 and 2, built from the homozygous literature
    alone, so the whole-animal cross leads there; so does a card whose reports are empty, which names no
    experiment at all."""
    reports = card.get("known_reports")
    if not reports:
        return False
    return not any(kind in reports for kind in SETTABLE_ZYGOSITY)


def genotypes(card, known_kinds):
    """Which mice to cross, named after the mice IMSR lists for the known gene.

    Returns the sentence as parts (text and mice) and the word for the combined genotype. Returns None when
    IMSR lists no mouse of the known gene that the design could use.

    The sentence names the genotypes to compare and not how many generations they take: the two genes can carry
    different zygosities, and only a cross of two heterozygotes puts all of them in one litter at equal
    frequencies.
    """
    k = card["known_gene"]
    het = card.get("unknown_zygosity") == "heterozygote"
    verb, measure = measured(card)
    carrier_mouse = mouse(card, "unknown", "null", het)
    if "null" in known_kinds:
        parts = ["Cross ", carrier_mouse, " with ", mouse(card, "known", "null", known_het(card)),
                 f" and {verb} {measure} in each littermate genotype: wild type, both single mutants and the "
                 "double mutant."]
        return parts, "double mutant"
    if "conditional" in known_kinds:
        # the knockout of the known gene is limited to one tissue, so the cross is written as the four groups
        # it compares; what it tests is the function of that gene in that tissue, not in the whole animal
        return ([f"IMSR lists no global knockout line for {k}. Make tissue-limited knockout mice from ",
                 mouse(card, "known", "conditional"), " and a tissue Cre line, cross them with ",
                 carrier_mouse, f", then compare {measure} across all four groups: control, each single "
                 "mutant and the double mutant."],
                "double mutant")
    return None


# relation types that get an experiment: those where a cross answers the question the relation itself raises
DESIGN_RELATIONS = ("Protein family", "Protein complex", "Physical interaction", "Experimental protein links",
                    "Direct relation", "Ligand–receptor", "Transcriptional regulation", "Shared pathway",
                    "Co-expression")

# what a cross asks, by the relation that links the two genes. The relation decides the question, not the
# result: TSUGIITO proposes experiments and does not say how likely each outcome is.
RESEARCH_QUESTIONS = {
    "Protein family": "Is there functional redundancy between the two genes?",
    "Protein complex": "Do the two genes act together as members of one complex?",
    "Physical interaction": "Does the interaction between the two proteins contribute to the phenotype of the "
                            "animal?",
    "Experimental protein links": "Does the experimental link between the two proteins contribute to the "
                                  "phenotype of the animal?",
    "Ligand–receptor": "Do the two genes control the phenotype through the same signalling axis?",
    "Transcriptional regulation": "Does the transcriptional control of one gene by the other contribute to the "
                                  "phenotype?",
    "Direct relation": "Does the recorded relation between the two genes contribute to the phenotype?",
    "Shared pathway": "Do the two genes contribute to the phenotype through a shared pathway?",
    "Co-expression": "Do the two co-expressed genes functionally interact to regulate the phenotype?",
}

# The patterns a measured value could fall into, with the readings each one would be consistent with. The list
# is the same on every card, because the relation decides what a cross asks and not how likely an outcome is.
# The four are examples rather than a complete or exclusive classification: synergy is read against an additive
# expectation on a chosen scale, and a value close to a single mutant does not by itself establish masking.
# Every reading is a hypothesis to test, never a result.
OUTCOME_PATTERNS = (
    ("up", "Stronger than both single mutants", "Additivity or synergy"),
    ("same", "Similar to one or both single mutants", "Masking epistasis or a shared functional mechanism"),
    ("back", "Closer to wild type than both single mutants", "Suppression or opposing effects"),
    ("only", "Abnormal only in the double mutant", "Synthetic phenotype, possibly due to functional redundancy"),
)


def design_relation(card):
    """The relation type the crosses of a card are written for. Every card linked by a type that gets an
    experiment carries one, whatever its top relation: the top relation where it gets an experiment, otherwise
    the first such type of RELATION_ORDER on the card. None for a card linked only by shared GO terms (or by
    nothing that is counted), which gets no experiment."""
    top = card.get("top_relation")
    if "linking_evidence" not in card:  # a card given by its top relation alone
        return top if top in DESIGN_RELATIONS else None
    types = {item["type"] for item in card["linking_evidence"]}
    if top in DESIGN_RELATIONS and top in types:
        return top
    return next((kind for kind in RELATION_ORDER if kind in DESIGN_RELATIONS and kind in types), None)


def outcome_patterns(card):
    """The patterns the measured values could fall into, as (sign, outcome, interpretation). None for the
    cards that get no experiment."""
    if design_relation(card) is None:
        return None
    return list(OUTCOME_PATTERNS)


# a single signed edge as recorded in the `structure` field, for example "Nfe2l2 → (+) Maf"
DIRECTED_EDGE = re.compile(r"(\S+?)\s*([→⊣])\s*\(([+−])\)\s*(\S+)")


def downstream(card):
    """The gene the relation points at, when the card's relation has a direction between its two genes."""
    if design_relation(card) not in DIRECTED:
        return None
    match = DIRECTED_EDGE.fullmatch(card.get("structure", "").strip())
    if match and {match[1], match[4]} == {card["unknown_gene"], card["known_gene"]}:
        return match[4]
    return None


def in_one_tissue(card, double):
    """A second experiment, where the known gene is removed only in the tissue the finding appears in."""
    het = card.get("unknown_zygosity") == "heterozygote"
    verb, measure = measured(card)
    return (["Cross ", mouse(card, "unknown", "null", het), " with ", mouse(card, "known", "conditional"),
             f" and a tissue Cre line, then {verb} {measure} in the double mutant and in the tissue "
             "knockout alone."],
            [("same", f"Similar to the {double}", "Tissue-specific interaction"),
             ("none", "No further change", "No interaction in this tissue, or too few animals")])


def rescue(card, known_kinds):
    """A second experiment, where extra copies of the known gene are put back. Only for a relation that points
    at the known gene, since the point is to raise the gene the underexplored one is thought to act through."""
    k = card["known_gene"]
    if "overexpression" not in known_kinds or downstream(card) != k:
        return None
    het = card.get("unknown_zygosity") == "heterozygote"
    verb, measure = measured(card)
    return (["Cross ", mouse(card, "unknown", "null", het), " with ", mouse(card, "known", "overexpression"),
             f" and {verb} {measure}."],
            [("back", "Back towards wild type", f"Dosage dependence on {k}"),
             ("none", "Unchanged", f"No rescue by {k}, or too few animals")])


def extra_copies(card, unknown_kinds):
    """A second experiment, where the underexplored gene is raised instead of lowered. Only for a relation with
    a direction, since without one there is nothing to predict from raising the gene."""
    u, k = card["unknown_gene"], card["known_gene"]
    if "overexpression" not in unknown_kinds or design_relation(card) not in DIRECTED:
        return None
    verb, measure = measured(card)
    return (["Compare ", mouse(card, "unknown", "overexpression"),
             f" with wild type and {verb} {measure}."],
            [("back", f"Opposite to the {u} knockout", f"Dosage dependence on {u}"),
             ("none", "No change", "No gain-of-function effect, or too few animals")])


def sentence(parts):
    """The parts of a cross as plain text, for the places that carry no markup."""
    return "".join(part if isinstance(part, str) else part["label"] for part in parts)


def design(card):
    """The experiments a card proposes with the mice IMSR lists: each one short sentence naming the cross, with
    the mice as genotypes that link to IMSR, and the patterns its result could fall into. Returns None for the
    relation types the web page shows no design for.

    The first experiment crosses the two mutants. Where IMSR lists more than a knockout, further experiments
    follow: the known gene removed in one tissue, extra copies of the known gene put back, and the underexplored
    gene raised instead of lowered. A card whose known gene carries the phenotype in a conditional knockout
    alone leads with the tissue-limited experiment instead (`tissue_first`) and keeps the whole-animal cross
    next, so that the experiment the cited evidence was recorded in comes first.

    The sentence returned alongside the experiments is the first one of them.
    """
    if outcome_patterns(card) is None:  # a relation type that gets no experiment
        return None
    # a gene with no row in the table was not covered by the snapshot; the design then names no resource at all
    known_kinds = release_alleles().get(card.get("known_mgi"))
    covered = known_kinds is not None
    plan = genotypes(card, known_kinds if covered else frozenset({"null"}))
    if plan is None:
        return NO_MOUSE.format(k=card["known_gene"]), []
    parts, double = plan
    designs = [(parts, outcome_patterns(card))]
    if covered:
        unknown_kinds = release_alleles().get(card.get("unknown_mgi")) or frozenset()
        if {"null", "conditional"} <= known_kinds:
            designs.append(in_one_tissue(card, double))
            if tissue_first(card):
                # the cited evidence was recorded in a conditional knockout, so that experiment leads
                designs[0], designs[1] = designs[1], designs[0]
        designs.extend(filter(None, (rescue(card, known_kinds), extra_copies(card, unknown_kinds))))
    return sentence(designs[0][0]), [{"cross": sentence(steps), "parts": steps,
                              "outcomes": [{"sign": sign, "outcome": outcome, "interpretation": reading}
                                           for sign, outcome, reading in outcomes]}
                             for steps, outcomes in designs]




def with_experiment(card):
    """The card with the experiment its relation type implies: the question the cross asks, the crosses themselves
    and the patterns their results could fall into. The card carries no written hypothesis; the reader reads the
    evidence and the recorded relation and decides what to test."""
    # computed from the structured fields for every card, so any pipeline gives the same text
    cross, designs = design(card) or (GENERIC_PREDICTION, [])
    return dict(card, prediction=cross, designs=designs,
                research_question=RESEARCH_QUESTIONS.get(card.get("top_relation"), ""))






DIRECTED_MIDDLE_STRENGTH = 0.5  # directed relations carry the middle within-type strength (S1 Text, section 9)
# one sentence for every card: the two genes can carry different zygosities, so the text names the mutants and
# not the number of working copies each one keeps
GENERIC_PREDICTION = ("Compare the double mutant with both single mutants for departures from additive effects "
                      "on the same phenotype.")










def apply_directed_audit(cards, audit_path):
    """Apply the directed-card audit (notes/directed_audit.json): each audited card gets an `audit` record shown on
    the page; a corrected relation label replaces the database label; an audited mechanism sentence is used in the
    hypothesis; and where the cited papers do not support a directed reading, the directed relation is removed, so
    the card is ranked, worded and read as an undirected card."""
    records = json.loads(Path(audit_path).read_text(encoding="utf-8"))
    by_card = {card_id: record for record in records for card_id in record["cards"]}
    known_ids = {card["card_id"] for card in cards}
    if missing := sorted(set(by_card) - known_ids):
        raise ValueError(f"Audited cards not in the release: {', '.join(missing[:5])}")
    audited = []
    for card in cards:
        record = by_card.get(card["card_id"])
        if record is None:
            audited.append(card)
            continue
        card = dict(card, audit={key: record[key] for key in ("verdict", "directed_reading", "note", "pmids")},
                    linking_evidence=[dict(item) for item in card["linking_evidence"]])
        if record["label"]:
            for item in card["linking_evidence"]:
                if item["type"] in AUDITED:
                    item["text"] = record["label"]
        if record["directed_reading"]:
            if record["mechanism"]:
                card["mechanism"] = record["mechanism"]
        else:
            removed = [item for item in card["linking_evidence"] if item["type"] in AUDITED]
            linking = [item for item in card["linking_evidence"] if item["type"] not in AUDITED]
            present = {item["type"] for item in linking}
            card.update(
                linking_evidence=linking,
                relation_count=card["relation_count"] - len({item["type"] for item in removed}),
                evidence_strength=round(card.get("evidence_strength", 0.0)
                                        - DIRECTED_MIDDLE_STRENGTH * len({item["type"] for item in removed}), 4),
                top_relation=next((kind for kind in RELATION_ORDER if kind in present), card["top_relation"]),
                structure="Unknown", structure_type="Unknown",
                prediction=GENERIC_PREDICTION,
                designs=[],
            )
        audited.append(card)
    return audited


def evidence(text, default_type=None):
    rows = []
    for line in LINES.split(text):
        if not line.strip():
            continue
        if default_type:
            kind, details = default_type, line
        else:
            kind, separator, details = line.partition(": ")
            if not separator:
                kind, details = "Other", line
            kind = {"文献で共に引用される": "Literature co-citation"}.get(kind, kind)
        rows.append({"type": kind, "text": translate_evidence(details)})
    return rows


def mgi_id(text):
    match = re.search(r"MGI:\d+", text)
    return match[0] if match else None


def build_cards(cards_path, mp_obo):
    terms = io_handler.parse_obo_file(mp_obo)
    groups = defaultdict(list)
    with gzip.open(cards_path, "rt", encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source, delimiter="\t")
        has_strengths = "relation_strengths" in (reader.fieldnames or ())
        has_sources = "relation_sources" in (reader.fieldnames or ())
        for row in reader:
            term = row["mp_term_id"]
            linking = evidence(row["2つを結ぶ根拠"])
            if has_sources:
                attach_sources(linking, json.loads(row["relation_sources"]))
            relation_types = {item["type"] for item in linking}
            card = {
                "card_id": row["card_id"],
                "mp_term_id": term,
                "mp_term_name": terms.get(term, {}).get("name") or row["共通表現型"] or term,
                "unknown_gene": row["gap"],
                "unknown_mgi": mgi_id(row["未知"]),
                "known_gene": row["known"],
                "known_mgi": mgi_id(row["既知"]),
                "organ_ids": [value for value in row["organ_ids"].split("|") if value],
                "top_relation": row["top_relation"],
                "relation_count": count_types(relation_types),
                "structure": translate_evidence(LABELS.get(row["structure"], row["structure"])),
                "structure_type": LABELS.get(row["structure_type"], row["structure_type"]),
                "known_evidence": evidence(row["既知の根拠"], "Literature annotation"),
                "linking_evidence": linking,
                "prediction": "",
            }
            if has_strengths:
                strengths = json.loads(row["relation_strengths"])
                for item in linking:
                    if item["type"] in strengths:
                        values = strengths[item["type"]]
                        item.update(strength=values["strength"], raw=values["raw"])
                card["evidence_strength"] = round(strength_sum({
                    kind: strengths[kind]["strength"] for kind in relation_types if kind in strengths
                }), 4)
            groups[term].append(with_experiment(card))
    for cards in groups.values():
        for card in rank_cards(cards):
            yield card


# relation types with a direction (source -> target); their hypotheses name the direction
DIRECTED = ("Direct relation", "Ligand–receptor", "Transcriptional regulation")
# directed types covered by the directed-card audit (notes/directed_audit.json)
AUDITED = ("Direct relation", "Ligand–receptor")

# Matched source frequencies and full-precision log ratios, restricted to control frequency < 5%.
FOLD_TABLE = Path(__file__).resolve().parent / "data" / "evidence_folds.tsv"


def read_folds(path=FOLD_TABLE):
    """{(relation type, database): (group, log fold)} from the weight table; lines starting with # are provenance."""
    with open(path, encoding="utf-8", newline="") as handle:
        lines = [line for line in handle if not line.startswith("#")]
    return {(row["web_type"], row["database"]): (row["group"], float(row["log_fold"]))
            for row in csv.DictReader(lines, delimiter="	")}


@lru_cache(maxsize=None)
def release_folds():
    return read_folds(FOLD_TABLE)


def attach_sources(linking, sources):
    """Copy the databases and PMIDs behind each relation type (the relation_sources column) onto the linking items."""
    for item in linking:
        if item["type"] in sources:
            item.update(databases=list(sources[item["type"]]["databases"]),
                        pmids=list(sources[item["type"]]["pmids"]))
    return linking


def evidence_weight(item, folds):
    """(group, log fold) of one linking item: the largest log fold among the item's databases. An item without
    recorded databases (cards built before the databases were stored) takes the smallest log fold of its type.
    Types outside the table (HPO terms, cell types and other context rows) have no weight."""
    options = {database: value for (kind, database), value in folds.items() if kind == item["type"]}
    if not options:
        return None
    if "databases" not in item:
        return min(options.values(), key=lambda value: value[1])
    if unknown := sorted(set(item["databases"]) - options.keys()):
        raise ValueError(f"No weight for {item['type']} from {', '.join(unknown)}")
    return max((options[database] for database in item["databases"]), key=lambda value: value[1], default=None)


# The counted weights are combined by a decayed sum: sorted in decreasing order, the i-th weight (from 0) is divided
# by DECAY**i, w1 + w2/3 + w3/9 + ..., the rank-weighted sum of Lee et al. 2004 (Science 306:1555). A plain sum
# assumes independent evidence and over-counts overlapping types; D = 3 was chosen by cross-fitting on the reported
# double-mutant pairs (TSUGIITO-experiments 20261206-01) and fixed (20261206-02).
DECAY = 3.0
FAMILY_GROUP = "Protein family"
# All sets. The lowest observed positive score with <=5% of distinct matched controls passing
# (1,578 of 42,777, TSUGIITO-experiments 20261214-14, tradeoff.tsv).
DISPLAY_THRESHOLD = 1.188490


def decayed_sum(weights):
    """w1 + w2/DECAY + w3/DECAY**2 + ... over the weights sorted in decreasing order."""
    return sum(weight / DECAY ** index for index, weight in enumerate(sorted(weights, reverse=True)))


def score_evidence(card, folds=None):
    """Card score of the release ranking: the decayed sum (decayed_sum) of log(TP/FP) over the card's linking evidence.

    Evidence from the same experiments is not summed: within a group of the weight table (Physical: BioGRID,
    BioGRID human, IntAct, CORUM and STRING experiments; Protein family: InterPro and Ensembl paralogs) only the
    largest log fold counts. Groups whose evidence cites a common PMID rest on the same paper: they are joined
    (transitively) and count once, with the largest log fold. Returns the card with `evidence_score` and, on each
    weighted linking item, its `weight` and whether it is `counted` in the score."""
    folds = release_folds() if folds is None else folds
    linking = [dict(item) for item in card.get("linking_evidence", [])]
    groups = {}
    for index, item in enumerate(linking):
        weight = evidence_weight(item, folds)
        if weight is None:
            continue
        group, value = weight
        item.update(weight=round(value, 4), counted=False)
        best = groups.setdefault(group, {"weight": value, "index": index, "pmids": set()})
        if value > best["weight"]:
            best.update(weight=value, index=index)
        best["pmids"].update(item.get("pmids", ()))
    names = sorted(groups)
    parent = {name: name for name in names}

    def root(name):
        while parent[name] != name:
            name = parent[name]
        return name

    for a, b in combinations(names, 2):
        if groups[a]["pmids"] & groups[b]["pmids"]:
            parent[root(b)] = root(a)
    kept = {}
    for name in names:
        top = root(name)
        if top not in kept or groups[name]["weight"] > groups[kept[top]]["weight"]:
            kept[top] = name
    counted = []
    for name in sorted(kept.values()):
        counted.append(groups[name]["weight"])
        linking[groups[name]["index"]]["counted"] = True
    return dict(card, linking_evidence=linking, evidence_score=round(decayed_sum(counted), 6))


def display_group(card, folds=None):
    """Where a card of any set is shown: "cards" when the decayed score of its counted non-family
    evidence reaches DISPLAY_THRESHOLD, "family" when only the score with the protein-family evidence does (listed
    after the other cards of the term), None when neither does."""
    folds = release_folds() if folds is None else folds
    scored = score_evidence(card, folds)
    counted = [evidence_weight(item, folds) for item in scored["linking_evidence"] if item.get("counted")]
    nonfamily = round(decayed_sum(value for group, value in counted if group != FAMILY_GROUP), 6)
    if nonfamily >= DISPLAY_THRESHOLD - 1e-9:
        return "cards"
    if scored["evidence_score"] >= DISPLAY_THRESHOLD - 1e-9:
        return "family"
    return None


def rank_key(card):
    """Release ranking within an MP term: evidence score (score_evidence), larger first; ties are broken by the
    top relation's place in RELATION_ORDER and then by the card id."""
    priority = {relation: index for index, relation in enumerate(RELATION_ORDER)}
    return (-card["evidence_score"], priority.get(card.get("top_relation"), len(priority)), card["card_id"])


def rank_cards(cards, folds=None):
    """Cards of one MP term in release order, each with its evidence_score and rank_within_term."""
    scored = [score_evidence(card, folds) for card in cards]
    return [dict(card, rank_within_term=rank) for rank, card in enumerate(sorted(scored, key=rank_key), 1)]




def write_cards_to_stdout(cards_path, mp_obo):
    for card in build_cards(cards_path, mp_obo):
        print(json.dumps(card, ensure_ascii=False))


MP_ROOT = "MP:0000001"


def phenotype_levels(terms, term_ids):
    """For each MP term, the top-level (children of the root) and intermediate (children of a top-level term)
    ancestors, so the web page can offer three resolutions of phenotype selection; "parent" maps each
    intermediate term to the top-level term it is listed under."""
    top = {t for t, f in terms.items() if MP_ROOT in f.get("is_a", [])}
    middle = {t for t, f in terms.items() if any(parent in top for parent in f.get("is_a", []))}
    cache = {}

    def ancestors(term):
        if term not in cache:
            lineage = {term}
            for parent in terms.get(term, {}).get("is_a", []):
                if parent in terms:
                    lineage |= ancestors(parent)
            cache[term] = lineage
        return cache[term]

    levels = {}
    for term in sorted(term_ids):
        lineage = ancestors(term)
        levels[term] = {"top": sorted(top & lineage), "mid": sorted(middle & lineage)}
    used = {x for entry in levels.values() for key in ("top", "mid") for x in entry[key]}
    names = {t: terms[t].get("name", t) for t in sorted(used)}
    # The organ system an intermediate term is listed under: its first (lowest MP id) top-level ancestor,
    # the same rule the cards use for their phenotype pictogram (organ_ids[0]).
    parent = {m: sorted(top & ancestors(m))[0] for m in sorted(used) if m in middle and top & ancestors(m)}
    return {"levels": levels, "names": names, "parent": parent}


# grades of the relation statement (relation_protocol.md): a specific shared molecule or pathway, the same type of
# molecule, a shared process, or no clear link in the descriptions (shown as Specific link, Same molecule type,
# Shared process and No clear link in the descriptions)
RELATION_GRADES = ("specific", "molecule", "process", "none")
RELATION_FIELDS = ("grade", "shared_element", "k_sentence", "u_sentence", "shared_sentence", "k_quote", "u_quote",
                   "uniprot_release", "protocol", "writer", "written")


def relation_grade(record):
    """The grade of a stored statement in the current names. Statements written under protocol version 0.2 store
    the grade `class` and its sub-grade in `class_type` (molecule or process); they take the sub-grade as grade."""
    grade, class_type = record.get("grade"), record.get("class_type", "")
    if grade == "class":
        if class_type not in ("molecule", "process"):
            raise ValueError(f"Invalid class type for {record['card_id']}: {class_type!r}")
        return class_type
    if grade not in RELATION_GRADES:
        raise ValueError(f"Invalid relation grade for {record['card_id']}: {grade}")
    if class_type:
        raise ValueError(f"Invalid class type for {record['card_id']}: {class_type!r}")
    return grade


def read_accessions(path):
    """UniProt accession and source species per (gene symbol, MGI id) from a TSV with the columns
    gene, mgi, accession and source_species (the function-text table of the relation-writing step)."""
    opener = gzip.open if str(path).endswith(".gz") else open
    csv.field_size_limit(1 << 30)
    with opener(path, "rt", encoding="utf-8", newline="") as handle:
        return {(row["gene"], row["mgi"]): (row["accession"], row["source_species"])
                for row in csv.DictReader(handle, delimiter="\t") if row["accession"]}


def attach_relations(cards, relations_path, accessions=None):
    """Attach the stored relation statement of each card (one JSONL record per card_id, written under the
    relation-writing protocol) as card["relation"]; every card must have exactly one statement."""
    relations = {}
    for record in io_handler.read_jsonl(relations_path):
        if record["card_id"] in relations:
            raise ValueError(f"Duplicate relation statement: {record['card_id']}")
        relations[record["card_id"]] = dict(record, grade=relation_grade(record))
    ids = {card["card_id"] for card in cards}
    if missing := sorted(ids - relations.keys()):
        raise ValueError(f"Cards without a relation statement: {', '.join(missing[:5])}")
    if extra := sorted(relations.keys() - ids):
        raise ValueError(f"Relation statements for unknown cards: {', '.join(extra[:5])}")
    for card in cards:
        record = relations[card["card_id"]]
        relation = {key: record.get(key, "") for key in RELATION_FIELDS}
        sources = []
        for role in ("unknown", "known"):
            accession = (accessions or {}).get((card[f"{role}_gene"], card.get(f"{role}_mgi", "")))
            if accession:
                sources.append({"gene": card[f"{role}_gene"], "accession": accession[0], "species": accession[1]})
        relation["sources"] = sources
        card["relation"] = relation
    return cards


def write_hypothesis_assets(cards_path, output_dir, mp_obo, relations_path=None, accessions_path=None,
                            audit_path=None):
    groups = defaultdict(list)
    cards = list(io_handler.read_jsonl(cards_path))
    if audit_path is not None:
        cards = apply_directed_audit(cards, audit_path)
    # a card whose only counted link was removed by the audit no longer has a reason to be on the page
    cards = [card for card in cards if card.get("relation_count", 1) > 0]
    cards = [with_experiment(card) for card in cards]
    if relations_path is not None:
        accessions = read_accessions(accessions_path) if accessions_path is not None else None
        attach_relations(cards, relations_path, accessions)
    for card in cards:
        term = card["mp_term_id"]
        if not re.fullmatch(r"MP:\d{7}", term):
            raise ValueError(f"Invalid hypothesis MP term ID: {term}")
        groups[term].append(card)

    data_dir = Path(output_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    release = []
    for term, cards in sorted(groups.items()):
        # ranks are recomputed with the release rule, so stored ranks from older builds cannot disagree with it
        release.extend(rank_cards(cards))
    # the web page loads every card at once and builds its phenotype index from them
    (data_dir / "cards.json").write_text(json.dumps(release, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    terms = io_handler.parse_obo_file(mp_obo)
    (data_dir / "hypothesis_levels.json").write_text(
        json.dumps(phenotype_levels(terms, groups.keys()), ensure_ascii=False) + "\n", encoding="utf-8"
    )
