"""Compare every JSON field and the bytes of rebuilt and published cards."""

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
MISSING = object()


def load_cards(path):
    data = path.read_bytes()
    rows = json.loads(data)
    cards = {row["card_id"]: row for row in rows}
    if len(cards) != len(rows):
        raise ValueError(f"Duplicate card ID in {path}")
    return hashlib.sha256(data).hexdigest(), cards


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rebuilt", type=Path)
    parser.add_argument(
        "--reference", type=Path, default=HERE.parent / "docs/data/cards.json"
    )
    parser.add_argument("--out", type=Path, default=HERE / "VERIFY.md")
    args = parser.parse_args()
    reference_hash, reference = load_cards(args.reference)
    rebuilt_hash, rebuilt = load_cards(args.rebuilt)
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
        f"The two files are **{'byte-for-byte identical' if identical else 'different'}**.",
        "",
        "| File | Cards | SHA-256 |",
        "|---|---:|---|",
        f"| Published `docs/data/cards.json` | {len(reference):,} | `{reference_hash}` |",
        f"| Rebuilt `web/cards.json` | {len(rebuilt):,} | `{rebuilt_hash}` |",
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
            '"${PYTHON:-python}" pipeline/verify.py ./card-build/web/cards.json',
            "```",
        ]
    )
    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(changed):,} cards with field differences; {detail}")


if __name__ == "__main__":
    main()
