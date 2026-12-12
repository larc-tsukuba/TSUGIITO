"""The split of the cards into the files the page fetches: the page sees every card exactly as before."""

import copy
import json
import re
from pathlib import Path

import pytest

from tsugiito.hypothesis_builder import RESEARCH_QUESTIONS, strain_snapshot_date
from tsugiito.web_data import (DETAIL_FIELDS, GLYPH_TEXT, card_path, detail_of, index_of, merge, shared_text,
                               strain_free, write_web_data)

FIXTURE = Path(__file__).parent.parent / "pipeline" / "fixtures" / "expected_cards.json"


@pytest.fixture(scope="module")
def cards():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def projected(card):
    """The card without the one field the page never reads: the repository URL of each strain."""
    card = copy.deepcopy(card)
    for design in card.get("designs") or []:
        design["parts"] = [part if isinstance(part, str) else strain_free(part) for part in design["parts"]]
    return card


def test_every_card_comes_back_from_its_index_its_detail_and_the_shared_text(cards):
    text = shared_text()
    assert cards, "the fixture holds no cards"
    for card in cards:
        assert merge(index_of(card), detail_of(card), text) == projected(card), card["card_id"]


def test_the_index_leaves_the_heavy_fields_to_the_detail(cards):
    for card in cards:
        light = index_of(card)
        for field in DETAIL_FIELDS:
            if field == "linking_evidence":
                continue
            assert field not in light, f"{card['card_id']} keeps {field} in its index"
        for entry, full in zip(light["linking_evidence"], card["linking_evidence"]):
            assert entry["type"] == full["type"]
            # the pictogram of a directed type is drawn from the text, so the index keeps that text and no other
            assert ("text" in entry) == (full["type"] in GLYPH_TEXT)
            assert "pmids" not in entry and "databases" not in entry


def test_the_shared_text_holds_one_question_per_relation_type_and_the_outcomes_of_a_cross():
    text = shared_text()
    assert text["research_questions"] == RESEARCH_QUESTIONS
    outcomes = text["outcomes"]["cross"]
    assert [entry["sign"] for entry in outcomes] == ["up", "same", "back", "only"]
    assert outcomes[3]["interpretation"] == "Synthetic phenotype, possibly due to functional redundancy"
    # the page shows this day beside the strains it names, and it comes from the strain table itself
    assert text["imsr_read"] == strain_snapshot_date()
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", text["imsr_read"])


def test_a_card_is_written_to_its_own_file_and_the_manifest_names_the_build(tmp_path, cards):
    written = write_web_data({"cards": cards}, tmp_path, built="2026-12-07")
    assert written["cards"] == len(cards)
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["built"] == "2026-12-07" and len(manifest["version"]) == 12
    assert manifest["sets"] == [{"name": "cards", "index": "cards_index.json", "cards": len(cards)}]
    index = json.loads((tmp_path / "cards_index.json").read_text(encoding="utf-8"))
    text = json.loads((tmp_path / manifest["text"]).read_text(encoding="utf-8"))
    assert len(index) == len(cards)
    for light, card in zip(index, cards):
        path = tmp_path / card_path(card["card_id"])
        # a directory per thousand cards of a set, so that no directory holds tens of thousands of files
        assert path.parent.name == card["card_id"][:3]
        detail = json.loads(path.read_text(encoding="utf-8"))
        assert merge(light, detail, text) == projected(card), card["card_id"]


def test_the_version_changes_with_the_data_so_that_a_cached_file_is_not_read_beside_a_new_index(tmp_path, cards):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    write_web_data({"cards": cards}, tmp_path / "a", built="2026-12-07")
    changed = copy.deepcopy(cards)
    changed[0]["mp_term_name"] = "a different phenotype"
    write_web_data({"cards": changed}, tmp_path / "b", built="2026-12-07")
    versions = [json.loads((tmp_path / name / "manifest.json").read_text(encoding="utf-8"))["version"]
                for name in ("a", "b")]
    assert versions[0] != versions[1]
