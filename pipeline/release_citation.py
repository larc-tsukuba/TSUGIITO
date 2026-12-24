"""Finish an authorized release after Zenodo has archived its immutable tag."""
import argparse
import datetime
import json
import re
import subprocess
import time
import urllib.request
from pathlib import Path

CONCEPT = "10.5281/zenodo.24732717"
ZENODO = "https://zenodo.org/api/records/24732717"
PUBLIC = "larc-tsukuba/TSUGIITO"
DEV = "akikuno/TSUGIITO"
CFF = "CITATION.cff"


def require(ok, reason):
    if not ok:
        raise SystemExit("Citation update stopped: " + reason)


def citation(text, version, day, doi=CONCEPT):
    """Reset the previous DOI before tagging. Only a verified record supplies a new one."""
    require(re.fullmatch(r"[0-9][0-9.-]*", version), "invalid release version")
    require(re.fullmatch(r"10\.5281/zenodo\.\d+", doi), "invalid DOI")
    datetime.date.fromisoformat(day)
    for field, value in (("version", f'"{version}"'), ("date-released", day), ("doi", doi)):
        text, count = re.subn(rf"(?m)^{field}: .*$", f"{field}: {value}", text)
        require(count == 1, f"missing or duplicate {field} in CITATION.cff")
    return text


def archive(record, version):
    """Older releases are normal while GitHub's archive is being processed."""
    meta = record.get("metadata") or {}
    if meta.get("version") != version:
        return None
    doi = record.get("doi", "")
    require(record.get("conceptdoi") == CONCEPT and doi != CONCEPT and
            doi == f"10.5281/zenodo.{record.get('id')}" and
            re.fullmatch(r"10\.5281/zenodo\.\d+", doi), "unexpected Zenodo record")
    link = f"https://github.com/{PUBLIC}/tree/{version}"
    require(any(item.get("identifier") == link and item.get("relation") == "isSupplementTo"
                for item in meta.get("related_identifiers", [])), "wrong GitHub release on Zenodo")
    day = meta.get("publication_date", "")
    require(re.fullmatch(r"\d{4}-\d\d-\d\d", day), "missing publication date")
    return doi, datetime.date.fromisoformat(day).isoformat()


def wait_archive(version):
    end = time.monotonic() + 86400
    while True:
        request = urllib.request.Request(ZENODO, headers={"User-Agent": "tsugiito-build/1.0",
                                                          "Cache-Control": "no-cache"})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                result = archive(json.load(response), version)
            if result:
                return result
        except (OSError, ValueError) as error:
            print(f"Waiting for Zenodo: {error}", flush=True)
        if time.monotonic() >= end:
            raise SystemExit("Release already exists. Retry citation sync only when Zenodo has the matching record.")
        time.sleep(900)


def local_git(repo, *args):
    return subprocess.check_output(["git", *args], cwd=repo, text=True, encoding="utf-8").strip()


def remote(git, repo, ref="refs/heads/main"):
    lines = git(repo, "ls-remote", "origin", ref).splitlines()
    require(len(lines) == 1 and lines[0].endswith("\t" + ref), f"missing remote {ref}")
    return lines[0].split()[0]


def preflight(git, repo, name, version):
    expected = {f"https://github.com/{name}", f"git@github.com:{name}"}
    for args in [(), ("--push",)]:
        urls = git(repo, "remote", "get-url", *args, "--all", "origin").splitlines()
        require(len(urls) == 1 and urls[0].removesuffix(".git") in expected, f"wrong origin for {name}")
    branches = {"main", f"publish-{version}"} if name == DEV else {"main"}
    require(git(repo, "branch", "--show-current") in branches, f"wrong branch in {repo}")
    require(not git(repo, "status", "--porcelain"), f"uncommitted changes in {repo}")
    head = git(repo, "rev-parse", "HEAD")
    require(head == remote(git, repo), f"main moved in {name}")
    require(json.loads(git(repo, "show", head + ":docs/data/manifest.json"))["release"] == version,
            f"wrong website version in {name}")
    return head


def compare_sources(git, development, dev, public, pub):
    for name in ("docs", "pipeline/data_manifest.tsv", "src/tsugiito/hypothesis_builder.py"):
        require(git(development, "rev-parse", dev + ":" + name) == git(public, "rev-parse", pub + ":" + name),
                f"development and public {name} differ")


def prepare(repo, version, git=local_git):
    """Prepare the next manual release in development only, without a commit or push."""
    head = preflight(git, repo, DEV, version)
    original = git(repo, "show", head + ":" + CFF)
    if f'version: "{version}"' in original.splitlines():
        require("doi: " + CONCEPT in original.splitlines(), "this version already has a DOI")
        return
    prepared = citation(original, version, datetime.date.today().isoformat())
    (repo / CFF).write_text(prepared + "\n", encoding="utf-8")


def finish(development, public, version, check, check_live, git=local_git):
    """Commit only the citation on main, development first. Never edit a tag or create another release."""
    development, public = Path(development), Path(public)
    require(re.fullmatch(r"[0-9][0-9.-]*", version), "invalid release version")
    print(f"Waiting for Zenodo to archive {version}", flush=True)
    doi, day = wait_archive(version)
    dev = preflight(git, development, DEV, version)
    pub = preflight(git, public, PUBLIC, version)
    tag = remote(git, public, "refs/tags/" + version)
    require(not git(public, "diff", "--name-only", tag, pub, "--", ".", ":(exclude)CITATION.cff"),
            "public main differs from the release")
    compare_sources(git, development, dev, public, pub)
    original = git(public, "show", tag + ":" + CFF)
    require(f'version: "{version}"' in original.splitlines() and f"doi: {CONCEPT}" in original.splitlines(),
            "tag does not have the prepared citation")
    updated = citation(original, version, day, doi)
    for repo, head in ((development, dev), (public, pub)):
        require(git(repo, "show", head + ":" + CFF) in (original, updated), "unexpected citation contents")
    check(public, pub, version=version)
    check_live(public, pub)

    def commit(repo, head, text):
        if git(repo, "show", head + ":" + CFF) == text:
            return head
        require(git(repo, "rev-parse", "HEAD") == head and not git(repo, "status", "--porcelain"),
                "worktree changed during the check")
        (repo / CFF).write_text(text + "\n", encoding="utf-8")
        git(repo, "-c", "user.name=Akihiro Kuno", "-c", "user.email=akikuno@users.noreply.github.com",
            "commit", "--only", "-m", f"Cite the Zenodo archive for TSUGIITO {version}", "--", CFF)
        sha = git(repo, "rev-parse", "HEAD")
        require(git(repo, "diff", "--name-only", head, sha) == CFF and
                git(repo, "show", sha + ":" + CFF) == updated, "unexpected citation commit")
        return sha

    dev_sha = commit(development, dev, updated)
    if dev_sha != dev:
        git(development, "push", "origin", dev_sha + ":refs/heads/main")
    require(remote(git, development) == dev_sha, "development citation not on main")
    # Reuse the committed development file verbatim, with the manuscript and data already checked.
    pub_sha = commit(public, pub, git(development, "show", dev_sha + ":" + CFF))
    if pub_sha != pub:
        check(public, pub_sha, version=version)
        git(public, "push", "origin", pub_sha + ":refs/heads/main")
    require(remote(git, public) == pub_sha, "public citation not on main")
    check_live(public, pub_sha)
    print(f"Citation for {version}: https://doi.org/{doi} (development {dev_sha}, public {pub_sha})", flush=True)
    return doi


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Prepare CITATION.cff in the development checkout.")
    parser.add_argument("--prepare", required=True, metavar="VERSION")
    prepare(Path(__file__).resolve().parents[1], parser.parse_args().prepare)
