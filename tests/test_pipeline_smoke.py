"""Exercise the release pipeline on three synthetic phenotype terms."""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from tsugiito.web_data import card_path, merge, strain_free

ROOT = Path(__file__).resolve().parents[1]
PIPELINE = ROOT / "pipeline"
FIXTURES = PIPELINE / "fixtures"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def projected(card):
    """The card without the repository URL of each strain, which the page never reads and the split leaves out."""
    card = json.loads(json.dumps(card))
    for design in card.get("designs") or []:
        design["parts"] = [part if isinstance(part, str) else strain_free(part) for part in design["parts"]]
    return card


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

    ]
    # A000051 has only co-expression (1.147623) and falls just below the cutoff.
    assert [card["card_id"] for card in cards] == ["A000010", "A000005"]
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
    # the files the page fetches come from the same cards: a light index per set, one file per card, shared text
    manifest = read_json(out / "web/manifest.json")
    text = read_json(out / "web" / manifest["text"])
    index = read_json(out / "web/cards_index.json")
    assert [entry["name"] for entry in manifest["sets"]][0] == "cards"
    assert len(index) == len(cards)
    for light, card in zip(index, cards):
        detail = read_json(out / "web" / card_path(card["card_id"]))
        assert merge(light, detail, text) == projected(card), card["card_id"]
    assert read_json(out / "web/hypothesis_levels.json") == read_json(
        FIXTURES / "expected_levels.json"
    )
    assert read_json(out / "web/findings.json") == read_json(
        FIXTURES / "expected_findings.json"
    )
    het = read_json(out / "web/findings_het.json")
    assert het["also_homozygous"] == [["MGI:1", "MP:0000002"]]
    assert [[het["genes"][g][1], het["terms"][t][0]] for g, t, *_ in het["rows"]] == [
        ["MGI:1", "MP:0000004"]
    ]
    assert all(
        card["unknown_zygosity"] == "heterozygote" and card["card_id"].startswith("H")
        for card in read_json(out / "web/cards_het.json")
    )


@pytest.mark.parametrize(
    "genotype, symbols, allele, expected",
    [
        ("Kdr<tm1>/Kdr<+>", "Kdr<+>|Kdr<tm1>", "MGI:1", {"MP:0000002": {"101"}}),
        ("Kdr<tm1>/Kdr<tm1>", "Kdr<tm1>", "MGI:1", {}),
        ("Kdr<tm2>/Kdr<+>", "Kdr<+>|Kdr<tm2>", "MGI:2", {}),
    ],
    ids=["heterozygote", "homozygote", "ineligible_allele"],
)
def test_heterozygous_literature(
    tmp_path, monkeypatch, genotype, symbols, allele, expected
):
    monkeypatch.syspath_prepend(str(PIPELINE))
    import phenotypes

    base = tmp_path / "phenotype/mgi/raw"
    base.mkdir(parents=True)
    for name in ("ALL_IMPC_EM", "KOMP_Allele", "EUCOMM_Allele", "NorCOMM_Allele"):
        (base / f"{name}.rpt").write_text("")
    (base / "MGI_PhenotypicAllele.rpt").write_text(
        "MGI:1\tKdr<tm1>\t\tTargeted\tNull/knockout\t\tMGI:10\n"
        "MGI:2\tKdr<tm2>\t\tTargeted\tReporter\t\tMGI:10\n"
    )
    (base / "MGI_GenePheno.rpt").write_text(
        f"{genotype}\t{symbols}\t{allele}\tB6\tMP:0000002\t101\tMGI:10\tMGI:20\n"
    )
    found = phenotypes.heterozygous_literature(tmp_path, {})
    assert found.get("MGI:10", {}) == expected


def test_conditional_literature(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(PIPELINE))
    import phenotypes

    base = tmp_path / "phenotype/mgi/raw"
    base.mkdir(parents=True)
    (base / "MGI_PhenotypicAllele.rpt").write_text(
        "MGI:1\tKdr<tm1>\t\tTargeted\tConditional ready\t\tMGI:10\n"
        "MGI:2\tFlt1<tm1>\t\tTargeted\tConditional ready|Inserted expressed sequence\t\tMGI:11\n"
        "MGI:3\tTg(Pax6-cre,GFP)2Pgr\t\tTransgenic\tRecombinase\t\tMGI:12\n"
    )
    (base / "MGI_PhenoGenoMP.rpt").write_text(
        "".join(
            f"{genotype}\tx\tB6\tMP:0000002\t{pmid}\tMGI:10\tMGI:20\n"
            for genotype, pmid in (
                ("Kdr<tm1>/Kdr<tm1>,Tg(Pax6-cre,GFP)2Pgr/0", 101),  # conditional knockout
                ("Kdr<tm1>/Kdr<tm1>", 102),  # no recombinase
                ("Kdr<tm1>/Kdr<+>,Tg(Pax6-cre,GFP)2Pgr/0", 103),  # one copy
                ("Flt1<tm1>/Flt1<tm1>,Tg(Pax6-cre,GFP)2Pgr/0", 104),  # adds a product
            )
        )
    )
    found = phenotypes.conditional_literature(tmp_path, {})
    assert {gene: dict(terms) for gene, terms in found.items()} == {
        "MGI:10": {"MP:0000002": {"101"}}
    }


def test_life_stages(monkeypatch):
    monkeypatch.syspath_prepend(str(PIPELINE))
    import phenotypes

    stages = phenotypes.life_stage_table()
    assert stages["UCDLA_001", "UCDLA_EYE"] == "Late adult"
    assert stages["UCDIP_001", "UCDIP_GRS"] == "Middle-aged adult"
    assert stages["UCD_001", "IMPC_GEO"] == "Embryo"
    assert stages["UCD_001", "IMPC_VIA"] == "Preweaning"
    assert stages["UCD_001", "IMPC_FER"] == "Unknown"


def test_reported_findings_need_no_impc_finding(monkeypatch):
    monkeypatch.syspath_prepend(str(PIPELINE))
    import phenotypes

    monkeypatch.setattr(
        phenotypes, "ontology", lambda path: (None, None, None, lambda term: {term, "MP:1"})
    )
    monkeypatch.setattr(
        phenotypes, "known_findings", lambda keys, symbols, *rest: (set(keys), symbols)
    )
    found, symbols = phenotypes.reported_findings(
        {("MGI:10", "MP:1"): set()},
        {"MGI:10": "Kdr"},
        {"MGI:11": {"MP:2": {"101"}}, "MGI:12": {"MP:1": set()}},
        None,
        None,
    )
    assert found == {("MGI:11", "MP:1")}
    assert symbols == {"MGI:11": "MGI:11"}


def test_hemizygous_literature(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(PIPELINE))
    import phenotypes

    base = tmp_path / "phenotype/mgi/raw"
    base.mkdir(parents=True)
    monkeypatch.setattr(
        phenotypes, "eligible_alleles", lambda base: ({"MGI:1": ("MGI:10", "Htr2c<tm1>")}, {})
    )
    (base / "MGI_GenePheno.rpt").write_text(
        "".join(
            f"{genotype}\t{symbol}\tMGI:1\tB6\tMP:0000002\t{pmid}\tMGI:10\tMGI:{pmid}\n"
            for genotype, symbol, pmid in (
                ("Htr2c<tm1>/Y", "Htr2c<tm1>", 101),
                ("Htr2c<tm1>/Htr2c<tm1>", "Htr2c<tm1>", 102),
            )
        )
    )
    found = phenotypes.hemizygous_literature(tmp_path, {})
    assert found == {"MGI:10": {"MP:0000002": {"101"}}}


def test_published_pairs():
    """Every published pair is two different genes, and a card of the further sets names MGI reports of its known
    gene for a phenotype IMPC does not report in the underexplored one. The two genes and the phenotype are in
    the index of each set; the MGI reports are in the detail of each card, of which a sample is read, since the
    published data holds one file per card and there are fifty thousand of them."""
    import json

    data = PIPELINE.parent / "docs/data"
    reported = json.loads((data / "other_reports.json").read_text(encoding="utf-8"))
    for suffix in ("", "_het", "_wide", "_wide_het", "_mgi", "_mgi_het", "_any"):
        cards = json.loads((data / f"cards{suffix}_index.json").read_text(encoding="utf-8"))
        assert cards, f"cards{suffix}_index.json holds no cards"
        for card in cards:
            assert card["unknown_mgi"] != card["known_mgi"]
            if suffix not in ("", "_het"):
                # Context on a further card can only contain annotations without a reference.
                context = reported.get(card["unknown_mgi"], {}).get(card["mp_term_id"], {})
                for label, reports in context.items():
                    assert label.startswith("MGI annotation without PMID (")
                    assert reports and all(not refs for side in reports.values() for _, _, refs in side)
        if suffix not in ("", "_het"):
            for card in cards[::200]:
                detail = json.loads((data / card_path(card["card_id"])).read_text(encoding="utf-8"))
                assert detail["known_reports"], card["card_id"]
