"""The data manifest names every input the pipeline asks for by key."""

import re
import sys
from pathlib import Path

PIPELINE = Path(__file__).resolve().parents[1] / "pipeline"
sys.path.insert(0, str(PIPELINE))

from inputs import input_path, input_version, manifest_rows  # noqa: E402


def test_keys_and_paths_are_unique():
    rows = manifest_rows()
    paths = [row["local_path"] for row in rows.values()]
    assert len(set(paths)) == len(paths)
    assert all(re.fullmatch(r"[a-z0-9_]+", key) for key in rows)


def test_every_key_in_the_code_is_in_the_manifest():
    used = set()
    for source in [*PIPELINE.glob("*.py"), *PIPELINE.glob("refresh/*.py")]:
        text = source.read_text(encoding="utf-8")
        used |= set(re.findall(r"input_path\([^,]+,\s*\"([a-z0-9_]+)\"\)", text))
        used |= set(re.findall(r"input_version\(['\"]([a-z0-9_]+)['\"]\)", text))
    assert used, "no manifest keys found in the pipeline code"
    assert used <= set(manifest_rows())


def test_resolution():
    assert input_path("/data", "string_links").as_posix().endswith(
        manifest_rows()["string_links"]["local_path"]
    )
    assert input_version("string_links") == manifest_rows()["string_links"]["version_or_access_date"]
