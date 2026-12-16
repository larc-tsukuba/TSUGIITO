import gzip
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1] / "pipeline" / "refresh"))
from topic_papers import PIPELINE, read_cache, research_topics, topics  # noqa: E402


def write(path, rows):
    with gzip.open(path, "wt", encoding="utf8") as stream:
        for row in rows:
            stream.write(json.dumps(row) + "\n")


def test_names_of_older_readings_become_descriptor_uis(tmp_path):
    # an older reading with names (one an entry term, one unknown) and a newer one with UIs
    write(tmp_path / "baseline_2026.jsonl.gz", [["1", 2001, ["Liver", "Cell Line, Hep G2"]],
                                               ["2", 2002, ["Liver", "No Such Heading"]], ["3", 2003, ["Liver"]]])
    write(tmp_path / "read_2026-12-15.jsonl.gz", [["3", 2003, ["D008099", "D001646"]], ["4", 2026, []]])
    found, unnamed = read_cache(tmp_path, {"1", "2", "3", "4"})
    assert found["1"] == (2001, ["D008099", "D056945"])
    assert found["2"] == (2002, ["D008099"]) and unnamed == {"2"}
    assert found["3"] == (2003, ["D008099", "D001646"])
    assert found["4"] == (2026, [])


def test_tree_numbers_are_keyed_by_descriptor_ui():
    with gzip.open(PIPELINE / "config" / "mesh_trees.txt.gz", "rt", encoding="utf8") as stream:
        trees = {line.strip() for line in stream}
    assert "D008099;A03.620" in trees  # Liver


def toy_tree():
    # node 0 is the top of nodes 1 and 2; node 3 stands alone
    vocabulary = ["D0", "D1", "D2", "D3"]
    expand = {"D0": np.array([0]), "D1": np.array([0, 1]), "D2": np.array([0, 2]), "D3": np.array([3])}
    return vocabulary, {}, expand, {0: set(), 1: {0}, 2: {0}, 3: set()}


def test_topics_keep_the_lower_node_and_need_more_than_all_papers():
    _, _, _, ancestors = toy_tree()
    p_all = np.array([0.5, 0.2, 0.3, 0.4])
    assert topics(np.array([1.0, 0.9, 0.1, 0.4]), p_all, ancestors) == [1]  # 0 is above 1; 3 is not above p_all


def test_similarity_ranks_the_far_phenotype_lower_and_counts_topic_papers():
    tree = toy_tree()
    mesh = {str(i): (2020, heads) for i, heads in enumerate([["D1"]] * 5 + [["D3"]] * 5 + [["D1"], ["D1", "D3"]], 1)}
    reports = [("MP:1", str(i)) for i in range(1, 6)] + [("MP:2", str(i)) for i in range(6, 11)] + [("MP:3", "11")]
    pairs = {("MGI:1", "G", "MP:1"), ("MGI:1", "G", "MP:2"), ("MGI:1", "G", "MP:3"), ("MGI:2", "H", "MP:1")}
    up = {"MP:1": {"MP:1"}, "MP:2": {"MP:2"}, "MP:3": {"MP:3"}}
    rows = list(research_topics(pairs, {"G": {"11", "12"}}, reports, mesh, lambda term: up[term], tree, np.ones(4)))
    by = {(row[0], row[2]): row for row in rows}
    assert by[("MGI:1", "MP:1")][3] == 2 and float(by[("MGI:1", "MP:1")][4]) > float(by[("MGI:1", "MP:2")][4])
    assert by[("MGI:1", "MP:1")][5:] == ["D1", "2", 2]  # the gene's two papers both carry D1
    assert by[("MGI:1", "MP:3")][4:] == ["", "", "", ""]  # fewer than 5 MGI papers: no profile
    assert by[("MGI:2", "MP:1")][3:] == [0, "", "D1", "", ""]  # no paper of the gene


def test_papers_matching_two_topics_count_once():
    tree = toy_tree()
    mesh = {str(i): (2020, ["D1", "D3"] if i <= 5 else ["D1"]) for i in range(1, 11)}
    mesh["11"] = (2020, ["D3"])
    reports = [("MP:1" if i <= 5 else "MP:2", str(i)) for i in range(1, 11)] + [("MP:2", "11")]
    pairs = {("MGI:1", "G", "MP:1")}
    row, = research_topics(pairs, {"G": {"1", "6", "11"}}, reports, mesh, lambda t: {t}, tree, np.ones(4))
    assert set(row[5].split("|")) == {"D1", "D3"}
    assert row[6:] == ["2|2", 3]


def test_a_second_reading_on_one_day_keeps_the_first(tmp_path, monkeypatch):
    import datetime
    import topic_papers
    today = datetime.date.today().isoformat()
    write(tmp_path / f"read_{today}.jsonl.gz", [["1", 2001, ["D008099"]]])
    monkeypatch.setattr(topic_papers, "fetch", lambda pmids: ([pmid, 2002, ["D005123"]] for pmid in pmids))
    have = topic_papers.mesh_of(tmp_path, {"1", "2"}, offline=False)
    assert have == {"1": (2001, ["D008099"]), "2": (2002, ["D005123"])}
    assert sorted(path.name for path in tmp_path.iterdir()) == [f"read_{today}.jsonl.gz", f"read_{today}_1.jsonl.gz"]


def test_the_pmids_behind_each_count_are_kept_largest_first():
    tree = toy_tree()
    mesh = {str(i): (2020, ["D1", "D3"] if i <= 5 else ["D1"]) for i in range(1, 11)}
    mesh["11"] = (2020, ["D3"])
    reports = [("MP:1" if i <= 5 else "MP:2", str(i)) for i in range(1, 11)] + [("MP:2", "11")]
    pmids = {}
    row, = research_topics({("MGI:1", "G", "MP:1")}, {"G": {"1", "6", "11"}}, reports, mesh, lambda t: {t}, tree,
                           np.ones(4), pmids)
    counts = dict(zip(row[5].split("|"), map(int, row[6].split("|"))))
    assert pmids == {("MGI:1", "D1"): ["6", "1"], ("MGI:1", "D3"): ["11", "1"]}
    assert all(len(pmids[("MGI:1", ui)]) == count for ui, count in counts.items())
