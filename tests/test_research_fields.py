import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "pipeline"))
from research_fields import page_data  # noqa: E402


def row(gene, term, fields, papers, field_papers):
    return {"mgi_id": gene, "mp_term_id": term, "fields": fields, "papers": papers, "field_papers": field_papers}


def test_only_findings_with_a_card_and_a_field_are_written():
    rows = [row("MGI:1", "MP:1", "liver_bile", "381", "12"), row("MGI:1", "MP:2", "", "381", ""),
            row("MGI:1", "MP:3", "eye", "381", "47"), row("MGI:2", "MP:4", "immune_blood|eye", "3", "0")]
    data = page_data(rows, {("MGI:1", "MP:1"), ("MGI:1", "MP:2"), ("MGI:2", "MP:4")})
    # MP:2 has no field and MP:3 has no card; no paper in the field (0) is kept, since it is the top of the ranking
    assert data["genes"] == {"MGI:1": [381, {"MP:1": 12}], "MGI:2": [3, {"MP:4": 0}]}
    assert [[data["fields"][i] for i in term] for term in data["terms"].values()] == [["liver and bile"], ["immunity and blood", "eye"]]
