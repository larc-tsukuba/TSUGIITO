"""Resolve pipeline inputs through the data manifest.

Each row of data_manifest.tsv has a stable `key`. Code asks for an input by key, so a new release of a source
(a new file name or version) changes only the manifest, not the code.
"""

import csv
from functools import cache
from pathlib import Path

MANIFEST = Path(__file__).resolve().parent / "data_manifest.tsv"


@cache
def manifest_rows(path=MANIFEST):
    with Path(path).open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    keyed = {row["key"]: row for row in rows}
    if len(keyed) != len(rows):
        raise ValueError(f"Duplicate key in {path}")
    return keyed


def input_path(data_root, key):
    """Path of a data-root input under the manifest key."""
    return Path(data_root) / manifest_rows()[key]["local_path"]


def input_version(key):
    """The manifest's version or access date of an input."""
    return manifest_rows()[key]["version_or_access_date"]
