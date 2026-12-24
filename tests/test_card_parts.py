"""Check that card-specific lookups include exactly the referenced stocks."""

import json

import pytest

from pipeline.card_parts import build


def test_card_parts(tmp_path):
    (tmp_path / "manifest.json").write_text('{"version":"v1"}')
    (tmp_path / "impc_orders.json").write_text('{"MGI:123":["x"],"MGI:223":["y"],"MGI:987":[]}')
    exact = tmp_path / "imsr_exact"
    exact.mkdir()
    source = {
        "version": "v1", "date": "2026-12-20",
        "cards": {"M001099": [["a"], ["b"], []], "M001100": [[], ["a"], ["pending"]]},
        "alleles": {"a": ["A", []], "b": ["B", []], "c": ["C", []]},
    }
    path = exact / "M00.json"
    path.write_text(json.dumps(source))
    build(tmp_path)

    def read(key):
        return json.loads((tmp_path / "card_parts" / f"{key}.json").read_bytes())

    assert read("orders-23") == {"version": "v1", "orders": {"MGI:123": ["x"], "MGI:223": ["y"]}}
    assert read("orders-87")["orders"] == {"MGI:987": []}
    for key, alleles in [("M001099", "ab"), ("M001100", "a")]:
        assert read(key[:-2]) == {
            "version": "v1", "date": source["date"], "cards": {key: source["cards"][key]},
            "alleles": {k: source["alleles"][k] for k in alleles},
        }
    source["version"] = "older"
    path.write_text(json.dumps(source))
    with pytest.raises(ValueError, match="Inconsistent IMSR"):
        build(tmp_path)
