"""What may be published without the author, and the citation file of a version."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))

pytest.importorskip("fcntl")  # the update runs on Linux only

import monthly_update  # noqa: E402
import publish_release  # noqa: E402


def test_refusal():
    state = {"done": {"commit": 0.1}, "stopped": False, "new_impc": False}
    assert publish_release.refusal(state, approved=False) is None
    assert publish_release.refusal(state | {"new_impc": True}, approved=False)
    assert publish_release.refusal(state | {"new_impc": True}, approved=True) is None
    for wrong in ({"stopped": True}, {"done": {}}):
        with pytest.raises(SystemExit):
            publish_release.refusal(state | wrong, approved=True)


def test_only_texts_may_change_after_the_build():
    for name, text in (("docs/index.html", True), ("docs/download.html", True), ("docs/files/files.json", False), ("README.md", True), ("notes/ROADMAP.md", True), ("docs/data/manifest.json", False),
                       ("pipeline/build.py", False), ("pipeline/README.md", False), ("src/tsugiito/data/imsr_strains.tsv", False)):
        assert bool(publish_release.TEXTS.match(name)) == text, name


def test_citation():
    text = publish_release.citation((ROOT / "CITATION.cff").read_text(encoding="utf-8"), "2027.01", "2027-01-02")
    assert 'version: "2027.01"\n' in text and "date-released: 2027-01-02\n" in text
    assert "doi: 10.5281/zenodo.24732717\n" in text  # the DOI of all versions


def test_root_of_takes_the_snapshot_with_the_same_files(tmp_path):
    head = "key\tlocation\tlocal_path\tsha256\n"
    for month, checksum in (("2027-01", "aa"), ("2027-02", "bb")):
        (tmp_path / month).mkdir()
        (tmp_path / month / "data_manifest.tsv").write_text(f"{head}mgi\tdata\tmgi.rpt\t{checksum}\n")
    wanted = tmp_path / "wanted.tsv"
    for checksum, root in (("aa", tmp_path / "2027-01"), ("bb", tmp_path / "2027-02"), ("cc", monthly_update.DATA)):
        wanted.write_text(f"{head}mgi\tdata\tmgi.rpt\t{checksum}\n")
        assert monthly_update.root_of(wanted, tmp_path) == root


def test_mismatch_stops_before_either_push_even_with_approval(tmp_path, monkeypatch):
    import json

    version = "2027.01"
    run = tmp_path / "runs" / version
    run.mkdir(parents=True)
    state = {"done": {"commit": 1}, "commit": "a", "new_impc": True,
             "stopped": False, "licence_pending": []}
    (run / "state.json").write_text(json.dumps(state))
    monkeypatch.setattr(sys, "argv", ["publish_release.py", "--home", str(tmp_path), "--version", version,
                                    "--approved", "--publish"])
    for name in ("check_identity", "merge", "copy_tree", "checklist", "pending"):
        monkeypatch.setattr(publish_release, name, lambda *args: None)

    def local_git(repo, command, *args):
        if command == "push":
            pytest.fail("a push was attempted")
        if command == "diff":
            return ""
        if command == "show" and args[0].endswith("CITATION.cff"):
            return 'version: "2027.01"\ndate-released: 2027-01-01\ndoi: 10.5281/zenodo.24732717'
        return "abc"

    def mismatch(*args, **kwargs):
        raise SystemExit("manuscript mismatch")

    monkeypatch.setattr(publish_release, "git", local_git)
    monkeypatch.setattr(publish_release.manuscript_guard, "check", mismatch)
    with pytest.raises(SystemExit, match="manuscript mismatch"):
        publish_release.main()


def test_retry_syncs_only_the_existing_release(tmp_path, monkeypatch):
    import json

    version = "2027.01"
    run = tmp_path / "runs" / version
    run.mkdir(parents=True)
    state = run / "state.json"
    state.write_text(json.dumps({"done": {"commit": 1}, "published": "2027-01-02",
                                 "new_impc": False, "stopped": False}))
    args = ["publish_release.py", "--home", str(tmp_path), "--version", version]
    monkeypatch.setattr(sys, "argv", args)
    monkeypatch.setattr(publish_release, "check_identity", lambda repo: None)
    monkeypatch.setattr(publish_release, "merge", lambda *args: pytest.fail("unexpected merge"))
    calls = []

    def finish(dev, pub, version, *args):
        calls.append(version)
        return "10.5281/zenodo.123456"

    monkeypatch.setattr(publish_release.release_citation, "finish", finish)
    publish_release.main()
    assert not calls
    args.append("--publish")
    publish_release.main()
    publish_release.main()
    assert calls == [version]
    assert json.loads(state.read_text())["version_doi"] == "10.5281/zenodo.123456"
