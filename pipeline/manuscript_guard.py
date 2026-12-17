"""Block publication unless the exact candidate matches the latest manuscript's Online Resource 1.

Read only committed Git objects and the checksummed study archive. Never run code from either.
"""
import argparse
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
import urllib.request
import zipfile

SCORER = "src/tsugiito/hypothesis_builder.py"
INPUTS = "pipeline/data_manifest.tsv"
MANIFEST = "docs/data/manifest.json"
FILES = "docs/files/files.json"
ROOT = Path("E:/TSUGIITO-experiments" if os.name == "nt" else "/mnt/e/TSUGIITO-experiments")
SITE = "https://larc-tsukuba.github.io/TSUGIITO/"


def require(ok, reason):
    if not ok:
        raise SystemExit("Publication blocked: " + reason)


def latest(root):
    versions = [p for p in root.iterdir() if p.is_dir() and re.fullmatch(r"\d{8}_\d{2,}", p.name)]
    require(versions, "no versioned manuscript")
    return max(versions, key=lambda p: tuple(map(int, p.name.split("_"))))


def study(folder):
    checks = {name: digest for digest, name in
              (line.split("  ", 1) for line in (folder / "package.sha256").read_text().splitlines())}

    def verified(name):
        body = (folder / name).read_bytes()
        require(sha256(body).hexdigest() == checks[name], f"invalid manuscript checksum: {name}")
        return body

    text = verified(f"sources/manuscript_draft_{folder.name}.md").decode()
    data = verified(f"for_submission/ESM_1_{folder.name}.zip")
    with zipfile.ZipFile(io.BytesIO(data)) as bundle:
        expected = json.loads(bundle.read("expected_snapshot.json"))
        version = expected["release"]
        with bundle.open(f"release-{version}.tar.gz") as raw:
            reference, meta = fingerprint(raw, f"tsugiito-{version}/")
    require(meta["version"] == version, "wrong archive in Online Resource 1")
    counts = (meta["stored"], expected["default_cards"], expected["all_cards"])
    require(counts[1:] == (meta["default"], meta["all"]), "Study counts disagree with the archive")
    check_statements(text, meta)
    return reference, meta


def check_statements(text, meta):
    """Each archived count must appear as a whole number naming what it counts, with the threshold and release."""
    number = lambda n: rf"(?<![\d,.]){n:,}(?![\d]|,\d)"
    claims = {f"{meta['stored']:,} cards": number(meta["stored"]) + r" cards\b",
              # the default set is the research cards a search shows first
              f"{meta['default']:,} default or research cards": number(meta["default"]) + r" (?:default|research) cards\b",
              f"{meta['all']:,}": number(meta["all"]),
              f"minimum score of {meta['threshold']}": r"minimum score of " + re.escape(meta["threshold"]) + r"(?!\d)",
              f"version {meta['release']}": r"\bversion " + re.escape(meta["release"]) + r"(?![\w.-]*\w)"}
    for claim, pattern in claims.items():
        require(re.search(pattern, text), f"check the manuscript statement for {claim}")


def fingerprint(raw, prefix=""):
    """Compare actual files, allowing only release labels and cache keys to change."""
    hashes, meta, downloads = {}, {}, {}
    with tarfile.open(fileobj=raw, mode="r|*") as archive:
        for entry in archive:
            if not entry.isfile():
                continue
            name = entry.name.removeprefix(prefix)
            if name not in (SCORER, INPUTS) and not name.startswith("docs/"):
                continue
            body = archive.extractfile(entry).read()
            if name == SCORER:
                match = re.search(rb"(?m)^DISPLAY_THRESHOLD\s*=\s*([0-9.]+)", body)
                require(match, "no score threshold")
                meta["threshold"] = match[1].decode()
            if name == MANIFEST:
                manifest = json.loads(body)
                meta.update(release=manifest.pop("release"), version=manifest.pop("version"),
                            digest=manifest["digest"], stored=sum(s["cards"] for s in manifest["sets"]))
                body = json.dumps(manifest, sort_keys=True).encode()
            elif name.startswith("docs/data/imsr_exact/"):
                obj = json.loads(body)
                downloads.setdefault("cache", set()).add(obj.pop("version"))
                body = json.dumps(obj, sort_keys=True).encode()
            elif name.startswith("docs/files/"):
                downloads[name] = body
                continue
            hashes[name] = sha256(body).digest()
    require({SCORER, INPUTS, MANIFEST, "docs/index.html", "docs/notes.html"} <= hashes.keys(),
            "missing scoring code, inputs, data or website")
    require(downloads.pop("cache", set()) == {meta["version"]}, "IMSR cache key differs from the site")
    info = json.loads(downloads.pop(FILES))
    label = info["release"]
    require(label and label == meta["release"], "download and site labels differ")
    require(meta["version"] == meta["digest"][:12] + "-" + label, "wrong data cache key")
    meta.update(default=info["chat"]["cards"], all=info["full"]["cards"])
    for kind in ("chat", "full"):
        item = info[kind]
        path = "docs/files/" + item["name"]
        require(label in path and len(downloads[path]) == item["bytes"], "incorrect download metadata")
    for name, data in downloads.items():
        if name.endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(data)) as pack:
                for member in pack.namelist():
                    hashes["zip/" + member.replace(label, "{release}")] = download_hash(pack.read(member), label)
        else:
            hashes[name.replace(label, "{release}")] = download_hash(data, label)
    return hashes, meta


def download_hash(data, label):
    # Do not rewrite dates in source records when the version is also a date.
    if data.startswith((b"release,", b"\xef\xbb\xbfrelease,")):
        return sha256(data.replace(b"\n" + label.encode() + b",", b"\n{release},")).digest()
    for prefix in (b"TSUGIITO ", b"tsugiito_", b"TSUGIITO, version "):
        data = data.replace(prefix + label.encode(), prefix + b"{release}")
    return sha256(data).digest()


def candidate(repo, commit):
    with subprocess.Popen(["git", "archive", "--format=tar", commit, "docs", SCORER, INPUTS],
                          cwd=repo, stdout=subprocess.PIPE) as process:
        result = fingerprint(process.stdout)
        process.stdout.read()
        require(process.wait() == 0, "could not read the candidate commit")
        return result


def compare(reference, actual):
    expected, paper = reference
    found, web = actual
    changed = sorted(k for k in expected.keys() | found.keys() if expected.get(k) != found.get(k))
    differences = [f"{key}: paper={paper[key]}, web={web[key]}" for key in
                   ("threshold", "stored", "default", "all", "digest") if paper[key] != web[key]]
    if changed:
        examples = [k for k in (SCORER, "docs/index.html", "docs/notes.html", INPUTS) if k in changed]
        differences.append(f"{len(changed)} files differ including " + ", ".join(examples or changed[:3]))
    require(not differences, " | ".join(differences))


def check(repo, commit, root=None, version=None):
    folder = latest(root or Path(os.environ.get("TSUGIITO_MANUSCRIPTS", ROOT / "manuscript")))
    reference = study(folder)
    actual = candidate(repo, commit)
    compare(reference, actual)
    if version is not None:
        require(actual[1]["release"] == version, "wrong release label")
        citation = subprocess.check_output(["git", "show", commit + ":CITATION.cff"], cwd=repo).decode()
        require(f'version: "{version}"' in citation.splitlines(), "wrong citation version")
    print(f"Verified {folder.name} against {commit}: {actual[1]}", flush=True)
    return folder.name, actual[1]["digest"]


def check_live(repo, commit):
    """Check the actual entry page, explanations, metadata and all seven indexes before tagging."""
    def read(name):
        return subprocess.check_output(["git", "show", commit + ":docs/" + name], cwd=repo)

    manifest = json.loads(read("data/manifest.json"))
    names = ["index.html", "notes.html", "data/manifest.json", "files/files.json"]
    names += ["data/" + item["index"] for item in manifest["sets"]]
    for name in names:
        with urllib.request.urlopen(SITE + name + "?commit=" + commit, timeout=60) as response:
            require(response.read() == read(name), f"live site differs at {name}")


def create_release(repo, commit, version, notes, gh):
    """Shared final check for monthly and manually authorized releases. Never move a tag."""
    public = "larc-tsukuba/TSUGIITO"
    require(re.fullmatch(r"[0-9][0-9.-]*", version), "invalid version")
    check(repo, commit, version=version)
    check_live(repo, commit)
    remote = subprocess.check_output([gh, "api", f"repos/{public}/commits/main", "--jq", ".sha"],
                                     text=True, cwd=repo).strip()
    require(remote == commit, "public main changed during verification")
    subprocess.run([gh, "release", "create", version, "-R", public, "--title", version, "--target",
                    commit, "--notes-file", "-"], input=notes, text=True, check=True, cwd=repo)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--publish-notes", type=Path,
                        help="Create an authorized GitHub release after both checks, with notes from this file")
    args = parser.parse_args()
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=args.web, text=True).strip()
    if args.publish_notes:
        require(args.live, "publication requires --live")
        require(subprocess.check_output(["gh", "api", "user", "--jq", ".login"],
                                        text=True, cwd=args.web).strip() == "akikuno", "wrong GitHub account")
        create_release(args.web, sha, args.version, args.publish_notes.read_text(encoding="utf-8"), "gh")
    else:
        check(args.web, sha, version=args.version)
        if args.live:
            check_live(args.web, sha)
