"""A difference or missing paper must block the public push and the DOI-producing release."""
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
        guard.study(latest)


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
