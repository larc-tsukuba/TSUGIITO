"""Regression checks for the optional IMPC order directory."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "pipeline"))
import impc_orders as orders  # noqa: E402


def test_only_verified_mouse_routes_link_directly(tmp_path):
    (tmp_path / "coverage.tsv").write_text("mgi\torder_entry\nG\t1\nV\t1\nN\t0\n")
    (tmp_path / "mouse.tsv").write_text(
        "mgi\tallele\tallele_id\tcentres\tpath_check\troutes\n"
        "G\tG<a>\tMGI:1\tA|B\tstandard\tweb\n"
        "G\tG<b>\tMGI:2\t\tstandard\t\n"
        "G\tG<c/d>\t\tC\tslash\temail\n"
        "G\tG<e>\tMGI:3\tC\tstandard\temail\n")
    audit = tmp_path / "mouse_checks.tsv"
    audit.write_text(
        "mgi\tallele\tpath_check\tstatus\tapi_agreement\troute\n"
        "G\tG<a>\tstandard\t200\t1\t1\n"
        "G\tG<b>\tstandard\t200\t1\t0\n"
        "G\tG<c/d>\tslash\t\t\t1\n"
        "G\tG<e>\tstandard\t200\t0\t1\n")
    table = tmp_path / "directory.tsv"
    orders.freeze(tmp_path, table)
    data = orders.directory(table, {("G", "MGI:1"): {"homozygote|MP:1"}})
    assert data["V"] == [] and "N" not in data
    assert [e["to"] for e in data["G"]] == ["mouse", "none", "gene", "gene"]
    assert data["G"][0]["centres"] == "A, B"
    assert data["G"][0]["terms"] == ["homozygote|MP:1"]
    assert all("terms" not in e for e in data["G"][1:])
    audit.write_text(audit.read_text().replace("slash\t\t\t1", "slash\t\t\t0"))
    with pytest.raises(ValueError, match="Inconsistent"):
        orders.freeze(tmp_path, table)


def test_measurement_matches_the_card_group_gene_term_and_allele(tmp_path):
    csv = tmp_path / "assertions.csv"
    csv.write_text(
        "marker_accession_id,mp_term_id,allele_accession_id,resource_name,zygosity,"
        "pipeline_name,procedure_name,procedure_stable_id\n"
        "G,MP:2,MGI:1,IMPC,homozygote,A,Grip,P\n"
        "G,MP:1,MGI:2,IMPC,heterozygote,A,Grip,P\n"
        "G,MP:1,MGI:3,IMPC,homozygote,A,Embryo,P\n"
        "G,MP:1,NOT-RELEASED,IMPC,homozygote,A,Grip,P\n"
        "G,MP:1,MGI:4,Other,homozygote,A,Grip,P\n"
        "H,MP:1,MGI:5,IMPC,homozygote,A,Grip,P\n"
        "G,MP:3,MGI:6,IMPC,homozygote,A,Grip,P\n")
    groups = {("G", "MP:1"): {"homozygote", "other"}}
    terms = orders.measurement_terms(csv, {"MP:2": "MP:1"}, groups)
    assert terms == {("G", "MGI:1"): {"homozygote|MP:1"}, ("G", "MGI:3"): {"other|MP:1"}}
