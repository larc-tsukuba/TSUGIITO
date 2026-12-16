"""Regression checks for the common display threshold and supporting information."""
import sys
from pathlib import Path

from tsugiito.web_data import detail_of, index_of
from tsugiito.hypothesis_builder import score_evidence

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from evidence_policy import prepare_sets


def test_support_is_detail_only_and_never_changes_order_or_admission():
    names = ["cards", "cards_het", "cards_wide", "cards_wide_het", "cards_mgi", "cards_mgi_het", "cards_any"]
    pathway = dict(type="Shared pathway", text="A pathway", databases=["Reactome"], weight=2.3689, counted=True)
    physical = dict(type="Physical interaction", text="Interaction", databases=["BioGRID"])
    weak = dict(type="Co-expression", text="Correlation", databases=["COXPRESdb"])
    card = dict(top_relation="Shared pathway", unknown_mgi="MGI:1", known_mgi="MGI:2", mp_term_id="MP:0000001")
    extra = [{"type": k, "text": "Context"} for k in ("GO-BP", "GXD", "PubTator3")]
    rows = [dict(card, card_id=str(i), linking_evidence=items)
            for i, items in enumerate(([pathway], [weak, pathway], [physical, pathway], [physical]))]
    data = prepare_sets(dict.fromkeys(names, rows), None, {("MGI:1", "MGI:2"): extra})
    for name in names:
        first, second = data[name]
        assert [first["card_id"], second["card_id"]] == ["2", "3"]
        assert first["evidence_score"] == second["evidence_score"] == 1.858742
        assert score_evidence(first)["evidence_score"] == first["evidence_score"]
        assert first["top_relation"] == "Physical interaction"
        assert len(detail_of(first)["supportive_evidence"]) == 4
        assert all("weight" not in e and "counted" not in e for e in first["supportive_evidence"])
        assert "supportive_evidence" not in index_of(first)
