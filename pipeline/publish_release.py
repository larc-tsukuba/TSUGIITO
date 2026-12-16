"""Publish a finished monthly update: merge it into main, copy the repository to the public one, and make a GitHub release.

Zenodo archives the release by itself and gives it a DOI, which cannot be taken back. The script therefore refuses a run that met a
stop condition, and refuses a run with a new IMPC release unless --approved says that the author has looked at the changes.
Without --publish it does everything in the local clones and pushes nothing.

Run inside WSL, after monthly_update.py with the same --version:
python pipeline/publish_release.py --version 2027.01 [--home ~/tsugiito-update] [--approved] [--publish]

Exit status: 0 published (or a dry run without a problem), 4 the author's approval is needed.
"""
import argparse
import datetime
import json
import re
import subprocess
import time
import urllib.request
from pathlib import Path

import manuscript_guard
from licence_review import checklist, pending
from monthly_update import GH, check_identity, git, log

PUBLIC = "larc-tsukuba/TSUGIITO"
SITE = "https://larc-tsukuba.github.io/TSUGIITO/data/manifest.json"
ZENODO = "https://zenodo.org/api/records/24732717"  # the concept record leads to its newest version
NEEDS_APPROVAL = 4
# changes on main since the build that cannot change the data: only the texts of the pages and the documents
TEXTS = re.compile(r"(docs/(index|notes|download)\.html|docs/(img/)?[^/]+\.(svg|png)|image/.*|notes/.*|[^/]+\.md|CITATION\.cff|tests/.*)$")


def refusal(state, approved):
    """Why this run may not be published, or None."""
    if "commit" not in state["done"]:
        raise SystemExit("the update has not finished")
    if state["stopped"]:
        raise SystemExit("the update met a stop condition")
    return "IMPC has a new release" if state["new_impc"] and not approved else None


def citation(text, version, day):
    """CITATION.cff for this version. The DOI in it names all versions together, as the DOI of this one exists only afterwards."""
    text, versions = re.subn(r"(?m)^version: .*$", f'version: "{version}"', text)
    text, days = re.subn(r"(?m)^date-released: .*$", f"date-released: {day}", text)
    if (versions, days) != (1, 1):
        raise SystemExit("CITATION.cff has another form")
    return text


def merge(repo, state, version):
    """Merge the update into main in the local clone. Changes on main since the build must not touch the data or the code."""
    git(repo, "fetch", "--quiet", "origin")
    if "origin/main" in git(repo, "branch", "-r", "--contains", state["commit"]).split():
        log("the update is in main already")  # an earlier attempt got this far
        git(repo, "checkout", "--quiet", "-B", f"publish-{version}", "origin/main")
        return
    moved = git(repo, "diff", "--name-only", state["base_commit"], "origin/main").splitlines()
    if others := [name for name in moved if not TEXTS.match(name)]:
        raise SystemExit(f"main has changed since the build, build again: {', '.join(others[:5])}")
    git(repo, "checkout", "--quiet", "-B", f"publish-{version}", "origin/main")
    git(repo, "merge", "--quiet", "--no-ff", "-m", f"Merge the monthly data update {version}", state["commit"])
    path = repo / "CITATION.cff"
    path.write_text(citation(path.read_text(encoding="utf-8"), version, datetime.date.today().isoformat()), encoding="utf-8")
    git(repo, "add", "CITATION.cff")
    if git(repo, "status", "--porcelain"):
        git(repo, "commit", "--quiet", "-m", f"Set the version to {version}")


def copy_tree(repo, public, version):
    """Make the public repository hold the files of the merged commit and nothing else, as one commit."""
    if not public.exists():
        git(public.parent, "clone", "--quiet", f"https://github.com/{PUBLIC}.git", public)
    for field in ("name", "email"):
        git(public, "config", f"user.{field}", git(repo, "config", f"user.{field}"))
    check_identity(public)
    git(public, "fetch", "--quiet", "--tags", "origin")
    git(public, "checkout", "--quiet", "-f", "-B", "main", "origin/main")
    git(public, "rm", "-r", "--quiet", ".")
    with subprocess.Popen(["git", "archive", "HEAD"], cwd=repo, stdout=subprocess.PIPE) as archive:
        subprocess.run(["tar", "-x", "-C", str(public)], stdin=archive.stdout, check=True)
    if archive.returncode:
        raise SystemExit("git archive failed")
    git(public, "add", "-A", "-f")
    trees = {git(folder, "rev-parse", "HEAD^{tree}") if folder == repo else git(folder, "write-tree") for folder in (repo, public)}
    if len(trees) != 1:
        raise SystemExit("the public copy differs from the merged commit")
    if git(public, "status", "--porcelain"):
        git(public, "commit", "--quiet", "-m", f"Monthly data update {version}")


def wait_for(url, found, hours, pause):
    """Ask for a JSON file until found(it) is true and return that; None when the time is over."""
    end = time.time() + hours * 3600
    while True:
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "tsugiito-build/1.0", "Cache-Control": "no-cache"})
            with urllib.request.urlopen(request, timeout=60) as answer:
                if result := found(json.load(answer)):
                    return result
        except (OSError, ValueError) as error:
            log(f"{url}: {error}")
        if time.time() > end:
            return None
        time.sleep(pause)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", required=True)
    parser.add_argument("--home", type=Path, default=Path.home() / "tsugiito-update")
    parser.add_argument("--approved", action="store_true", help="The author has looked at the changes of this run")
    parser.add_argument("--publish", action="store_true", help="Push to both repositories and make the release")
    args = parser.parse_args()
    if args.publish and not re.fullmatch(r"20\d\d\.(0[1-9]|1[0-2])(\.\d+)?", args.version):
        raise SystemExit(f"{args.version} is not a version such as 2027.01")
    repo, public, folder = args.home / "repo", args.home / "public", args.home / "runs" / args.version
    state = json.loads((folder / "state.json").read_text())
    if reason := refusal(state, args.approved):
        log(f"the author's approval is needed: {reason}")
        raise SystemExit(NEEDS_APPROVAL)
    if state.get("published"):
        log(f"{args.version} is published already")
        return
    check_identity(repo)
    merge(repo, state, args.version)
    manifest = git(repo, "show", "HEAD:pipeline/data_manifest.tsv")
    expected = checklist(args.version, state["commit"], manifest)
    if state.get("licence_pending") != [] or pending(folder, expected):
        raise SystemExit("licence review incomplete: rerun monthly_update.py")
    changed = git(repo, "diff", "--name-only", state["commit"], "HEAD", "--", ".", ":(exclude)CITATION.cff")
    def notice(ref):
        text = git(repo, "show", ref + ":CITATION.cff")
        return citation(text, args.version, "2000-01-01")

    if changed or notice("HEAD") != notice(state["commit"]):
        raise SystemExit("release content changed after licence review: rebuild and review")
    copy_tree(repo, public, args.version)
    log(git(public, "show", "--stat", "--format=%h %an <%ae> %s", "HEAD").splitlines()[-1])
    if not args.publish:
        log("dry run: nothing was pushed")
        return
    # Pin both pushes. Approval of an IMPC change cannot waive the manuscript comparison.
    development = git(repo, "rev-parse", "HEAD")
    target = git(public, "rev-parse", "HEAD")
    manuscript_guard.check(public, target, version=args.version)
    git(repo, "push", "--quiet", "origin", development + ":refs/heads/main")
    git(public, "push", "--quiet", "origin", target + ":refs/heads/main")
    # the DOI cannot be taken back, so the release waits until the site shows the new data
    if not wait_for(SITE, lambda manifest: manifest.get("release") == args.version, hours=1, pause=60):
        raise SystemExit("pushed, but the site does not show the new version after an hour; no release was made")
    notes = (folder / "release_notes.md").read_text(encoding="utf-8")
    manuscript_guard.create_release(public, target, args.version, notes, GH)
    state["published"] = datetime.date.today().isoformat()
    (folder / "state.json").write_text(json.dumps(state, indent=1) + "\n")
    log("released; waiting for Zenodo")
    doi = wait_for(ZENODO, lambda record: record["metadata"].get("version") == args.version and record["doi"], hours=24, pause=900)
    if doi is None:
        raise SystemExit("Zenodo has no record of this version after 24 hours")
    log(f"archived as https://doi.org/{doi}")


if __name__ == "__main__":
    main()
