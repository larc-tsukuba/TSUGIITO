"""Convert precomputed hypothesis cards to ranked JSONL records."""

import csv
import gzip
import json
import re
from collections import defaultdict

from tsugiito import io_handler
from tsugiito.hypothesis_builder import attach_sources, rank_cards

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
    "活性化": "Activation", "抑制": "Inhibition", "整合": "Consistent",
    "不整合": "Inconsistent", "判定しない": "Not assessed",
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
            groups[term].append(card)
    # the release ranking (tsugiito.hypothesis_builder.rank_cards); the web builder ranks the cards again after the
    # directed-card audit, which can remove a directed relation
    for cards in groups.values():
        yield from rank_cards(cards)
