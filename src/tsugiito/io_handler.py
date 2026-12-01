from __future__ import annotations

import gzip
import json
import sys
from collections.abc import Iterator
from pathlib import Path


def parse_obo_file(file_path: str | Path) -> dict[str, dict[str, str]]:
    """Parse ontology file (OBO format) and extract term information.
    Returns dict with keys: id, name, is_a (parent terms), is_obsolete
    """
    ontology_terms = {}
    current_term_data = None
    with open(file_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()

            if line == "[Term]":
                current_term_data = {}
                continue

            if line.startswith("[") and line.endswith("]") and line != "[Term]":
                current_term_data = None
                continue

            if current_term_data is None:
                continue

            if ":" in line:
                key, value = line.split(":", 1)
                key = key.strip()
                value = value.strip()

                if key == "id":
                    current_term_data["id"] = value
                elif key == "name":
                    current_term_data["name"] = value
                elif key == "is_a":
                    if "is_a" not in current_term_data:
                        current_term_data["is_a"] = []
                    parent_id = value.split("!")[0].strip()
                    current_term_data["is_a"].append(parent_id)
                elif key == "is_obsolete":
                    current_term_data["is_obsolete"] = value.lower() == "true"

            if line == "" and current_term_data and "id" in current_term_data:
                if not current_term_data.get("is_obsolete", False):
                    ontology_terms[current_term_data["id"]] = current_term_data
                current_term_data = None

    return ontology_terms


def read_jsonl(path_jsonl: str | Path | None) -> Iterator[dict]:
    """
    Stream JSONL (.jsonl or .jsonl.gz). If path_jsonl is None or "-", read from stdin.
    Keeps the file open during iteration (no 'I/O operation on closed file').
    """
    # stdin
    if path_jsonl is None or str(path_jsonl) == "-" or path_jsonl == sys.stdin:
        for line in sys.stdin:
            if line.strip():
                yield json.loads(line)
        return

    # file / gzip
    p = Path(path_jsonl)
    open_func = gzip.open if p.suffix == ".gz" else open

    with open_func(p, "rt", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)
