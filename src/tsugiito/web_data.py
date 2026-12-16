"""The files the web page fetches: a light index of every card, one file per card for the rest, and the text
every card shares.

To draw its tables, to search and to rank, the page needs a few fields of each card: the two genes, the
phenotype, the score, the rank and the relation types with their weights. The evidence texts, the hypothesis,
the MGI reports and the experiments are read only when a reader opens one card, and a reader opens a handful.
Splitting the data that way is what keeps the first load small: the index of all seven card sets is a fraction
of the cards themselves, and a card costs a few kilobytes when it is opened.

The index keeps a reduced `linking_evidence` (the type, its weight, whether it was counted, and for the three
directed types the text the pictogram's direction is read from), so the page draws its relation column from the
index alone and reads the same field in full once the card is opened.

What the split drops is what the page never reads: the sentence of each cross, which is its parts joined, the
four outcomes every cross lists, which are the same text on every card and are kept once in the shared file,
and the repository URL of each strain, which the page builds from the strain itself. The complete cards stay in
the pipeline output, which is what a release deposits.
"""

import hashlib
import json
from pathlib import Path

from tsugiito.hypothesis_builder import OUTCOME_PATTERNS, RESEARCH_QUESTIONS, strain_snapshot_date

# fields a card needs only when it is opened, or not at all on the page; everything else stays in the index.
# The last four are read by no part of the page today: they are kept with the card so that the data stays
# complete, and a field moved here that the tables turn out to need would show as a card drawn without it.
DETAIL_FIELDS = ("supportive_evidence", "known_evidence", "linking_evidence", "known_reports", "source_alleles", "structure", "designs", "prediction",
                 "research_question", "relation", "audit", "structure_type", "evidence_strength",
                 "unknown_group", "relation_count", "mechanism")
# the pictogram of these types is drawn from the direction in the evidence text, so the index keeps that text
GLYPH_TEXT = ("Direct relation", "Ligand–receptor", "Transcriptional regulation")
# the outcomes every cross lists, stored once instead of on each card
SHARED_OUTCOMES = "cross"


def shared_text():
    """The text every card shares: the four outcomes of a cross, the question each relation type asks, and the
    day IMSR was read, which the page shows beside the strains it names."""
    return {"outcomes": {SHARED_OUTCOMES: [{"sign": sign, "outcome": outcome, "interpretation": reading}
                                           for sign, outcome, reading in OUTCOME_PATTERNS]},
            "research_questions": dict(RESEARCH_QUESTIONS),
            "imsr_read": strain_snapshot_date()}


def index_evidence(card):
    """`linking_evidence` as the tables need it: the type, its weight and, for the directed types, the text."""
    reduced = []
    for entry in card.get("linking_evidence", []):
        item = {"type": entry["type"]}
        if "weight" in entry:
            item["weight"] = entry["weight"]
        if "counted" in entry:
            item["counted"] = entry["counted"]
        if entry["type"] in GLYPH_TEXT:
            item["text"] = entry.get("text", "")
        reduced.append(item)
    return reduced


def index_of(card):
    """The card as the tables, the search and the ranking read it."""
    light = {key: value for key, value in card.items() if key not in DETAIL_FIELDS}
    # Let both search views filter before the per-card details are fetched.
    if card.get("known_reports") and not card.get("variant_types"):
        light["report_types"] = list(card["known_reports"])
    if "linking_evidence" in card:
        light["linking_evidence"] = index_evidence(card)
    return light


def detail_of(card, shared=None):
    """The fields a card needs when it is opened, without what the page can do without."""
    shared = shared if shared is not None else shared_text()["outcomes"][SHARED_OUTCOMES]
    detail = {key: card[key] for key in DETAIL_FIELDS if key in card}
    if card.get("variant_types"):
        # Regenerating designs must not replace the reported allele with a null model.
        detail.update(designs=[], prediction="")
    detail.pop("research_question", None)  # the same question for every card of a relation type
    if "designs" in detail:
        detail["designs"] = [{"parts": [part if isinstance(part, str) else strain_free(part)
                                        for part in design["parts"]],
                              "outcomes": SHARED_OUTCOMES if design["outcomes"] == shared else design["outcomes"]}
                             for design in detail["designs"]]
    return detail


def strain_free(mouse):
    """One mouse of a cross without the repository URL of each strain, which the page builds itself."""
    strains = [{key: value for key, value in strain.items() if key != "url"} for strain in mouse.get("strains", [])]
    return {**mouse, "strains": strains} if strains else dict(mouse)


def merge(index_card, detail, text):
    """The card as the page sees it: the index, the detail and the shared text put back together. The page does
    the same, so this is what the tests compare with the card the pipeline wrote."""
    card = {**index_card, **detail}
    card.pop("report_types", None)
    card["research_question"] = text["research_questions"].get(card.get("top_relation"), "")
    if "designs" in card:
        card["designs"] = [{"cross": "".join(part if isinstance(part, str) else part["label"]
                                             for part in design["parts"]),
                            "parts": design["parts"],
                            "outcomes": (text["outcomes"][design["outcomes"]]
                                         if isinstance(design["outcomes"], str) else design["outcomes"])}
                           for design in card["designs"]]
    return card


def read_web_data(directory, name="cards"):
    """The cards of one set as the page reads them, from the files in `directory`. A release is verified with
    this: two builds of the same cards write the same files, and the digest in the manifest says so in one line."""
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    text = json.loads((directory / manifest["text"]).read_text(encoding="utf-8"))
    index = json.loads((directory / f"{name}_index.json").read_text(encoding="utf-8"))
    cards = []
    for light in index:
        detail = json.loads((directory / card_path(light["card_id"])).read_text(encoding="utf-8"))
        cards.append(merge(light, detail, text))
    return manifest, cards


def card_path(card_id):
    """Where the detail of a card is written: a directory per thousand cards of a set (details/A00/A000001.json)."""
    return f"details/{card_id[:3]}/{card_id}.json"


def write_web_data(sets, out, built):
    """Write the index of each card set, the detail of every card, the shared text and the manifest.

    `sets` maps the name of a set ("cards", "cards_het", ...) to its cards in release order; `built` is the day
    the data was built, which the manifest carries. Returns the counts and bytes written, for the record.
    """
    out = Path(out)
    text = shared_text()
    shared = text["outcomes"][SHARED_OUTCOMES]
    written = {"cards": 0, "index bytes": 0, "detail bytes": 0, "files": 0}
    # one digest over everything the page fetches, in the order it is written: it identifies a build of the web
    # data, and two builds of the same cards give the same digest, whatever day they were built on
    digest = hashlib.sha256()
    manifest = {"built": built, "digest": "", "version": "", "text": "card_text.json", "details": "details",
                "sets": []}
    for name, cards in sets.items():
        index = [index_of(card) for card in cards]
        encoded = json.dumps(index, ensure_ascii=False, separators=(",", ":")) + "\n"
        (out / f"{name}_index.json").write_bytes(encoded.encode("utf-8"))
        digest.update(name.encode("utf-8"))
        digest.update(encoded.encode("utf-8"))
        written["index bytes"] += len(encoded.encode("utf-8"))
        manifest["sets"].append({"name": name, "index": f"{name}_index.json", "cards": len(cards)})
        for card in cards:
            path = out / card_path(card["card_id"])
            path.parent.mkdir(parents=True, exist_ok=True)
            body = json.dumps(detail_of(card, shared), ensure_ascii=False, separators=(",", ":")) + "\n"
            path.write_bytes(body.encode("utf-8"))
            digest.update(card["card_id"].encode("utf-8"))
            digest.update(body.encode("utf-8"))
            written["detail bytes"] += len(body.encode("utf-8"))
            written["cards"] += 1
    body = json.dumps(text, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"
    (out / "card_text.json").write_bytes(body.encode("utf-8"))
    digest.update(body.encode("utf-8"))
    # the index, the details and the text of one build belong together: the page asks for every file with this
    # version, so a cached file of an older build is never read beside a newer index
    manifest["digest"] = digest.hexdigest()
    manifest["version"] = manifest["digest"][:12]
    (out / "manifest.json").write_bytes(
        (json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8"))
    written["files"] = written["cards"] + len(sets) + 2
    return written
