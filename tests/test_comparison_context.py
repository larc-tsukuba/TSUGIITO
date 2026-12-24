"""The optional comparison data must not broaden a match to another term or model."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "pipeline"))
from model_similarity import associations, join_models, model_scores
from parent_reports import parent_reports


def test_only_direct_parent_citations_for_the_same_gene():
    terms = {"low": {"is_a": ["abnormal", "lipids"]}, "abnormal": {"name": ["abnormal LDL"]},
             "lipids": {"name": ["lipid levels"]}}
    annotations = {"Homozygote": {"g": {"abnormal": {"99", "101"}, "high": {"5"}, "lipids": set()},
                                 "other": {"abnormal": {"1"}}},
                   "Heterozygote": {"g": {"abnormal": {"21"}}}}
    assert parent_reports({("g", "low")}, terms, annotations) == {
        "g": {"low": [["abnormal", "abnormal LDL", {"Homozygote": ["99", "101"], "Heterozygote": ["21"]}]]}
    }


def test_disease_ids_come_from_the_same_genes_ortholog():
    base = {"genes": {"g": [{"id": "human"}]}, "diseases": {"ORPHA:1": {"links": [{"id": "human"}]}}}
    ext = {"diseases": {"ORPHA:2": {"links": [{"id": "other"}]}, "ORPHA:3": {"links": [{"id": "human"}]}}}
    assert associations(base, ext) == {"g": {"ORPHA:1", "ORPHA:3"}}


def test_score_requires_allele_zygosity_stage_marker_and_disease():
    pair = ("MGI:1", "MP:2", "homozygote")
    models = ["a#hom#early", "a#hom#late", "a#het#early", "b#hom#early"]
    scores = {("MGI:1", m): {"ORPHA:1": i, "ORPHA:2": 99} for i, m in enumerate(models)}
    scores["MGI:2", models[0]] = {"ORPHA:1": 51}
    matched = join_models({pair: "Gene"}, {"Gene": {"ORPHA:1"}}, scores, [(pair, models[0])])
    assert matched == {"MGI:1|MP:2|homozygote": {"ORPHA:1": {models[0]: 0}}}


def test_incomplete_or_inconsistent_scores_are_rejected():
    item = dict(marker_id="MGI:1", model_id="a#hom#early", disease_id="ORPHA:1",
                disease_model_avg_norm=10, disease_model_max_norm=55)
    assert model_scores(dict(numFound=1, docs=[item]))["MGI:1", "a#hom#early"]["ORPHA:1"] == 32.5
    with pytest.raises(ValueError):
        model_scores(dict(numFound=2, docs=[item]))
    with pytest.raises(ValueError):
        model_scores(dict(numFound=2, docs=[item, dict(item, disease_model_avg_norm=20)]))
