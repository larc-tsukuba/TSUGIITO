"""The comparison of every file the page fetches (pipeline/verify.py)."""
import importlib.util
import json
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("verify", Path(__file__).parents[1] / "pipeline/verify.py")
verify = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verify)


def write(folder, built, files):
    folder.mkdir()
    (folder / "manifest.json").write_text(json.dumps({"sets": [{"name": "cards"}], "built": built}), encoding="utf-8")
    for name, text in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return folder


def test_compare_files(tmp_path):
    old = write(tmp_path / "old", "2026-12-09", {"details/A/1.json": "a", "imsr/1.json": "x", "gone.json": "g"})
    new = write(tmp_path / "new", "2026-12-13",
                {"details/A/1.json": "a", "imsr/1.json": "y", "cards.json": "whole set", "notes/2.json": "n"})
    assert verify.compare_files(old, new) == {
        "identical": ["details/A/1.json", "manifest.json"],  # the day of the build is not a difference
        "different": ["imsr/1.json"],
        "published only": ["gone.json"],
        "rebuilt only": ["notes/2.json"],  # the whole card set of a build is not a page file
    }
