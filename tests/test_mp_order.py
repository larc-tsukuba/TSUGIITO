import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "pipeline"))
from mp_order import ancestor_finder, hierarchy_order  # noqa: E402


def term(name, *parents):
    return {"name": [name], "is_a": list(parents)}


TERMS = {
    "R": term("root"),
    "H": term("homeostasis", "R"),
    "B": term("behavior", "R"),
    "Bil": term("abnormal circulating bilirubin level", "H"),
    "Inc": term("increased circulating bilirubin level", "Bil"),
    "Dec": term("decreased circulating bilirubin level", "Bil"),
    "Glu": term("abnormal circulating glucose level", "H"),
    "Act": term("hyperactivity", "B"),
    "Both": term("shared child", "Act", "Glu"),
}


def test_depth_first_with_children_by_name():
    # each parent is followed by its own subtree; a term with two parents sits under the one reached first
    assert hierarchy_order(TERMS, root="R") == ["R", "B", "Act", "Both", "H", "Bil", "Dec", "Inc", "Glu"]


def test_ancestors_cover_all_levels_and_all_parents():
    ancestors = ancestor_finder(TERMS)
    assert ancestors("Inc") == {"Bil", "H", "R"}
    assert ancestors("Both") == {"Act", "B", "Glu", "H", "R"}
    assert ancestors("R") == set()
