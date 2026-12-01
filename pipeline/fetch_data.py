"""Fetch version-pinned inputs, or verify an existing read-only archive."""

import argparse
import csv
import hashlib
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def matches(path, expected):
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data_root", type=Path)
    parser.add_argument(
        "--cell-profiles",
        type=Path,
        help="Verify the optional pinned CPM table instead of the pseudobulk inputs",
    )
    parser.add_argument(
        "--check", action="store_true", help="Check local inputs without downloading"
    )
    args = parser.parse_args()
    errors, checked = [], 0
    with (HERE / "data_manifest.tsv").open(encoding="utf-8", newline="") as manifest:
        for item in csv.DictReader(manifest, delimiter="\t"):
            location = item["location"]
            if (location == "snapshot" and args.cell_profiles is None) or (
                item["source"] == "Tabula Muris Senis pseudobulk"
                and args.cell_profiles is not None
            ):
                continue
            if location == "repo":
                path = HERE.parent / item["local_path"]
            elif location == "snapshot":
                path = args.cell_profiles
            else:
                path = args.data_root / item["local_path"]
            expected = item["sha256"]
            if matches(path, expected):
                checked += 1
                continue
            if path.exists() or args.check or item["fetch"] != "download":
                errors.append(
                    f"{path}: {'checksum mismatch' if path.exists() else 'missing'} (source {item['url']})"
                )
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                dir=path.parent, prefix=".download-", delete=False
            ) as stream:
                temporary = Path(stream.name)
            try:
                status = subprocess.run(
                    [
                        "curl",
                        "--fail",
                        "--silent",
                        "--show-error",
                        "--location",
                        "--output",
                        str(temporary),
                        item["url"],
                    ],
                    check=False,
                )
                if status.returncode or not matches(temporary, expected):
                    errors.append(
                        f"{path}: remote snapshot unavailable or checksum mismatch ({item['url']})"
                    )
                    continue
                temporary.replace(path)
                checked += 1
            finally:
                temporary.unlink(missing_ok=True)
    print(f"{checked} inputs match their pinned checksums")
    if errors:
        parser.exit(1, "\n".join(errors) + "\n")


if __name__ == "__main__":
    main()
