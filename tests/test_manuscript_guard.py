"""Verify Web publication separately from submission of the manuscript."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import manuscript_guard as guard


def test_latest_is_not_the_last_passing_revision(tmp_path):
    with pytest.raises(SystemExit):
        guard.latest(tmp_path)
    for name in ("20261216_09", "20261216_10", ".pending-test"):
        (tmp_path / name).mkdir()
    latest = guard.latest(tmp_path)
    assert latest.name == "20261216_10"
    with pytest.raises(FileNotFoundError):
        guard.study(latest, tmp_path)


def test_cited_release_is_pinned_to_one_public_commit(tmp_path, monkeypatch):
    git = lambda *a: guard.subprocess.check_output(["git", *a], cwd=tmp_path, text=True).strip()
    git("init", "-q")
    git("-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-q", "--allow-empty", "-m", "study")
    commit = git("rev-parse", "HEAD")
    monkeypatch.setattr(guard, "candidate", lambda repo, sha: ("files of", sha))
    record = dict(data_version="abc-2026-12-18", doi="10.5281/zenodo.123", commit=commit)
    text = "archived on Zenodo (https://doi.org/10.5281/zenodo.123)."
    assert guard.cited_release(record, "abc-2026-12-18", text, tmp_path) == ("files of", commit)
    for change, reason in [(dict(data_version="abc-2026-12-17"), "another data version"),
                           (dict(doi="10.5281/zenodo.12"), "does not cite"),
                           (dict(doi="pending"), "no Zenodo version DOI"),
                           (dict(commit="HEAD"), "full commit ID"),
                           (dict(commit=commit[:10]), "full commit ID"),
                           (dict(commit="0" * 40), "does not contain")]:
        with pytest.raises(SystemExit, match=reason):
            guard.cited_release(dict(record, **change), "abc-2026-12-18", text, tmp_path)


def test_changed_card_with_identical_counts_and_manifest():
    meta = dict(stored=52455, default=38635, all=50478, threshold="1.461706", digest="same")
    reference = ({"docs/data/cards_index.json": "original"}, meta)
    guard.compare(reference, reference)
    with pytest.raises(SystemExit, match="cards_index"):
        guard.compare(reference, ({"docs/data/cards_index.json": "different"}, meta))
    with pytest.raises(SystemExit, match="threshold"):
        guard.compare(reference, (reference[0], dict(meta, threshold="1.188490")))


def test_version_change_never_masks_score_or_source_date():
    assert guard.download_hash(b"release,score\nold,2\n", "old") == guard.download_hash(b"release,score\nnew,2\n", "new")
    assert guard.download_hash(b"release,score\nold,2\n", "old") != guard.download_hash(b"release,score\nnew,3\n", "new")
    assert guard.download_hash(b"date\n2026-12-16", "2026-12-16") != guard.download_hash(b"date\n2026-12-17", "2026-12-17")


@pytest.mark.parametrize("failure", ["paper", "live", "remote", None])
def test_release_requires_all_checks(monkeypatch, failure):
    calls = []

    def verify(step):
        calls.append(step)
        guard.require(failure != step, step)

    monkeypatch.setattr(guard, "check", lambda *a, **kw: verify("paper"))
    monkeypatch.setattr(guard, "check_live", lambda *a: verify("live"))
    monkeypatch.setattr(guard.subprocess, "check_output", lambda *a, **kw: "changed" if failure == "remote" else "abc")
    monkeypatch.setattr(guard.subprocess, "run", lambda command, **kw: calls.append(command))

    def release():
        guard.create_release(".", "abc", "2026-12-16", "notes", "gh")

    if failure:
        with pytest.raises(SystemExit):
            release()
        assert calls == (["paper"] if failure == "paper" else ["paper", "live"])
    else:
        release()
        assert calls[:2] == ["paper", "live"]
        assert calls[2][calls[2].index("--target") + 1] == "abc"


def test_release_labels_can_change_without_changing_the_study():
    template = b"# TSUGIITO %s\nFile tsugiito_%s_cards.csv\nTSUGIITO, version %s."
    assert guard.download_hash(template % ((b"dev",) * 3), "dev") == guard.download_hash(
        template % ((b"2027.01",) * 3), "2027.01")


def test_statements_name_counts_threshold_and_release():
    meta = dict(stored=52455, default=38635, all=50478, threshold="1.461706", release="2026-12-18")
    text = ("All analyses used the archived TSUGIITO version 2026-12-18 (Online Resource 1). "
            "The study version provided 38,635 research cards. A minimum score of 1.461706. "
            "Across all 52,455 cards in the archive, coverage rose to 50,478 cards.")
    guard.check_statements(text, meta)
    guard.check_statements(text.replace("38,635 research", "38,635 default"), meta)
    for wrong, reason in [(("38,635 research cards", "38,635 cards"), "38,635"),
                          (("38,635 research cards", "38,635 stored cards"), "38,635"),
                          (("38,635", "138,635"), "38,635"),
                          (("52,455 cards", "52,455.5 cards"), "52,455"),
                          (("50,478", "50,4780"), "50,478"),
                          (("1.461706", "1.4617061"), "minimum score"),
                          (("version 2026-12-18", "version 2026-12-18.2"), "version"),
                          (("version 2026-12-18", "version 2026-12-17.2"), "version")]:
        with pytest.raises(SystemExit, match=reason):
            guard.check_statements(text.replace(*wrong), meta)


def test_web_review_requires_the_exact_tree_and_complete_checks():
    meta = {"release": "2026-01-01", "default": 10, "all": 11}
    checks = {name: {"passed": True, "evidence": "tested"} for name in
              ("science", "downloads", "tests", "browser", "redistribution")}
    review = {"tree_sha256": "abc", "metadata": meta, "development": "1" * 40, "checks": checks}
    guard.check_review(review, "abc", meta)
    with pytest.raises(SystemExit):
        guard.check_review(review, "changed", meta)
    with pytest.raises(SystemExit):
        guard.check_review(review, "abc", dict(meta, all=10))
    for item in checks.values():
        item["passed"] = False
        with pytest.raises(SystemExit):
            guard.check_review(review, "abc", meta)
        item["passed"] = True


def test_web_clearance_does_not_select_a_submission(tmp_path, monkeypatch):
    monkeypatch.setenv("TSUGIITO_MANUSCRIPTS", str(tmp_path))
    (tmp_path / "STATUS.md").write_text("No designated submission")
    with pytest.raises(SystemExit, match="author-designated"):
        guard.submission(tmp_path, "HEAD", "2026-01-01", "20260101_00")

def test_documentation_requires_both_reviews_and_unchanged_site(monkeypatch):
    meta = {"release": "2026-12-22", "default": 38943, "all": 50927}
    checks = {name: {"passed": True, "evidence": "tested"} for name in
              ("science", "downloads", "tests", "browser", "redistribution")}
    archive = {"tree_sha256": "old", "metadata": meta, "development": "1" * 40, "checks": checks}
    update = dict(archive, tree_sha256="new", development="2" * 40, archive_commit="3" * 40)
    monkeypatch.setattr(guard, "reviewed_tree", lambda repo, tag: "old")
    paths = [b"README.md", b"CITATION.cff"]

    def git_bytes(repo, command, *args):
        assert command in ("rev-parse", "diff")
        return b"3" * 40 if command == "rev-parse" else b"\0".join(paths) + b"\0"

    monkeypatch.setattr(guard, "git_bytes", git_bytes)

    def verify(review):
        guard.check_documentation(None, "HEAD", "tag", review, "new", meta)

    approved = dict(archive, documentation=update)
    verify(approved)
    for bad in (archive, dict(approved, tree_sha256="other"),
                dict(approved, documentation=dict(update, tree_sha256="other")),
                dict(approved, documentation=dict(update, checks={})),
                dict(approved, documentation=dict(update, archive_commit="4" * 40))):
        with pytest.raises(SystemExit):
            verify(bad)
    paths.append(b"docs/index.html")
    with pytest.raises(SystemExit, match="outside"):
        verify(approved)
