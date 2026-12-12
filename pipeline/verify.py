"""Compare every JSON field and the bytes of rebuilt and published cards.

What is published is the data the page fetches: an index of each card set, one file per card and the text they
share (tsugiito.web_data). Given those directories, this script compares the digest the manifest carries over
all of them and then every field of every card of every set. Given two card files instead, it compares those
two files, as it did when the whole of each set was one file.

The digest leaves out the files written after the build (pipeline/README.md), so with two directories the bytes
of every file the page fetches are compared as well, whatever wrote it. --strict exits with status 1 unless all
of them are identical.
"""

import argparse
import csv
import filecmp
import hashlib
import json
from collections import Counter
from pathlib import Path

from tsugiito.web_data import read_web_data

HERE = Path(__file__).resolve().parent
MISSING = object()


def load_cards(path):
    data = path.read_bytes()
    rows = json.loads(data)
    cards = {row["card_id"]: row for row in rows}
    if len(cards) != len(rows):
        raise ValueError(f"Duplicate card ID in {path}")
    return hashlib.sha256(data).hexdigest(), cards


def load_split(directory):
    """Every card of every set of a build of the web data, and the digest the manifest carries over its files."""
    manifest = json.loads((Path(directory) / "manifest.json").read_text(encoding="utf-8"))
    cards = {}
    for entry in manifest["sets"]:
        for card in read_web_data(directory, entry["name"])[1]:
            cards[card["card_id"]] = card
    return manifest["digest"], cards


def differences(old, new, path, key_orders):
    if isinstance(old, dict) and isinstance(new, dict):
        if old.keys() == new.keys() and list(old) != list(new):
            key_orders.add(path)
        for field in sorted(old.keys() | new.keys()):
            yield from differences(
                old.get(field, MISSING),
                new.get(field, MISSING),
                (*path, field),
                key_orders,
            )
    elif isinstance(old, list) and isinstance(new, list) and len(old) == len(new):
        for i, (left, right) in enumerate(zip(old, new, strict=True)):
            yield from differences(left, right, (*path, str(i)), key_orders)
    elif type(old) is not type(new) or old != new:
        yield path, old, new


def write_differences(reference, rebuilt, path):
    fields, changed_cards, order_changes = Counter(), set(), Counter()
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(("card_id", "field", "status", "published", "rebuilt"))
        for card_id in sorted(reference.keys() | rebuilt.keys()):
            orders = set()
            old, new = reference.get(card_id, MISSING), rebuilt.get(card_id, MISSING)
            changes = differences(old, new, (), orders)
            for parts, left, right in changes:
                changed_cards.add(card_id)
                fields[parts[0] if parts else "(card)"] += 1
                status = (
                    "rebuilt_only"
                    if left is MISSING
                    else "published_only"
                    if right is MISSING
                    else "changed"
                )
                writer.writerow(
                    (
                        card_id,
                        "/" + "/".join(parts),
                        status,
                        "" if left is MISSING else json.dumps(left, ensure_ascii=False),
                        ""
                        if right is MISSING
                        else json.dumps(right, ensure_ascii=False),
                    )
                )
            order_changes.update("/" + "/".join(parts) for parts in orders)
    return fields, changed_cards, order_changes


def page_files(directory):
    """Relative path of every file the page fetches. The whole card sets of a build (cards.json, cards_het.json, ...)
    are the complete data a release deposits; the page reads their indexes and details instead."""
    whole = {f"{entry['name']}.json" for entry in
             json.loads((directory / "manifest.json").read_text(encoding="utf-8"))["sets"]}
    return {path.relative_to(directory).as_posix() for path in directory.rglob("*") if path.is_file()} - whole


def compare_files(published, rebuilt):
    """{status: [relative path, ...]} over every file the page fetches, in either directory."""
    left, right = page_files(published), page_files(rebuilt)
    result = {"identical": [], "different": [], "published only": sorted(left - right),
              "rebuilt only": sorted(right - left)}
    for name in sorted(left & right):
        if name == "manifest.json":  # it also carries the day of the build, which says nothing about the data
            old, new = (json.loads((folder / name).read_text(encoding="utf-8")) for folder in (published, rebuilt))
            same = dict(old, built="") == dict(new, built="")
        else:
            same = filecmp.cmp(published / name, rebuilt / name, shallow=False)
        result["identical" if same else "different"].append(name)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rebuilt", type=Path, help="the web directory of a rebuild, or one cards file")
    parser.add_argument(
        "--reference", type=Path, default=HERE.parent / "docs/data"
    )
    parser.add_argument("--out", type=Path, default=HERE / "VERIFY.md")
    parser.add_argument("--strict", action="store_true",
                        help="Exit with status 1 unless every file the page fetches is byte-for-byte identical")
    args = parser.parse_args()
    load = (lambda path: load_split(path)) if args.reference.is_dir() else load_cards
    reference_hash, reference = load(args.reference)
    rebuilt_hash, rebuilt = load(args.rebuilt)
    detail = args.out.with_suffix(".diff.tsv")
    fields, changed, orders = write_differences(reference, rebuilt, detail)
    common = reference.keys() & rebuilt.keys()
    same_card_order = [key for key in reference if key in common] == [
        key for key in rebuilt if key in common
    ]
    identical = reference_hash == rebuilt_hash
    lines = [
        "# Release verification",
        "",
        f"The published data and the rebuild are **{'byte-for-byte identical' if identical else 'different'}**.",
        "",
        "| Data | Cards | SHA-256 |",
        "|---|---:|---|",
        f"| Published `{args.reference}` | {len(reference):,} | `{reference_hash}` |",
        f"| Rebuilt `{args.rebuilt}` | {len(rebuilt):,} | `{rebuilt_hash}` |",
    ]
    if not identical:
        lines.extend(
            [
                "",
                f"The files share {len(common):,} card IDs. "
                f"{len(reference.keys() - common):,} IDs appear only in the published file "
                f"and {len(rebuilt.keys() - common):,} only in the rebuild. "
                f"The shared cards are in {'the same' if same_card_order else 'a different'} order.",
                "",
                f"{len(changed):,} cards have field differences. "
                f"See the [field diff]({detail.name}) for both values.",
            ]
        )
        if fields:
            lines.extend(("", "| Field | Differences |", "|---|---:|"))
            lines.extend(
                f"| `{field}` | {count:,} |" for field, count in sorted(fields.items())
            )
        if orders:
            lines.extend(("", "| Object with reordered keys | Count |", "|---|---:|"))
            lines.extend(
                f"| `{path}` | {count:,} |" for path, count in sorted(orders.items())
            )
    unequal = []
    if args.reference.is_dir():
        files = compare_files(args.reference, args.rebuilt)
        unequal = [(name, status) for status, names in files.items() if status != "identical" for name in names]
        lines.extend(["", "## All files the page fetches", "",
                      f"{len(files['identical']):,} of {len(files['identical']) + len(unequal):,} files are "
                      "byte-for-byte identical, the files written after the build included."])
        if unequal:
            lines.extend(("", "| File | Status |", "|---|---|"))
            lines.extend(f"| `{name}` | {status} |" for name, status in unequal[:50])
            if len(unequal) > 50:
                lines.extend(("", f"{len(unequal) - 50:,} more files are not listed."))
    lines.extend(
        [
            "",
            "## Reproduce",
            "",
            "Set up Python and the pinned inputs as described in the [pipeline guide](README.md). "
            "From the repository root, run the following commands.",
            "",
            "```bash",
            "pipeline/fetch_data.sh /path/to/data --check",
            "pipeline/run_all.sh --data-root /path/to/data --out ./card-build",
            '"${PYTHON:-python}" pipeline/verify.py ./card-build/web',
            "```",
        ]
    )
    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if not changed:
        # a table of no differences holds nothing to read, and the note links to it only when there are some
        detail.unlink(missing_ok=True)
    print(f"{len(changed):,} cards with field differences" + (f"; {detail}" if changed else ""))
    if args.reference.is_dir():
        print(f"{len(unequal):,} files not identical: {unequal[:10]}")
    if args.strict and (unequal or not identical):
        parser.exit(1, "The rebuild differs from the published data\n")


if __name__ == "__main__":
    main()
