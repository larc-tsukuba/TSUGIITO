"""Fetch version-pinned inputs, verify an existing read-only archive, or take a new dated snapshot.

The `fetch` column of the manifest says how a snapshot gets an input:
  download  from its URL. An input with a release in its file name (IMPC, Ensembl Compara, STRING, COXPRESdb) first has its
            row moved to the newest release, and is not downloaded again while the release stays the same.
  biogrid   one species file of the newest BioGRID release, out of the archive of all species.
  tms       derived together when the Figshare raw file inventory changes.
  manual    carried over from the previous snapshot; a person puts a new version there.
  bundled   part of the repository.
Every file that changed is inspected (`inspect`) against the one it replaces before the snapshot counts as complete.
"""

import argparse
import csv
import datetime
import hashlib
import os
import shutil
import gzip
import json
import re
import subprocess
import sys
import tempfile
import time
import zipfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
AGENT = "tsugiito-build/1.0"  # a generic client name; no contact details are sent
IMPC_RELEASE = "https://www.mousephenotype.org/data/release.json"
ENSEMBL_RELEASES = "https://ftp.ensembl.org/pub/"
STRING_RELEASE = "https://string-db.org/api/json/version"
COXPRESDB_FILES = "https://coxpresdb.jp/download/"
STRING_KEYS = ("string_links", "string_aliases")
# inputs with a release in their file name; a file of the same release is not downloaded again
RELEASED = {"impc_assertions", "impc_statistical_results", "ensembl_paralog", "coxpresdb", *STRING_KEYS}
# exit statuses of curl: no connection, or one that was broken off; a server that does not send the rest of a file
BROKEN, NO_RANGE = {5, 6, 7, 16, 18, 28, 35, 52, 55, 56, 92}, 33
READ_BY_NAME = {"gencc"}  # other columns do no harm: the build stops when one of the columns it reads is missing
LEAST_SHARE = 0.8  # a new file that holds less than this share of the previous one is taken to be cut off
# sources that may fail without stopping an update: the previous file is used and the failure reported
MAY_FAIL = {"signor_human", "signor_mouse", "biogrid_mouse", "biogrid_human", "corum", "orphanet", "coxpresdb", *STRING_KEYS}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def matches(path, expected):
    return path.is_file() and digest(path) == expected


def transfer(url, path, pause=20):
    """Download url to path with curl; False when it fails. A transfer the server breaks off goes on where it stopped, as long as the
    server still has the same file (ETag): the MGI server closes the connection after some hundred megabytes of its database dump."""
    command = ["curl", "--fail", "--silent", "--show-error", "--location", "--http1.1", "--retry", "3", "--retry-delay", "20",
               "--user-agent", AGENT, "--write-out", "%header{etag}", "--output", str(path), url]
    result = subprocess.run(command, check=False, capture_output=True, text=True)
    etag, failures = result.stdout.strip(), 0
    while result.returncode in BROKEN and failures < 5:
        size = path.stat().st_size if path.exists() else 0
        goes_on = size and etag.startswith('"')
        result = subprocess.run([*command, *(("--continue-at", "-", "--header", f"If-Range: {etag}") if goes_on else ())],
                                check=False, capture_output=True, text=True)
        if goes_on and result.returncode == NO_RANGE:  # another file, or a server that sends whole files only
            path.unlink()
            result = subprocess.run(command, check=False, capture_output=True, text=True)
            etag = result.stdout.strip()
        if result.returncode in BROKEN and path.exists() and path.stat().st_size <= size:
            failures += 1
            time.sleep(pause * failures)
    if result.returncode:
        print(f"{url}: {result.stderr.strip()}", file=sys.stderr)
    return result.returncode == 0


def download(url, path):
    """Download url to path through a temporary file; return the new file's SHA-256 or None."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".download-", delete=False) as stream:
        temporary = Path(stream.name)
    try:
        if not transfer(url, temporary):
            return None
        temporary.replace(path)
        return digest(path)
    finally:
        temporary.unlink(missing_ok=True)


def link_or_copy(source, destination):
    """Hard-link source to destination (same volume), else copy it."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.unlink(missing_ok=True)
    try:
        os.link(source, destination)
    except OSError:
        shutil.copy2(source, destination)


def read_manifest(path):
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        return reader.fieldnames, list(reader)


def write_manifest(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read_url(url):
    """The text behind a URL, or None."""
    result = subprocess.run(["curl", "--fail", "--silent", "--location", "--retry", "3", "--retry-delay", "20",
                             "--user-agent", AGENT, url], capture_output=True, check=False)
    return None if result.returncode else result.stdout.decode("utf-8", errors="replace")


def move_release(item, old, new):
    """Point a manifest row at another release of the same source."""
    item["url"], item["local_path"] = (item[field].replace(old, new) for field in ("url", "local_path"))
    item["version_or_access_date"] = new


def release_number(version):
    """The numbers of a release name, for comparing two releases: v12.5 is (12, 5)."""
    return tuple(map(int, re.findall(r"\d+", version)))


def resolve_releases(rows, read=read_url):
    """Move the rows of the RELEASED inputs to the newest release. Returns {source: (old, new)}, the errors and the warnings.

    An update cannot go on without knowing the release of IMPC or Ensembl; for STRING and COXPRESdb the previous file is used.
    """
    keyed, moved, errors, warnings = {row.get("key"): row for row in rows}, {}, [], []
    if item := keyed.get("impc_assertions"):
        old, text = item["version_or_access_date"], read(IMPC_RELEASE)
        new = json.loads(text)["dataReleaseVersion"] if text else None
        if new is None:
            errors.append(f"IMPC release unknown ({IMPC_RELEASE})")
        elif new != old:
            moved["IMPC"] = (old, new)
            for key in ("impc_assertions", "impc_statistical_results"):
                move_release(keyed[key], old, new)
    if item := keyed.get("ensembl_paralog"):
        old, text = item["version_or_access_date"], read(ENSEMBL_RELEASES)
        numbers = [int(n) for n in re.findall(r"release-(\d+)/", text or "")]
        if not numbers:
            errors.append(f"Ensembl release unknown ({ENSEMBL_RELEASES})")
        # a release directory can appear before its homologies do; the newest one that holds the file is taken
        for number in sorted((n for n in numbers if n > int(old)), reverse=True):
            url = item["url"].replace(f"release-{old}", f"release-{number}").replace(f"Compara.{old}.",
                                                                                    f"Compara.{number}.")
            folder, name = url.rsplit("/", 1)
            if name in (read(folder + "/") or ""):
                item.update(url=url, version_or_access_date=str(number),
                            local_path=item["local_path"].replace(f"Compara.{old}.", f"Compara.{number}."))
                moved["Ensembl Compara"] = (old, str(number))
                break
    if item := keyed.get("string_links"):
        old = item["version_or_access_date"]
        found = re.search(r'"string_version": *"([\d.]+)"', read(STRING_RELEASE) or "")
        if not found:
            warnings.append(f"STRING release unknown ({STRING_RELEASE}); {old} is used")
        elif release_number(new := f"v{found[1]}") > release_number(old):
            moved["STRING"] = (old, new)
            for key in STRING_KEYS:
                move_release(keyed[key], old, new)
    if item := keyed.get("coxpresdb"):
        # the page links the file of each mouse release that combines microarray and RNA-seq data (Mmu-u)
        old = item["version_or_access_date"]
        files = re.findall(r'"(https://zenodo\.org/records?/\d+/files/(Mmu-u\.(v\d+-\d+)\.[^"/]+\.z\.d\.zip))"',
                           read(COXPRESDB_FILES) or "")
        if not files:
            warnings.append(f"COXPRESdb release unknown ({COXPRESDB_FILES}); {old} is used")
        else:
            url, name, version = max(files, key=lambda file: release_number(file[2]))
            if release_number(version) > release_number(old):
                folder = item["local_path"].rsplit("/", 1)[0]
                item.update(url=url, version_or_access_date=f"Mmu {version}", local_path=f"{folder}/CoExpressDB-{name}")
                moved["COXPRESdb"] = (old, f"Mmu {version}")
    return moved, errors, warnings


def lines_of(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", errors="replace", newline="") as stream:
        yield from stream


def shape(path):
    """(number of lines, most common number of fields among the first 1,000 lines that are not comments)."""
    separator = "," if ".csv" in path.name else "\t"
    count, fields = 0, Counter()
    for count, line in enumerate(lines_of(path), 1):
        if count <= 1000 and not line.startswith(("!", "#")):
            fields[line.count(separator) + 1] += 1
    return count, fields.most_common(1)[0][0] if fields else 0


def loss(count, previous, unit):
    """Why a file with `count` units is too small to replace one with `previous`; "" when it is not."""
    if count < LEAST_SHARE * previous:
        return f"{count:,} {unit}, less than {LEAST_SHARE:.0%} of the previous {previous:,}"
    return ""


def inspect(path, previous):
    """What is wrong with a new file, compared with the one it replaces; "" when nothing is."""
    if path.suffix == ".dump":
        return loss(path.stat().st_size, previous.stat().st_size, "bytes")
    try:
        if path.suffix == ".zip":
            with zipfile.ZipFile(path) as new, zipfile.ZipFile(previous) as old:
                if broken := new.testzip():
                    return f"damaged member {broken}"
                return loss(len(new.namelist()), len(old.namelist()), "members") or loss(
                    *(sum(member.file_size for member in archive.infolist()) for archive in (new, old)), "bytes")
        (count, width), (old_count, old_width) = shape(path), shape(previous)
    except (OSError, EOFError, zipfile.BadZipFile) as error:
        return f"unreadable: {error}"
    if problem := loss(count, old_count, "lines"):
        return problem
    if width != old_width and path.suffix not in (".xml", ".obo"):
        return f"{width} columns instead of {old_width}"
    return ""


def fetch_biogrid(items, data_root):
    """Extract the species files of the newest BioGRID release; {key: (version, relative path, SHA-256)}."""
    archive = data_root / "biogrid_latest.zip"
    if download(items[0]["url"], archive) is None:
        return {}
    found = {}
    try:
        with zipfile.ZipFile(archive) as packed:
            for item in items:
                species = re.search(r"ORGANISM-([A-Za-z_]+)-", item["local_path"])[1]
                member = next(name for name in packed.namelist()
                              if re.fullmatch(rf"BIOGRID-ORGANISM-{species}-[\d.]+\.tab3\.txt", name))
                version = re.search(r"-([\d.]+)\.tab3", member)[1]
                path = data_root / Path(item["local_path"]).parent / member
                path.parent.mkdir(parents=True, exist_ok=True)
                # A resumed snapshot may already have a hard link to the previous release.
                path.unlink(missing_ok=True)
                with packed.open(member) as source, path.open("xb") as target:
                    shutil.copyfileobj(source, target)
                found[item["key"]] = (version, path.relative_to(data_root).as_posix(), digest(path))
    except (zipfile.BadZipFile, StopIteration):
        return {}
    finally:
        archive.unlink(missing_ok=True)
    return found


def snapshot(args, fields, rows):
    """Download every `download` input into a new data root and carry `manual` inputs over from the previous root.

    An input whose content did not change is hard-linked to the previous file, so a monthly snapshot stores only
    the changed files. The new manifest records the new checksums and, for changed downloads, the access date.
    """
    today = args.date or datetime.date.today().isoformat()
    errors, warnings, changed = [], [], []
    moved, unknown, unread = ({}, [], []) if args.keep_releases else resolve_releases(rows)
    errors += unknown
    warnings += unread
    old_rows = {row["key"]: row for row in read_manifest(args.manifest)[1]}
    biogrid_items = [item for item in rows if item["fetch"] == "biogrid"]
    biogrid = fetch_biogrid(biogrid_items, args.data_root) if biogrid_items else {}

    # what an interrupted snapshot has already downloaded is not asked for again
    journal = args.data_root / "downloaded.json"
    fetched = json.loads(journal.read_text(encoding="utf-8")) if journal.exists() else {}

    def keep(item, old):
        """Use the previous file of an input; False when it is not there."""
        if not matches(args.snapshot_from / old["local_path"], old["sha256"]):
            errors.append(f"{old['local_path']}: missing or changed in {args.snapshot_from}")
            return False
        item.update(old)
        link_or_copy(args.snapshot_from / old["local_path"], args.data_root / old["local_path"])
        return True

    derived = {row["key"]: row for row in rows if row["fetch"] == "tms"}
    if derived:
        from tms import refresh
        changed.extend(refresh(args, derived, read_url, download, link_or_copy, digest, warnings))
    for item in rows:
        if item["location"] != "data" or item["fetch"] == "tms":
            continue
        old = old_rows[item["key"]]
        # a file named after a release that has not changed is the same file
        pinned = item["key"] in RELEASED and item["version_or_access_date"] == old["version_or_access_date"]
        if item["fetch"] == "manual" or pinned:
            keep(item, old)
            continue
        if item["fetch"] == "biogrid":
            version, relative, new_hash = biogrid.get(item["key"], (None, None, None))
        else:
            relative = item["local_path"]
            path, (url, new_hash) = args.data_root / relative, fetched.get(item["key"], (None, None))
            if url != item["url"] or not matches(path, new_hash):
                new_hash = download(item["url"], path)
                fetched[item["key"]] = (item["url"], new_hash)
                journal.write_text(json.dumps(fetched, indent=1) + "\n", encoding="utf-8")
            version = item["version_or_access_date"] if item["version_or_access_date"] != old[
                "version_or_access_date"] else f"{today} downloaded"
        # a file of a new release can have the content of the previous one (the aliases of STRING 12.0 and 12.5)
        if new_hash == old["sha256"] and item["key"] not in RELEASED:
            keep(item, old)
            continue
        problem = "download failed" if new_hash is None else inspect(
            args.data_root / relative, args.snapshot_from / old["local_path"])
        if "columns instead of" in problem and item["key"] in READ_BY_NAME:
            warnings.append(f"{item['key']}: {problem}; the columns are read by name")
            problem = ""
        if problem and new_hash and item["key"] in args.accept:
            warnings.append(f"{item['key']}: {problem}; accepted by the author")
            problem = ""
        if problem and item["key"] in MAY_FAIL:
            warnings.append(f"{item['key']}: {problem}; the previous file is used")
            if relative:
                (args.data_root / relative).unlink(missing_ok=True)
            keep(item, old)
            continue
        if problem:
            errors.append(f"{relative}: {problem} ({item['url']})")
            continue
        changed.append(item["key"])
        item.update(sha256=new_hash, version_or_access_date=version, local_path=relative)
    # the two STRING files belong together: when only one of the new release could be used, both stay at the previous one
    string = [item for item in rows if item["key"] in STRING_KEYS]
    if len({item["version_or_access_date"] for item in string}) > 1:
        for item in string:
            if item["key"] in changed:
                (args.data_root / item["local_path"]).unlink(missing_ok=True)
                changed.remove(item["key"])
                keep(item, old_rows[item["key"]])
        warnings.append("STRING: only one file of the new release could be used; both stay at the previous release")
    # a release whose files could not be used did not move
    used = {item["source"].replace("CoExpressDB", "COXPRESdb"): item["version_or_access_date"] for item in rows}
    moved = {source: pair for source, pair in moved.items()
             if source not in ("STRING", "COXPRESdb") or used[source] == pair[1]}
    write_manifest(args.manifest_out, fields, rows)
    print(f"{len(changed)} inputs changed: {changed}")
    print(f"manifest written to {args.manifest_out}")
    args.manifest_out.with_suffix(".json").write_text(json.dumps(
        {"date": today, "changed": changed, "releases": moved, "warnings": warnings, "errors": errors},
        indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for warning in warnings:
        print(f"warning: {warning}")
    return errors


def check_or_fetch(args, rows):
    errors, checked = [], 0
    for item in rows:
        location = item["location"]
        if (location == "snapshot" and args.cell_profiles is None) or (
            item["source"] == "Tabula Muris Senis pseudobulk" and args.cell_profiles is not None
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
        new_hash = download(item["url"], path)
        if new_hash != expected:
            path.unlink(missing_ok=True)
            errors.append(f"{path}: remote snapshot unavailable or checksum mismatch ({item['url']})")
            continue
        checked += 1
    print(f"{checked} inputs match their pinned checksums")
    return errors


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
    parser.add_argument(
        "--manifest", type=Path, default=HERE / "data_manifest.tsv", help="Manifest to read"
    )
    parser.add_argument(
        "--snapshot-from",
        type=Path,
        help="Take a new snapshot in DATA_ROOT: download all `download` inputs and carry the `manual` ones over "
        "from this previous data root (requires --manifest-out)",
    )
    parser.add_argument("--manifest-out", type=Path, help="Where the snapshot writes its manifest")
    parser.add_argument("--accept", nargs="*", default=[], metavar="KEY",
                        help="Inputs whose new file is used although the inspection objects to it")
    parser.add_argument("--keep-releases", action="store_true",
                        help="Do not look for a newer release of IMPC, Ensembl, STRING, TMS or COXPRESdb")
    parser.add_argument("--date", help="Access date written for changed inputs (default: today, YYYY-MM-DD)")
    args = parser.parse_args()
    fields, rows = read_manifest(args.manifest)
    if args.snapshot_from:
        if args.manifest_out is None or args.check:
            parser.error("--snapshot-from needs --manifest-out and cannot be combined with --check")
        if args.data_root.resolve() == args.snapshot_from.resolve():
            parser.error("The new snapshot must be a different directory from the previous one")
        errors = snapshot(args, fields, rows)
    else:
        errors = check_or_fetch(args, rows)
    if errors:
        parser.exit(1, "\n".join(errors) + "\n")


if __name__ == "__main__":
    main()
