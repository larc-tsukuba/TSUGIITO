"""Release-specific human review of redistribution rights. Keep evidence outside git."""
import csv
import io
import json


def checklist(version, commit, manifest):
    sources = {}
    keys = set()
    for row in csv.DictReader(io.StringIO(manifest), delimiter="\t"):
        key, source, terms = (row[field].strip() for field in ("key", "source", "licence"))
        if not all((key, source, terms)) or key in keys:
            raise ValueError("missing source, key or licence, or duplicate manifest key")
        keys.add(key)
        sources.setdefault(source, set()).add(terms)
    if not keys:
        raise ValueError("empty data manifest")
    for name in ("IMSR", "PubMed", "Web, downloads, GitHub and Zenodo notices"):
        sources.setdefault(name, set()).add("Check current terms and distribution scope")
    return {"version": version, "commit": commit, "reviewer": "",
            "sources": {name: {"terms": sorted(terms), "approved": False, "evidence": ""}
                        for name, terms in sorted(sources.items())}}


def pending(folder, expected):
    path = folder / "licence_review.json"
    if not path.exists():
        with path.open("x", encoding="utf-8") as out:
            json.dump(expected, out, indent=2, ensure_ascii=False)
    try:
        review = json.loads(path.read_text(encoding="utf-8"))
        if (review["version"], review["commit"]) != (expected["version"], expected["commit"]):
            return ["review belongs to another release or commit"]
        rows = review["sources"]
        if not isinstance(rows, dict) or rows.keys() != expected["sources"].keys():
            return ["source inventory changed"]
        missing = []
        for name, item in expected["sources"].items():
            row = rows[name]
            if (row["terms"] != item["terms"] or row["approved"] is not True
                    or not isinstance(row["evidence"], str) or not row["evidence"].strip()):
                missing.append(name)
        if not isinstance(review["reviewer"], str) or not review["reviewer"].strip():
            missing.append("reviewer")
        return missing
    except (ValueError, KeyError, TypeError):
        return ["invalid licence_review.json"]
