import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "pipeline"))
import pytest  # noqa: E402
from research_topics import page_data, topic_pmids  # noqa: E402


def row(gene, term, papers, similarity, topics="", topic_papers="", distinct=""):
    return {"mgi_id": gene, "mp_term_id": term, "papers": papers, "similarity": similarity, "topics": topics,
            "topic_papers": topic_papers, "distinct_topic_papers": distinct}


def test_only_findings_with_a_card_and_a_similarity_are_written():
    rows = [row("MGI:1", "MP:1", "381", "0.1234", "D1|D2|D3", "0|12|5", "14"), row("MGI:1", "MP:2", "381", ""),
            row("MGI:1", "MP:3", "381", "0.5", "D4", "47"), row("MGI:2", "MP:1", "3", "0.9", "D1|D2|D3", "0|0|0", "0")]
    data = page_data(rows, {("MGI:1", "MP:1"), ("MGI:1", "MP:2"), ("MGI:2", "MP:1")},
                     {"D1": "Retina", "D2": "Liver", "D3": "Eye", "D4": "Lung"})
    # MP:2 has no similarity and MP:3 has no card
    assert data["genes"] == {"MGI:1": [381, {"MP:1": [0.1234, [0, 12, 5], 14]}], "MGI:2": [3, {"MP:1": [0.9, [0, 0, 0], 0]}]}
    assert data["terms"] == {"MP:1": ["D1", "D2", "D3"]}
    assert data["topics"] == {"D1": "Retina", "D2": "Liver", "D3": "Eye"}


def test_pmids_are_kept_for_the_topics_of_the_page_and_must_match_the_counts():
    data = {"terms": {"MP:1": ["D1", "D2"]}, "genes": {"MGI:1": [9, {"MP:1": [0.1, [2, 0], 2]}]}}
    rows = [{"mgi_id": "MGI:1", "topic": "D1", "pmids": "30 4"}, {"mgi_id": "MGI:1", "topic": "D2", "pmids": ""},
            {"mgi_id": "MGI:1", "topic": "D9", "pmids": "5"}, {"mgi_id": "MGI:2", "topic": "D1", "pmids": "5"}]
    assert topic_pmids(rows, data) == {"MGI:1": {"D1": [30, 4], "D2": []}}
    with pytest.raises(ValueError):
        topic_pmids([{"mgi_id": "MGI:1", "topic": "D1", "pmids": "30"}], data)
    with pytest.raises(ValueError):
        topic_pmids([], data)
