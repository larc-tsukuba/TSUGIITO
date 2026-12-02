"""Exercise the release pipeline on three synthetic phenotype terms."""

import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PIPELINE = ROOT / "pipeline"
FIXTURES = PIPELINE / "fixtures"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_pipeline_smoke(tmp_path):
    subprocess.run(
        [sys.executable, str(FIXTURES / "make_fixture.py"), str(tmp_path)], check=True
    )
    out = tmp_path / "out"
    subprocess.run(
        [
            "bash",
            str(PIPELINE / "run_all.sh"),
            "--data-root",
            str(tmp_path / "data"),
            "--out",
            str(out),
            "--frozen",
            str(tmp_path / "frozen"),
            "--ontology",
            str(tmp_path / "mp.obo"),
            "--audit",
            str(tmp_path / "audit.json"),
        ],
        check=True,
        env={**os.environ, "PYTHON": sys.executable},
    )
    cards = read_json(out / "web/cards.json")
    assert [
        (card["mp_term_id"], card["top_relation"], card["unknown_group"])
        for card in cards
    ] == [
        ("MP:0000002", "Direct relation", "G3"),
        ("MP:0000003", "Protein family", "G2"),
        ("MP:0000004", "Functional network", "G3"),
    ]
    assert [card["card_id"] for card in cards] == ["A000010", "A000005", "A000051"]
    registry = (out / "card_ids.tsv").read_text().splitlines()
    assert registry[-2].endswith("\tA000050")
    assert registry[-1].endswith("\tA000051")
    assert cards[0]["audit"]["pmids"] == ["101"]
    assert "(2000)" in cards[0]["known_evidence"][0]["text"]
    assert cards[0]["relation"]["sources"][0]["accession"] == "P00001"
    assert all(
        card["evidence_strength"] == 0.5 and card["rank_within_term"] == 1
        for card in cards
    )
    assert read_json(out / "frozen_coverage.json") == {
        "cards_without_statement": ["A000051"],
        "unused_frozen_ids": [],
        "rekeyed_statements": 2,
    }
    assert cards == read_json(FIXTURES / "expected_cards.json")
    assert read_json(out / "web/hypothesis_levels.json") == read_json(
        FIXTURES / "expected_levels.json"
    )
    assert read_json(out / "web/findings.json") == read_json(
        FIXTURES / "expected_findings.json"
    )
