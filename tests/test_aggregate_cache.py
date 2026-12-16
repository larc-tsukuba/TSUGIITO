"""A warm monthly build must honor every declared dependency."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import aggregate_cache as cache


def test_reuse(tmp_path, monkeypatch):
    rows = {k: {"sha256": "old"} for k in ("links", "aliases", "other")}
    monkeypatch.setattr(cache, "manifest_rows", lambda: rows)
    monkeypatch.setenv("TSUGIITO_AGGREGATES", str(tmp_path))
    calls = []

    def compute():
        calls.append(1)
        return {("a", "b"): {("x", 1, ("ref",))}}

    def run(context=1):
        return cache.reuse("scores", "links aliases", context, compute)

    expected = run()
    rows["other"]["sha256"] = "new"
    assert run() == expected and len(calls) == 1
    rows["aliases"]["sha256"] = "new"
    assert run() == expected and len(calls) == 2
    assert run(2) == expected and len(calls) == 3
    path = tmp_path / "scores.json"
    path.write_bytes(path.read_bytes()[:-5])
    assert run(2) == expected and len(calls) == 4
    monkeypatch.setattr(cache, "recipe", lambda: "changed")
    assert run(2) == expected and len(calls) == 5
    monkeypatch.delenv("TSUGIITO_AGGREGATES")
    assert run(2) == expected and len(calls) == 6


def test_build_reuse(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import pytest
    pytest.importorskip("fcntl")
    import monthly_update as monthly

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "pipeline").mkdir()
    table = repo / "pipeline/data_manifest.tsv"
    table.write_text("first")
    job = SimpleNamespace(dir=tmp_path / "runs/one", repo=repo, state={}, data=tmp_path, cache=tmp_path)
    job.dir.mkdir(parents=True)
    calls = []

    def run(command, path, *args, **kwargs):
        calls.append(path.name)
        if path.name == "run_all.sh":
            out = args[-1]
            (out / "web").mkdir(parents=True)
            (out / "web/cards").write_text("cards")
        else:
            (args[-1] / "extra").write_text("extra")

    monkeypatch.setattr(monthly, "run", run)
    monkeypatch.setattr(monthly, "profile_table", lambda job: "profiles")
    monthly.build(job, job.dir / "cards", False)
    monthly.build(job, job.dir / "build", True)
    assert calls == ["run_all.sh", "run_after_build.sh"]
    job.dir = tmp_path / "runs/two"
    job.dir.mkdir()
    monthly.build(job, job.dir / "build", True)
    assert len(calls) == 2 and (job.dir / "build/web/extra").is_file()
    (tmp_path / "runs/one/build/web/cards").write_text("damaged")
    monthly.build(job, job.dir / "build", True)
    assert calls[2:] == ["run_after_build.sh"]
    table.write_text("changed")
    monthly.build(job, job.dir / "build", True)
    assert calls[3:] == ["run_all.sh", "run_after_build.sh"]
