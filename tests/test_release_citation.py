"""Local release simulation. The two remotes are temporary repositories with no network access."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import release_citation as sync

VERSION = "2026-12-18"
DOI = "10.5281/zenodo.25359514"
DATE = "2026-12-17"
RECORD = {"id": 25359514, "doi": DOI, "conceptdoi": sync.CONCEPT,
          "metadata": {"version": VERSION, "publication_date": DATE, "related_identifiers": [
              {"identifier": f"https://github.com/{sync.PUBLIC}/tree/{VERSION}", "relation": "isSupplementTo"}]}}
CFF = 'version: "2026-12-18"\ndate-released: 2026-12-18\ndoi: ' + sync.CONCEPT


def test_version_record():
    assert sync.archive(RECORD, VERSION) == (DOI, DATE)
    assert sync.archive(RECORD, "2026-12-22") is None
    for invalid in [{"doi": sync.CONCEPT}, {"conceptdoi": DOI}, {"id": 1},
                    {"metadata": dict(RECORD["metadata"], related_identifiers=[])}]:
        with pytest.raises(SystemExit):
            sync.archive(dict(RECORD, **invalid), VERSION)
    cited = sync.citation(CFF, VERSION, DATE, DOI)
    assert DATE in cited and DOI in cited
    pending = sync.citation(cited, "2027.01", "2027-01-01")
    assert DOI not in pending and sync.CONCEPT in pending


def test_incomplete_record_times_out_without_writing(monkeypatch):
    times = iter([0, 86410])
    monkeypatch.setattr(sync.time, "monotonic", lambda: next(times))
    def offline(*args, **kwargs):
        raise OSError("offline")
    monkeypatch.setattr(sync.urllib.request, "urlopen", offline)
    with pytest.raises(SystemExit, match="Retry"):
        sync.wait_archive(VERSION)


def repository(tmp, name):
    git = sync.local_git
    repo = tmp / name
    repo.mkdir()
    remote = tmp / (name + ".git")
    git(tmp, "init", "--bare", "-q", str(remote))
    git(repo, "init", "-q", "-b", "main")
    git(repo, "remote", "add", "origin", str(remote))
    for filename in ("docs/data/manifest.json", "pipeline/data_manifest.tsv", "src/tsugiito/hypothesis_builder.py"):
        target = repo / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({"release": VERSION}))
    (repo / sync.CFF).write_text(CFF + "\n")
    git(repo, "add", ".")
    git(repo, "-c", "user.name=Test", "-c", "user.email=unit@example.org", "commit", "-qm", "Fixture")
    git(repo, "tag", VERSION)
    git(repo, "push", "-q", "--tags", "origin", "main")
    return repo


@pytest.mark.parametrize("failure", ["none", "paper", "wrong remote", "dirty", "wrong version"])
def test_sync(tmp_path, monkeypatch, failure):
    dev, pub = (repository(tmp_path, name) for name in ("dev", "public"))
    heads = {repo:sync.local_git(repo, "rev-parse", "HEAD") for repo in (dev, pub)}
    pushes = []
    def git(repo, *args):
        if args[:2] == ("remote", "get-url"):
            if failure == "wrong remote":
                return "https://github.com/other/TSUGIITO"
            return "https://github.com/" + (sync.DEV if repo == dev else sync.PUBLIC)
        if args[0] == "push":
            pushes.append(repo)
        if failure == "wrong version" and args[0] == "show" and "manifest" in args[1]:
            return '{"release":"old"}'
        return sync.local_git(repo, *args)

    def verify(*args, **kwargs):
        if failure == "paper":
            raise SystemExit("paper mismatch")
    monkeypatch.setattr(sync, "wait_archive", lambda version: (DOI, DATE))
    if failure == "dirty":
        (pub / "unrelated").write_text("Keep this edit")
    if failure != "none":
        with pytest.raises(SystemExit):
            sync.finish(dev, pub, VERSION, verify, verify, git)
        assert not pushes
        return
    for _ in range(2):
        assert sync.finish(dev, pub, VERSION, verify, verify, git) == DOI
    assert pushes == [dev, pub]
    for repo in (dev, pub):
        assert git(repo, "diff", "--name-only", VERSION, "HEAD") == sync.CFF
        assert git(repo, "show", VERSION + ":" + sync.CFF) == CFF
        assert git(repo, "show", "HEAD:" + sync.CFF) == sync.citation(CFF, VERSION, DATE, DOI)
        assert sync.remote(git, repo, "refs/tags/" + VERSION) == heads[repo]


def test_prepare(tmp_path, monkeypatch):
    monkeypatch.setattr(sync, "preflight", lambda *args: "abc")
    cited = sync.citation(CFF, VERSION, DATE, DOI)
    with pytest.raises(SystemExit, match="already has a DOI"):
        sync.prepare(tmp_path, VERSION, lambda *args: cited)
    assert not (tmp_path / sync.CFF).exists()
    sync.prepare(tmp_path, "2027.01", lambda *args: cited)
    text = (tmp_path / sync.CFF).read_text()
    assert 'version: "2027.01"' in text and sync.CONCEPT in text and DOI not in text
