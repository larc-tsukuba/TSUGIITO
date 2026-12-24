"""The verdicts of the re-tested IMPC gross-pathology calls, as the classification of findings reads them."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "pipeline"))
from phenotypes import pathology_verdicts  # noqa: E402

FROZEN = Path(__file__).parents[1] / "pipeline" / "frozen"
HEADER = ("zygosity\tmgi_id\tsymbol\tmp_term_id\tmp_term_name\tstatus\tsex\tparameter_name\tp_one_sided"
          "\tmutants\taffected\tcontrols\tcontrols_affected\n")


def write_table(directory, rows):
    (directory / "pathology_calls.tsv").write_text(
        "# provenance, which the reader skips\n" + HEADER
        + "".join("\t".join(row) + "\n" for row in rows), encoding="utf-8")
    return directory


def test_only_the_zygosity_asked_for_is_returned(tmp_path):
    directory = write_table(tmp_path, [
        ("homozygote", "MGI:1", "Aaa", "MP:0000001", "a", "not_significant", "male", "Spleen", "0.01",
         "6", "1", "900", "9"),
        ("heterozygote", "MGI:1", "Aaa", "MP:0000001", "a", "significant", "male", "Spleen", "1e-08",
         "6", "5", "900", "9"),
        ("hemizygote", "MGI:2", "Bbb", "MP:0000002", "b", "undecided", "male", "Testes", "",
         "3", "2", "900", "1"),
    ])
    assert pathology_verdicts(directory, "homozygote", {}) == {("MGI:1", "MP:0000001"): "not_significant"}
    assert pathology_verdicts(directory, "heterozygote", {}) == {("MGI:1", "MP:0000001"): "significant"}
    # the build makes no hemizygous set, so those rows are in the table for the record only
    assert pathology_verdicts(directory, "hemizygote", {}) == {("MGI:2", "MP:0000002"): "undecided"}


def test_a_term_is_read_under_its_primary_id(tmp_path):
    directory = write_table(tmp_path, [
        ("homozygote", "MGI:1", "Aaa", "MP:0000009", "old name", "undecided", "female", "Spleen", "",
         "2", "1", "900", "9"),
    ])
    assert pathology_verdicts(directory, "homozygote", {"MP:0000009": "MP:0000001"}) == {
        ("MGI:1", "MP:0000001"): "undecided"}


def test_the_released_table_holds_the_three_verdicts():
    verdicts = {}
    for zygosity in ("homozygote", "heterozygote", "hemizygote"):
        verdicts.update(pathology_verdicts(FROZEN, zygosity, {}))
    assert set(verdicts.values()) == {"significant", "not_significant", "undecided"}
    assert len(verdicts) > 1000, "the released table should cover every finding that rests on untested calls"


def test_pmid_requirement_separates_context_for_both_directions():
    import phenotypes
    from build import pmid_terms
    original = {"G": {"T": set(), "U": {"24"}}, "H": {"T": set()}}
    papers = pmid_terms(original)
    assert papers == {"G": {"U": {"24"}}}
    assert pmid_terms(original, cited=False) == {"G": {"T": set()}, "H": {"T": set()}}
    assert phenotypes.supporting_reports("G", "T", papers, {"T": {"U"}}, lambda t: {t}, {}) == {
        "opposite": [["U", "U", ["24"]]]
    }
    assert "T" in original["G"]
