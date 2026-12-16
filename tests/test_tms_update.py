"""Test snapshot transitions without downloading real tissues."""
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import expression
import fetch_data
import tms


def test_months(tmp_path, monkeypatch):
    previous = tmp_path / "old"
    items = {r["key"]: r for r in fetch_data.read_manifest(Path(tms.__file__).with_name("data_manifest.tsv"))[1]
             if r["fetch"] == "tms"}
    assert len(items) == 4
    for item in items.values():
        path = previous / item["local_path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"old")
        item["sha256"] = fetch_data.digest(path)
    base = json.loads(Path(tms.__file__).with_name("tms_baseline.json").read_text())
    files = [dict(name=name, computed_md5=md5, id=i) for i, (name, md5) in enumerate(base.items())]
    warnings, calls = [], []

    def month(name, remote):
        nonlocal previous
        args = SimpleNamespace(data_root=tmp_path / name, snapshot_from=previous, keep_releases=False)
        changed = tms.refresh(args, items, lambda url: remote, lambda *_: pytest.fail("unexpected download"),
                              fetch_data.link_or_copy, fetch_data.digest, warnings)
        previous = args.data_root
        return changed

    assert not month("a", json.dumps(dict(files=files[::-1])))
    assert not month("b", None) and warnings
    with pytest.raises(ValueError, match="missing"):
        month("missing", json.dumps(dict(files=files[:-1])))

    def aggregate(paths, target):
        calls.append(len(paths))
        target.mkdir(parents=True)
        for key, item in items.items():
            if key != "cell_profiles":
                (target / Path(item["local_path"]).name).write_bytes(b"new")

    monkeypatch.setattr(tms, "aggregate", aggregate)
    monkeypatch.setattr(expression, "cell_profiles", lambda root, path: path.write_bytes(b"profile"))
    cache = tmp_path / "cache/tms"
    cache.mkdir(parents=True)
    for f in files:
        raw = f["name"].encode()
        f["computed_md5"] = hashlib.md5(raw).hexdigest()
        (cache / f["computed_md5"]).write_bytes(raw)
    remote = json.dumps(dict(files=files))
    assert set(month("c", remote)) == set(items)
    assert not month("d", remote)
    assert calls == [len(files)]
    assert (previous / tms.PROFILE).read_bytes() == b"profile"
    for item in items.values():
        assert fetch_data.digest(previous / item["local_path"]) == item["sha256"]
    assert (tmp_path / "old" / items["tms_pseudobulk_meta"]["local_path"]).read_bytes() == b"old"


def test_tms_raw_to_profiles(tmp_path):
    import anndata as ad
    import numpy as np
    import pandas as pd

    obs = pd.DataFrame(dict(cell_ontology_class=["a"] * 10 + ["b"] * 11 + ["c"] * 9,
                            cell_ontology_id="CL:1", age="3m", sex="m", **{"mouse.id": "one"}),
                       index=[str(i) for i in range(30)])
    a = ad.AnnData(np.ones((30, 2), dtype=np.float32), obs=obs)
    a.var_names = ["B", "A"]
    a.raw = a.copy()
    a.X[:] = 0
    path = tmp_path / "tabula-muris-senis-facs-processed-official-annotations-Heart.h5ad"
    a.write_h5ad(path)
    target = tmp_path / tms.PROFILE
    tms.aggregate([path], target.parent)
    expression.cell_profiles(tmp_path, target)
    assert np.load(target.parent / "tms_pseudobulk_counts.npy").tolist() == [[10, 10], [11, 11]]
    frame = pd.read_parquet(target)
    assert frame.gene.tolist() == ["A", "B"]
    assert frame["Heart | a"].tolist() == [500000, 500000]
