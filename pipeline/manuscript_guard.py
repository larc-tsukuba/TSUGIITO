"""Verify reviewed Web releases before publication and designated manuscripts before submission.

Read only committed Git objects and the checksummed study archive. Never run code from either.
The study release is the archive inside Online Resource 1 or, when that cites Zenodo instead, the public commit
named in its release.json, read from the public clone. A commit ID fixes every file of that commit.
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

import release_citation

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


def study(folder, repo):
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
        archive = f"release-{version}.tar.gz"
        if archive in bundle.namelist():
            with bundle.open(archive) as raw:
                reference, meta = fingerprint(raw, f"tsugiito-{version}/")
        else:
            reference, meta = cited_release(json.loads(bundle.read("release.json")), version, text, repo)
    require(meta["version"] == version, "wrong archive in Online Resource 1")
    counts = (meta["stored"], expected["default_cards"], expected["all_cards"])
    require(counts[1:] == (meta["default"], meta["all"]), "Study counts disagree with the archive")
    check_statements(text, meta)
    return reference, meta


def cited_release(record, version, text, repo):
    """Read the study release from the commit that Online Resource 1 records beside the Zenodo version DOI."""
    require(record["data_version"] == version, "release.json names another data version")
    require(re.fullmatch(r"10\.5281/zenodo\.\d+", record["doi"]), "release.json has no Zenodo version DOI")
    require(re.search(re.escape("https://doi.org/" + record["doi"]) + r"(?!\d)", text),
            "the manuscript does not cite the DOI in release.json")
    # a branch or tag could move, so only a full commit ID is accepted
    require(re.fullmatch(r"[0-9a-f]{40}", record["commit"]), "release.json has no full commit ID")
    known = subprocess.run(["git", "cat-file", "-e", record["commit"] + "^{commit}"], cwd=repo,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    require(known.returncode == 0, "the public clone does not contain the study commit; fetch it first")
    return candidate(repo, record["commit"])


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


def git_bytes(repo, *args):
    return subprocess.check_output(["git", *args], cwd=repo)


def reviewed_tree(repo, commit):
    # The only post-release change permitted without a fresh review is the verified citation.
    entries = git_bytes(repo, "ls-tree", "-r", "-z", commit).split(b"\0")
    return sha256(b"\0".join(e for e in entries if not e.endswith(b"\tCITATION.cff"))).hexdigest()


def check_review(review, tree, meta):
    require(review["tree_sha256"] == tree, "candidate differs from reviewed development tree")
    require(re.fullmatch(r"[0-9a-f]{40}", review["development"]), "missing development commit")
    require(review["metadata"] == meta, "release, cutoff or populations differ from review")
    for item in ("science", "downloads", "tests", "browser", "redistribution"):
        evidence = review["checks"].get(item)
        require(evidence and evidence.get("passed") is True and str(evidence.get("evidence") or "").strip(),
                "missing or incomplete review: " + item)


def check_documentation(repo, commit, tag, review, tree, meta):
    """Keep the original archive pinned. A documentation update needs a second full review."""
    check_review(review, reviewed_tree(repo, tag), meta)
    update = review.get("documentation")
    require(update, "missing review for post-release documentation")
    check_review(update, tree, meta)
    require(git_bytes(repo, "rev-parse", tag + "^{commit}").decode().strip() == update["archive_commit"],
            "documentation refers to a different archive")
    paths = git_bytes(repo, "diff", "--no-renames", "--name-only", "-z", tag, commit).decode().split("\0")
    allowed = {"CITATION.cff", "README.md", "notes/CARD_REFERENCE.md", "pipeline/config/page_counts.yaml",
               "pipeline/page_counts.py", "pipeline/manuscript_guard.py", "tests/test_manuscript_guard.py"}
    require(set(filter(None, paths)) <= allowed and "README.md" in paths,
            "post-release changes outside the reviewed documentation files")


def check(repo, commit, root=None, version=None, before_release=False):
    """Match the exact candidate to a committed review. No unpublished DOI is needed."""
    folder = Path(root or os.environ.get("TSUGIITO_MANUSCRIPTS", ROOT / "manuscript"))
    _, meta = candidate(repo, commit)
    version = version or meta["release"]
    require(re.fullmatch(r"[0-9][0-9.-]*", version) and meta["release"] == version, "wrong release label")
    path = f"web-releases/{version}.json"
    require((folder / path).is_file(), "missing release review: " + path)
    review = json.loads(git_bytes(folder, "show", "HEAD:./" + path))
    require(review == json.loads((folder / path).read_bytes()), "uncommitted release review")
    tree = reviewed_tree(repo, commit)
    citation = git_bytes(repo, "show", commit + ":CITATION.cff").decode()
    require(citation.splitlines().count(f'version: "{version}"') == 1, "wrong citation version")
    original = review["citation_sha256"]
    if before_release or sha256(citation.encode()).hexdigest() == original:
        check_review(review, tree, meta)
        require(sha256(citation.encode()).hexdigest() == original and
                re.findall(r"(?m)^doi: (.*)$", citation) == [release_citation.CONCEPT],
                "archive the reviewed citation with the concept DOI")
    else:
        tag = "refs/tags/" + version
        if tree == review["tree_sha256"]:
            check_review(review, tree, meta)
        else:
            check_documentation(repo, commit, tag, review, tree, meta)
        base = git_bytes(repo, "show", tag + ":CITATION.cff").decode()
        require(sha256(base.encode()).hexdigest() == original and reviewed_tree(repo, tag) == review["tree_sha256"],
                "tag does not match the reviewed archive")
        with urllib.request.urlopen(release_citation.ZENODO, timeout=60) as response:
            record = release_citation.archive(json.load(response), version)
        require(record, "Zenodo has not archived this version")
        doi, day = record
        require(citation == release_citation.citation(base, version, day, doi), "incorrect version citation")
    print(f"Verified Web {version} against {commit}: {meta}", flush=True)
    return version, meta["digest"]


def submission(repo, commit, version, ident):
    """Check the author's designated export, including the older study when it differs."""
    folder = Path(os.environ.get("TSUGIITO_MANUSCRIPTS", ROOT / "manuscript"))
    require(re.fullmatch(r"\d{8}_\d{2,}", ident) and
            ("投稿版: " + ident) in (folder / "STATUS.md").read_text(encoding="utf-8").splitlines(),
            "no matching author-designated submission in STATUS.md")
    check(repo, commit, folder, version)
    reference = study(folder / ident, repo)
    actual = candidate(repo, commit)
    if reference[1]["version"] == actual[1]["version"]:
        compare(reference, actual)
    else:
        historical = "refs/tags/" + reference[1]["release"]
        compare(reference, candidate(repo, historical))
    text = (folder / ident / "sources" / f"manuscript_draft_{ident}.md").read_text(encoding="utf-8")
    citation = git_bytes(repo, "show", commit + ":CITATION.cff").decode()
    doi = re.findall(r"(?m)^doi: (10\.5281/zenodo\.\d+)$", citation)
    require(len(doi) == 1 and doi[0] != release_citation.CONCEPT and
            re.search(re.escape("https://doi.org/" + doi[0]) + r"(?!\d)", text),
            "missing Web version DOI in the article")
    meta = actual[1]
    require(re.search(r"\bversion " + re.escape(version) + r"(?![\w.-]*\w)", text), "wrong Web version")
    for key in ("default", "all"):
        require(re.search(r"(?<![\d,.])" + f"{meta[key]:,}" + r"(?!\d|,\d)", text), "check Web count: " + key)
    print(f"Verified {ident} against {commit}", flush=True)


def check_live(repo, commit):
    """Check the actual entry page, explanations, metadata and all seven indexes before tagging."""
    def read(name):
        return subprocess.check_output(["git", "show", commit + ":docs/" + name], cwd=repo)

    manifest = json.loads(read("data/manifest.json"))
    names = ["index.html", "notes.html", "guide.html", "site.js", "citation-examples.js",
             "data/manifest.json", "files/files.json", "results.html", "home.js", "contact.js"]
    names += ["data/" + item["index"] for item in manifest["sets"]]
    for name in names:
        with urllib.request.urlopen(SITE + name + "?commit=" + commit, timeout=60) as response:
            require(response.read() == read(name), f"live site differs at {name}")


def create_release(repo, commit, version, notes, gh):
    """Shared final check for monthly and manually authorized releases. Never move a tag."""
    public = "larc-tsukuba/TSUGIITO"
    require(re.fullmatch(r"[0-9][0-9.-]*", version), "invalid version")
    check(repo, commit, version=version, before_release=True)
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
    parser.add_argument("--development", type=Path, default=Path(__file__).resolve().parents[1],
                        help="Clean development checkout for the post-release citation commit")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--sync-citation", action="store_true",
                        help="Finish citation of an authorized, existing release without creating another")
    action.add_argument("--publish-notes", type=Path,
                        help="Create an authorized GitHub release after both checks, with notes from this file")
    action.add_argument("--submission", metavar="YYYYMMDD_NN", help="Verify a designated paper against the live release")
    args = parser.parse_args()
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=args.web, text=True).strip()
    if args.submission:
        require(args.live, "submission requires --live")
        submission(args.web, sha, args.version, args.submission)
        check_live(args.web, sha)
    elif args.publish_notes or args.sync_citation:
        require(args.live, "publication requires --live")
        require(subprocess.check_output(["gh", "api", "user", "--jq", ".login"],
                                        text=True, cwd=args.web).strip() == "akikuno", "wrong GitHub account")
        git = release_citation.local_git
        dev = release_citation.preflight(git, args.development, release_citation.DEV, args.version)
        pub = release_citation.preflight(git, args.web, release_citation.PUBLIC, args.version)
        require(pub == sha, "public main moved")
        if args.publish_notes:
            release_citation.compare_sources(git, args.development, dev, args.web, pub)
            require(git(args.development, "rev-parse", dev + ":CITATION.cff") ==
                    git(args.web, "rev-parse", pub + ":CITATION.cff"), "citation differs from development")
            create_release(args.web, sha, args.version, args.publish_notes.read_text(encoding="utf-8"), "gh")
        release_citation.finish(args.development, args.web, args.version, check, check_live)
    else:
        check(args.web, sha, version=args.version)
        if args.live:
            check_live(args.web, sha)
