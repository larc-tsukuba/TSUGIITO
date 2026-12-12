"""The numbers in the texts, the stop conditions and the reasons for vanished cards."""

import json
import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))

import compare_builds  # noqa: E402
import page_counts  # noqa: E402
import update_report  # noqa: E402


def test_every_sentence_with_a_number_is_found_once():
    for name, sentences in yaml.safe_load((ROOT / "pipeline/config/page_counts.yaml").read_text(encoding="utf-8")).items():
        keys = {key for sentence in sentences for key in re.findall(r"\{(\w+)\}", sentence)}
        text = (ROOT / name).read_text(encoding="utf-8")
        assert page_counts.fill(text, sentences, dict.fromkeys(keys)) == text  # without values nothing changes


def test_fill():
    sentence = ["{cards} cards ({pct}%) in {strain_month}"]
    assert page_counts.fill("All 1,234 cards (9%) in December 2026.", sentence, {
        "cards": "987", "pct": "10", "strain_month": "January 2027"}) == "All 987 cards (10%) in January 2027."
    with pytest.raises(SystemExit):
        page_counts.fill("no such sentence", sentence, {})


def result(**changed):
    return {"sets": {"cards": [100, 105, 5.0]}, "vanished": 1, "vanished_pct": 1.0, "cards": [100, 105], "new_cards": 6,
            "evidence_pairs": {"Co-expression": [50, 49, -2.0], "Shared pathway": [0, 0, 0.0]}, "score_correlation": 0.99,
            "comparison_pairs_pct": 1.9, "reused_ids": [], "largest_file": "a.json", "largest_file_mb": 10.0, "changed_scores": 3,
            "unread_pct": {"strains": 0.0}, "side_tables": {"t.tsv": [10, 10, 0.0]},
            "reasons": {"MGI now reports the phenotype": 1}} | changed


@pytest.mark.parametrize(("changed", "expected"), [
    ({}, []),
    ({"sets": {"cards": [100, 111, 11.0]}}, [2]),
    ({"vanished_pct": 5.1}, [3]),
    ({"evidence_pairs": {"Co-expression": [50, 39, -22.0]}}, [4]),
    ({"evidence_pairs": {"Co-expression": [50, 0, -100.0]}}, [4]),
    ({"score_correlation": 0.94}, [5]),
    ({"comparison_pairs_pct": 2.9}, [6]),
    ({"reused_ids": ["A000001"]}, [7]),
    ({"largest_file_mb": 51.0}, [8]),
    ({"unread_pct": {"strains": 2.1}}, [9]),
    ({"side_tables": {"t.tsv": [10, 7, -30.0]}}, [9]),
])
def test_stop_conditions(changed, expected):
    limits = yaml.safe_load(compare_builds.LIMITS.read_text(encoding="utf-8"))
    assert [number for number, _ in compare_builds.stops(result(**changed), limits)] == expected


def test_reasons_have_japanese_words():
    words = yaml.safe_load((ROOT / "pipeline/config/report_ja.yaml").read_text(encoding="utf-8"))
    card = {"card_id": "M000001", "unknown_mgi": "U", "known_mgi": "K", "mp_term_id": "T"}
    genes, open_finding = {"U", "K"}, {("U", "T"): {"underexplored_annotated_gene"}}
    found = [
        compare_builds.reason(card, {}, {"U"}, (None, [])),
        compare_builds.reason(card, {}, genes, (None, [])),
        compare_builds.reason(card, {("U", "T"): {"recorded"}}, genes, (None, [])),
        compare_builds.reason(card, {("U", "T"): {"opposite_direction_only"}}, genes, (None, [])),
        compare_builds.reason(card, open_finding, genes, (None, [])),
        compare_builds.reason(card, open_finding, genes, (None, [{}])),
        compare_builds.reason(card, open_finding, genes, ("cards", [{}])),
    ]
    assert len(set(found)) == len(words["reasons"]) == 7 and set(found) == words["reasons"].keys()
    assert words["sets"].keys() == {entry["name"] for entry in json.loads(
        (ROOT / "docs/data/manifest.json").read_text(encoding="utf-8"))["sets"]}


def test_reports():
    state = {"impc": "25.0", "new_impc": False, "done": {"build": 7.0}}
    monitor = {"comparison": 1.9, "reported": 27.7}
    stopped = result(stops=[(2, "cards: 100 to 200 cards (+100%)")], unread_pct={"strains": 0.0})
    text = update_report.author_report("2027.01", stopped, monitor, state, {}, {}, [("S", "1", "2")], ["MP:1"])
    assert "条件2：cards: 100 to 200 cards" in text and "MGIがその表現型を報告した | 1" in text
    assert "6 new, 1 gone" in update_report.release_notes("2027.01", stopped, monitor, state, [])


def test_every_published_card_is_in_its_registry():
    for path in sorted((ROOT / "docs/data").glob("cards*_index.json")):
        suffix = path.name.removeprefix("cards").removesuffix("_index.json")
        lines = (ROOT / f"pipeline/frozen/card_ids{suffix}.tsv").read_text(encoding="utf-8").splitlines()[1:]
        registry = {row[5]: (row[0], row[2], row[4]) for row in (line.split("\t") for line in lines)}
        for card in json.loads(path.read_text(encoding="utf-8")):
            assert registry[card["card_id"]] == (card["mp_term_id"], card["unknown_mgi"], card["known_mgi"])
