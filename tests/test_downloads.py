"""The files for AI chats hold the cards of the site and nothing the site leaves out."""

import csv
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FILES = ROOT / "docs/files"
SETS = ("cards", "cards_het", "cards_wide", "cards_wide_het", "cards_mgi", "cards_mgi_het", "cards_any")


@pytest.fixture(scope="module")
def listed():
    return json.loads((FILES / "files.json").read_text(encoding="utf-8"))


def ids(names):
    cards = (card for name in names for card in json.loads((ROOT / f"docs/data/{name}_index.json").read_text(encoding="utf-8")))
    return sorted(card["card_id"] for card in cards if card.get("impc_recheck") != "undecided")


def test_the_page_offers_what_is_there(listed):
    assert {path.name for path in FILES.iterdir()} == {listed["chat"]["name"], listed["full"]["name"], "files.json", "prompt_en.md", "prompt_ja.md"}
    for file in (listed["chat"], listed["full"]):
        assert (FILES / file["name"]).stat().st_size == file["bytes"] and listed["release"] in file["name"]
    for language in ("en", "ja"):
        assert listed["release"] in (FILES / f"prompt_{language}.md").read_text(encoding="utf-8")


def test_the_table_has_the_cards_of_the_site(listed):
    with open(FILES / listed["chat"]["name"], encoding="utf-8-sig", newline="") as file:
        table = sorted(row["card_id"] for row in csv.DictReader(file))
    assert table == ids(SETS[:6]) and len(table) == listed["chat"]["cards"]


def test_the_archive_has_every_card_shown(listed):
    with zipfile.ZipFile(FILES / listed["full"]["name"]) as archive:
        assert archive.testzip() is None
        found = []
        for name in archive.namelist():
            if "cards" in name and name.endswith(".csv"):
                rows = csv.DictReader(io.TextIOWrapper(archive.open(name), encoding="utf-8-sig", newline=""))
                found += [row["card_id"] for row in rows]
    assert sorted(found) == ids(SETS) and len(found) == listed["full"]["cards"]


def test_known_paper_order_keeps_groups_and_breaks_ties():
    sys.path.insert(0, str(ROOT / "pipeline"))
    from downloads import display_order

    def card(papers, score, group=1, family=False):
        return dict(known_topic_papers=papers, evidence_score=score, rank_within_term=1,
                    list=(8 if family else group, ""), set=group)

    expected = [card(8, 2), card(3, 4), card(3, 2), card(0, 3), card(None, 5),
                card(10, 2, 2), card(14, 3, 1, True), card(20, 4, 2, True)]
    assert sorted(reversed(expected), key=display_order) == expected


def test_the_texts_are_in_the_repository():
    """A folder named downloads/ is ignored by Git, so texts kept there would be missing from the clone of the monthly update."""
    sys.path.insert(0, str(ROOT / "pipeline"))
    import downloads

    names = [downloads.TEXTS / name for name in ("README.md", "prompt_en.md", "prompt_ja.md")]
    assert all(path.is_file() for path in names)
    ignored = subprocess.run(["git", "check-ignore", *map(str, names)], cwd=ROOT, capture_output=True, text=True)
    assert ignored.returncode == 1, ignored.stdout + ignored.stderr  # 1: none of them is ignored


def test_figure_and_family_list_documentation(listed):
    notes = (ROOT / "docs/notes.html").read_text(encoding="utf-8")
    assert "Fig. S12" not in notes
    assert 'Fig. 4, open the <a href="./#gene=Cyp7a1">' in notes
    with zipfile.ZipFile(FILES / listed["full"]["name"]) as z:
        guide = z.read(next(n for n in z.namelist() if n.endswith("/README.md"))).decode()
        row, = [line for line in guide.splitlines() if line.startswith("| 8 |")]
        assert "any of lists 1 to 7" in row
        with z.open(next(n for n in z.namelist() if n.endswith("/cards.csv"))) as table:
            actual = {r["card_id"] for r in csv.DictReader(io.TextIOWrapper(table, encoding="utf-8"))
                      if r["list_number"] == "8"}
    expected = {c["card_id"] for name in SETS for c in
                json.loads((ROOT / f"docs/data/{name}_index.json").read_text(encoding="utf-8"))
                if c.get("family_tab") and c.get("impc_recheck") != "undecided"}
    assert actual == expected


def test_downloads_use_current_topic_counts_and_list_ranks(listed):
    sys.path.insert(0, str(ROOT / "pipeline"))
    from downloads import shown_cards

    cards = {c["card_id"]: c for c in shown_cards()}

    def check(stream):
        for row in csv.DictReader(stream):
            card = cards[row["card_id"]]
            papers = card["known_topic_papers"]
            assert row["known_topic_papers"] == ("" if papers is None else str(papers)), row["card_id"]
            assert int(row["list_number"]) == card["list"][0]
            assert int(row["rank_in_list"]) == card["rank"], row["card_id"]
            assert row["evidence_score"] == format(card["evidence_score"], ".4f")

    with (FILES / listed["chat"]["name"]).open(encoding="utf-8-sig", newline="") as stream:
        check(stream)
    with zipfile.ZipFile(FILES / listed["full"]["name"]) as z:
        with z.open(f"tsugiito_{listed['release']}/cards.csv") as table:
            check(io.TextIOWrapper(table, encoding="utf-8-sig", newline=""))
