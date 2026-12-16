import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
pytest.importorskip("fcntl")
import monthly_update as monthly
import publish_release as publish
from licence_review import checklist, pending

MANIFEST = (ROOT / "pipeline/data_manifest.tsv").read_text(encoding="utf-8")


@pytest.mark.parametrize("quality", [True, False])
def test_review_and_resume(tmp_path, monkeypatch, quality):
    state = {"stopped": quality, "commit": "abc", "done": {"commit": 1}, "new_impc": False}
    job = SimpleNamespace(state=state, dir=tmp_path, repo=ROOT, version="2027.01", save=lambda: None)
    monkeypatch.setattr(monthly, "git", lambda *args: MANIFEST)
    report = tmp_path / "report.md"
    report.write_text("report")
    monthly.review_licences(job)
    assert {"IMSR", "PubMed", "CollecTRI"} <= set(state["licence_pending"])
    with pytest.raises(SystemExit):
        publish.refusal(state, True)
    path = tmp_path / "licence_review.json"
    data = json.loads(path.read_text())
    data["reviewer"] = "test"
    for row in data["sources"].values():
        row.update(approved=True, evidence="test only")
    path.write_text(json.dumps(data))
    monthly.review_licences(job)
    assert state["stopped"] is quality and report.read_text() == "report"
    assert pending(tmp_path, checklist("2027.02", "abc", MANIFEST))
    assert pending(tmp_path, checklist("2027.01", "xyz", MANIFEST))
    assert pending(tmp_path, checklist("2027.01", "abc", MANIFEST.replace("CC BY", "changed")))
    data["sources"]["IMSR"]["evidence"] = " "
    path.write_text(json.dumps(data))
    monthly.review_licences(job)
    assert state["licence_pending"] == ["IMSR"] and state["stopped"]
    path.write_text("{")
    monthly.review_licences(job)
    assert state["stopped"]


def test_publish_rechecks_before_copy(tmp_path, monkeypatch):
    folder = tmp_path / "runs/2027.01"
    folder.mkdir(parents=True)
    state = {"stopped": False, "done": {"commit": 1}, "commit": "abc", "new_impc": True, "licence_pending": []}
    (folder / "state.json").write_text(json.dumps(state))
    monkeypatch.setattr(sys, "argv", ["publish", "--approved", "--version", "2027.01", "--home", str(tmp_path)])
    monkeypatch.setattr(publish, "check_identity", lambda repo: None)
    monkeypatch.setattr(publish, "merge", lambda *args: None)
    monkeypatch.setattr(publish, "git", lambda *args: MANIFEST)
    monkeypatch.setattr(publish, "copy_tree", lambda *args: pytest.fail("unexpected copy"))
    with pytest.raises(SystemExit, match="licence review"):
        publish.main()
    path = folder / "licence_review.json"
    review = json.loads(path.read_text())
    review["reviewer"] = "test"
    for row in review["sources"].values():
        row.update(approved=True, evidence="test only")
    path.write_text(json.dumps(review))
    with pytest.raises(SystemExit, match="content changed"):
        publish.main()
