"""Regression checks for allele-level reports on expanded cards."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "pipeline"))
import additional_alleles as models  # noqa: E402
from tsugiito.web_data import detail_of  # noqa: E402


def test_only_unambiguous_unchanged_single_mutants_are_read(tmp_path, monkeypatch):
    monkeypatch.setattr(models, "eligible_alleles", lambda raw: ({"MGI:5"}, {}))
    names = ["Tg(A-B)", "Mu", "Mu", "Changed", "Old"]
    raw = tmp_path / "phenotype/mgi/raw"
    raw.mkdir(parents=True)
    (tmp_path / "additional_alleles.tsv").write_text(
        "allele\tgene\tkind\tfunction\tsymbol\torigin\tattributes\tsource\tpoint\tlocus\n"
        + "".join(f"MGI:{i}\tMGI:9\tTG\tunknown\t{s}\tTg\t\texpressed\t0\tMGI:8\n"
                  for i, s in enumerate(names, 1)), encoding="utf-8")
    (tmp_path / "additional_stocks.tsv").write_text(
        "allele\trepository\tstock\tstate\turl\nMGI:1\tJAX\t001\tsperm\t\n"
        "MGI:2\tJAX\t002\tlive\t\n", encoding="utf-8")
    (raw / "MGI_PhenotypicAllele.rpt").write_text("".join(
        f"MGI:{i}\t{s}\t-\tTg\t\t-\tMGI:{7 if i == 4 else 8}\n"
        for i, s in enumerate(names, 1)), encoding="utf-8")
    (raw / "MGI_PhenoGenoMP.rpt").write_text("".join(
        f"genotype\t{s}\t-\tMP:1\t{i}\t-\tG{i}\n"
        for i, s in enumerate(["Tg(A-B)|0", "Mu", "Changed", "Old", "Tg(A-B)|Old"], 1)), encoding="utf-8")
    extra, details = models.read_evidence(tmp_path, tmp_path, {"MP:1": "MP:2"})
    assert extra == {"MGI:9": {"MP:2": {"1"}}}
    assert details["MGI:9", "MP:2"][0][1]["stocks"] == [["JAX", "001", "sperm", ""]]


def test_independent_reports_only_and_no_automatic_null_cross():
    card = dict(known_mgi="Y", mp_term_id="T", unknown_gene="x", known_gene="y", card_id="K1")
    support = {("Y", "T"): [({"1", "2"}, dict(kind="point", mp="T", stocks=[], symbol="y", genotype_id="G")),
                            ({"1"}, dict(kind="TG"))]}
    args = (card, {"Y": {"T": {}}}, support, lambda mp: {mp}, {"T": "term"})
    models.attach(*args, {models.pair_key("x", "y"): {"1"}}, str)
    assert card["variant_types"] == ["point"]
    assert card["source_alleles"][0]["pmids"] == ["2"]
    assert not card["designs"] and not card["prediction"]
    assert not detail_of(dict(card, designs=[{}]))["designs"]
    with pytest.raises(ValueError):
        models.attach(*args, {models.pair_key("x", "y"): {"1", "2"}}, str)
