"""The monthly web build must include compatible, sourced phenotype matches."""
import json
from pathlib import Path

from pipeline.phenotype_matches import annotation_counts, citations, disease_pages, normalize


def test_disease_type_normalization():
    assert normalize("type 2 diabetes mellitus") == normalize("Type II diabetes mellitus")
    assert normalize("type 1 diabetes mellitus") != normalize("Type II diabetes mellitus")
    assert normalize("type IV") != normalize("type VI")


def test_match_data_version_and_provenance():
    root = Path(__file__).resolve().parents[1] / "docs" / "data"

    def load(key):
        path = root / (key + ".json")
        assert path.is_file(), f"Rebuild {key} with pipeline/phenotype_matches.py before release"
        return json.loads(path.read_text(encoding="utf8"))

    index, terms = load("phenotype_matches"), load("human_phenotypes")
    assert index["version"] == terms["version"] == load("manifest")["version"]
    assert index["data"]["schema"] == 2
    for rows in index["data"]["matches"].values():
        for disease, (direct, related) in rows.items():
            assert not set(direct).intersection(related)
            for hp in direct + related:
                flags = index["data"]["flags"][disease][hp]
                assert flags == terms["data"]["terms"][disease][hp]
                assert flags & 7
                assert not flags & 8 or flags & 2

    profiles = index["data"]["profiles"]
    total = index["data"]["annotatedDiseases"]
    assert total == sum(any(f & 3 for f in row.values()) for row in terms["data"]["terms"].values())
    for group in profiles.values():
        for disease, rows in group.items():
            assert len({r["mp"] for r in rows}) == len(rows)
            for row in rows:
                assert row["hits"]
                for hp, count in row["hits"].items():
                    assert terms["data"]["terms"][disease][hp] & 3
                    assert 0 < 100 * count <= total
                for ref in row["papers"]:
                    assert ref["pmids"] and all(p.isdigit() for p in ref["pmids"])


def test_annotation_counts_include_descendants_once_per_curated_disease():
    total, counts = annotation_counts(
        {"a": {"x": 1, "y": 3, "z": 2}, "b": {"z": 4}, "c": {"x": 5}},
        {"x": ["y", "z"], "y": ["z"]})
    assert total == 2
    assert counts == {"x": 2, "y": 2, "z": 2}


def test_citations_keep_term_and_genotype_and_exclude_opposite_reports():
    refs = citations("p", {"same": [["p", "parent", ["13", "13"]], ["q", "child", ["42"]]],
                           "opposite": [["r", "opposite", ["50"]]]},
                     {"Conditional": {"same": [["p", "parent", ["77"]]]},
                      "No PMID": {"same": [["p", "parent", []]]}})
    assert [(r["model"], r["term"], r["pmids"]) for r in refs] == [
        ("", "p", ["13"]), ("", "q", ["42"]), ("Conditional", "p", ["77"])]


def test_hpo_page_requires_native_annotation(tmp_path):
    hpoa = tmp_path / "phenotype.hpoa"
    hpoa.write_text("database_id\tqualifier\thpo_id\nORPHA:1\t\th\nORPHA:2\tNOT\th\n", encoding="utf8")
    diseases = {"ORPHA:1": ["a", "MONDO:1", False], "ORPHA:2": ["b", "MONDO:2", False],
                "ORPHA:3": ["c", "", False]}
    pages = disease_pages(diseases, {key: {"h": 1} for key in diseases}, hpoa)
    assert pages == {"ORPHA:1": "ORPHA:1", "ORPHA:2": "MONDO:2"}
