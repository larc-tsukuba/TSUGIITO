import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "pipeline"))
from impc_tests import classify  # noqa: E402


def test_missing_findings_are_split_by_test_result():
    parents = {"narrow": {"narrow", "broad"}}
    results = [
        ("other", "P1", "Successful", "true", "narrow"),  # P1 can give the narrow term
        ("quiet", "P1", "Successful", "false", ""),
        ("narrow_hit", "P1", "Successful", "true", "narrow"),
        ("failed", "P1", "NotProcessed", "false", ""),
        ("unrelated", "P2", "Successful", "false", ""),
    ]
    needed = {(gene, "broad") for gene in ("quiet", "narrow_hit", "failed", "unrelated", "absent")}
    groups = classify(needed, results, {}, lambda term: parents.get(term, {term}))
    assert groups["tested"] == {"quiet": ["broad"]}
    assert groups["related"] == {"narrow_hit": ["broad"]}
