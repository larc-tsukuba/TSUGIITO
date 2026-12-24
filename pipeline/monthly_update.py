"""Build the monthly update of TSUGIITO from newly fetched data, without publishing it.

Steps, each done once per run (an interrupted run continues where it stopped when the same command is given again):
  prepare   bring the working copy to origin/main on the branch update-VERSION
  fetch     new snapshot of every input beside the previous one, with a new data manifest (fetch_data.py)
  release   only when IMPC has a new release: impc_parameters.tsv and the re-test of the gross-pathology calls
  cards     first build, which gives the genes of the cards
  refresh   strains (IMSR), curator notes (MouseMine), IMPC dataset pages, MeSH research topics of the papers
  build     second build with the refreshed tables, and the files written after the build
  install   put the files of the page, the card ID registries and the numbers of the Notes and README into the working copy
  test      the test suite
  compare   the fixed comparison pairs (monitor.py) and the previous build against the stop conditions (compare_builds.py)
  report    report.md (for the author) and release_notes.md
  commit    one commit on the branch

publish_release.py publishes a run. No language model and no person takes part in any step. Seed: PYTHONHASHSEED=20261128.

Everything is written under --home (the working copy `repo`, and `runs/VERSION`) and under --snapshots (the inputs and the cached
answers of the web services). Run inside WSL:

python pipeline/monthly_update.py --version 2027.01 [--home ~/tsugiito-update] [--keep-inputs | --inputs DIR MANIFEST]
"""
import argparse
import datetime
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import time
from importlib import metadata
from pathlib import Path

from licence_review import checklist, pending

REMOTE = "https://github.com/akikuno/TSUGIITO.git"
ACCOUNT = "akikuno"
GH = "/mnt/c/Program Files/GitHub CLI/gh.exe"
DATA = Path("/mnt/e/TSUMUGI-experiments/data")
CELL_PROFILES = Path("/mnt/e/TSUMUGI-experiments/experiments/20261127-01-multiplex-perturbation-proposals/outputs/"
                     "05_celltype_pathway/celltype_expression.parquet")
SEED = "20261128"
TABLES = "src/tsugiito/data"


def log(text):
    print(f"{datetime.datetime.now():%m-%d %H:%M} {text}", flush=True)


def run(*command, cwd, allowed=(0,), quiet=False, aggregates=None):
    """Run a command, with its output in the log of the run; stop on an exit status that is not allowed."""
    result = subprocess.run([str(part) for part in command], cwd=cwd, text=True, capture_output=quiet, check=False, env={
        **os.environ, "TSUGIITO_AGGREGATES": str(aggregates or ""), "PYTHONHASHSEED": SEED, "PYTHON": sys.executable, "PYTHONUNBUFFERED": "1", "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": f"{cwd}/src:{cwd}/pipeline"})
    if result.returncode not in allowed:
        raise SystemExit(f"exit status {result.returncode}: {' '.join(map(str, command))}\n{result.stderr if quiet else ''}")
    return result.stdout.strip() if quiet else result.returncode


def git(repo, *command, quiet=True):
    helper = f'!"{GH}" auth git-credential'
    return run("git", "-c", "credential.helper=", "-c", "credential.https://github.com.helper=", "-c",
               f"credential.https://github.com.helper={helper}", *command, cwd=repo, quiet=quiet)


def check_identity(repo):
    """Commits and pushes are made as ACCOUNT or not at all."""
    name, email = (git(repo, "config", f"user.{field}") for field in ("name", "email"))
    if not email.endswith(f"{ACCOUNT}@users.noreply.github.com"):
        raise SystemExit(f"git would commit as {name} <{email}>")
    login = run(GH, "api", "user", "--jq", ".login", cwd=repo, quiet=True)
    if login != ACCOUNT:
        raise SystemExit(f"GitHub is signed in as {login}")


class Run:
    """The paths of one run and the record of the steps that are done."""

    def __init__(self, args):
        self.version, self.repo = args.version, args.home / "repo"
        self.dir = args.home / "runs" / args.version
        self.snapshots, self.cache = args.snapshots, args.snapshots / "cache"
        self.state_file = self.dir / "state.json"
        self.state = json.loads(self.state_file.read_text()) if self.state_file.exists() else {"done": {}}
        self.web, self.build = self.repo / "docs" / "data", self.dir / "build"
        self.dir.mkdir(parents=True, exist_ok=True)

    @property
    def data(self):
        return Path(self.state["data_root"])

    @property
    def manifest(self):
        return self.repo / "pipeline" / "data_manifest.tsv"

    def step(self, name, function):
        if name in self.state["done"]:
            log(f"{name}: done before")
            return
        log(f"{name}: start")
        start = time.time()
        function()
        self.state["done"][name] = round((time.time() - start) / 60, 1)
        self.save()
        log(f"{name}: {self.state['done'][name]} min")

    def save(self):
        self.state_file.write_text(json.dumps(self.state, indent=1) + "\n")

    def python(self, script, *options, **settings):
        return run(sys.executable, self.repo / "pipeline" / script, *options, cwd=self.repo, **settings)


def manifest_rows(path):
    import csv
    with path.open(encoding="utf-8", newline="") as stream:
        return {row["key"]: row for row in csv.DictReader(stream, delimiter="\t")}


def data_files(path):
    """Include the raw TMS inventory even if an update leaves the aggregate values unchanged."""
    return {
        key: (row["local_path"], row["sha256"],
              row.get("version_or_access_date") if key == "tms_pseudobulk_meta" else None)
        for key, row in manifest_rows(path).items()
        if row["location"] == "data" or key == "cell_profiles"
    }


def root_of(manifest, snapshots):
    """The data root that holds the inputs of a manifest: the snapshot written with it, or the first data root."""
    wanted = data_files(manifest)
    for written in sorted(snapshots.glob("*/data_manifest.tsv"), reverse=True):
        if data_files(written) == wanted:
            return written.parent
    return DATA


def prepare(job):
    if not job.repo.exists():
        job.repo.parent.mkdir(parents=True, exist_ok=True)
        git(job.repo.parent, "clone", "--quiet", REMOTE, job.repo)
    check_identity(job.repo)
    git(job.repo, "fetch", "--quiet", "origin")
    if git(job.repo, "status", "--porcelain"):
        raise SystemExit(f"{job.repo} holds changes of an unfinished run; look at them before the next run")
    git(job.repo, "checkout", "--quiet", "-B", f"update-{job.version}", job.state.get("base", "origin/main"))
    job.state["base_commit"] = git(job.repo, "rev-parse", "HEAD")
    for name, source in (("old_web", job.web), ("old_tables", job.repo / TABLES), ("old_frozen", job.repo / "pipeline/frozen")):
        shutil.rmtree(job.dir / name, ignore_errors=True)
        shutil.copytree(source, job.dir / name)
    shutil.copy2(job.manifest, job.dir / "old_manifest.tsv")


def profile_table(job):
    row = manifest_rows(job.manifest)["cell_profiles"]
    if row["local_path"].startswith("expression/"):
        return job.data / row["local_path"]
    return CELL_PROFILES


def fetch(job, args):
    old = root_of(job.manifest, job.snapshots)
    if args.keep_inputs:
        job.state["data_root"] = str(old)
    elif args.inputs:
        job.state["data_root"] = args.inputs[0]
        shutil.copy2(args.inputs[1], job.manifest)
    else:
        new = job.snapshots / args.version.replace(".", "-")
        if new == old:
            raise SystemExit(f"{new} is already in use")
        new.mkdir(parents=True, exist_ok=True)
        job.python("fetch_data.py", new, "--snapshot-from", old, "--manifest-out", new / "data_manifest.tsv",
                   "--accept", *args.accept)
        shutil.copy2(new / "data_manifest.tsv", job.manifest)
        shutil.copy2(new / "data_manifest.json", job.dir / "fetch.json")
        job.state["data_root"] = str(new)
    job.python("fetch_data.py", job.data, "--check", "--cell-profiles", profile_table(job))
    before, after = (manifest_rows(path)["impc_assertions"]["version_or_access_date"]
                     for path in (job.dir / "old_manifest.tsv", job.manifest))
    job.state["impc"], job.state["new_impc"] = after, before != after


def new_release(job):
    if not job.state["new_impc"]:
        log("IMPC has no new release")
        return
    job.python("refresh/impc_parameters.py", "--data-root", job.data)
    job.python("refresh/pathology_calls.py", "--data-root", job.data, "--raw", job.cache / f"pathology_{job.state['impc']}")


def tree_hash(root, paths):
    import hashlib
    checksum = hashlib.sha256()
    for path in sorted(paths):
        if path.is_file() and "__pycache__" not in path.parts:
            checksum.update(str(path.relative_to(root)).encode() + b"\0")
            with path.open("rb") as stream:
                checksum.update(hashlib.file_digest(stream, "sha256").digest())
    return checksum.hexdigest()


def build_inputs(repo):
    """The checked manifest covers external files. Include local code, settings and refreshed tables."""
    from aggregate_cache import fingerprint

    paths = [repo / "notes/directed_audit.json"]
    for directory in ("pipeline", "src/tsugiito"):
        paths.extend((repo / directory).rglob("*"))
    versions = {name: metadata.version(name) for name in ("pandas", "numpy", "pyarrow", "PyYAML")}
    return fingerprint([tree_hash(repo, paths), versions, sys.version, SEED])


def restore_build(job, out, signature):
    # Only read prior runs of this installation. Never share writable files between versions.
    for stage in (("cards",) if out.name == "cards" else ("build", "cards")):
        for folder in sorted(job.dir.parent.iterdir(), reverse=True):
            source = folder / stage
            record = folder / (stage + ".checksums")
            if source == out or not record.is_file() or not source.is_dir():
                continue
            hashes = record.read_text().splitlines()
            if len(hashes) != 2 or hashes[0] != signature:
                continue
            if tree_hash(source, source.rglob("*")) != hashes[1]:
                continue
            shutil.copytree(source, out)
            log(f"Reusing cards from {source}")
            return stage
    return None


def build(job, out, after):
    shutil.rmtree(out, ignore_errors=True)
    record = out.with_suffix(".checksums")
    record.unlink(missing_ok=True)
    signature = build_inputs(job.repo)
    previous = restore_build(job, out, signature) if not job.state.get("trial") else None
    if previous is None:
        run("bash", job.repo / "pipeline/run_all.sh", "--data-root", job.data, "--cell-profiles", profile_table(job),
            "--out", out, cwd=job.repo, aggregates=job.cache / "aggregates/cards")
    if after and previous != "build":
        run("bash", job.repo / "pipeline/run_after_build.sh", job.data, out / "web", cwd=job.repo)
    if job.state.get("trial"):
        return
    record.write_text(signature + "\n" + tree_hash(out, out.rglob("*")) + "\n")


def refresh(job):
    web, raw = job.dir / "cards" / "web", job.snapshots / job.version.replace(".", "-") / "web_services"
    job.python("refresh/imsr.py", "--data-root", job.data, "--web", web, "--raw", raw / "imsr")
    job.python("refresh/imsr_cre.py", "--data-root", job.data, "--raw", raw / "imsr")
    job.python("refresh/note_table.py", "--raw", raw / "mgi_notes")
    job.python("refresh/impc_dataset_ids.py", "--web", web, "--raw", job.cache / f"impc_hits_{job.state['impc']}")
    job.python("refresh/topic_papers.py", "--data-root", job.data, "--web", web, "--cache", job.cache / "pubmed")


def install(job, month):
    from verify import page_files
    shutil.rmtree(job.web)
    for name in sorted(page_files(job.build / "web")):
        target = job.web / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(job.build / "web" / name, target)
    manifest = json.loads((job.web / "manifest.json").read_text(encoding="utf-8"))
    # the page asks for every file with this version, so that a browser never reads a file of an earlier release
    manifest.update(release=job.version, impc=job.state["impc"], version=f"{manifest['digest'][:12]}-{job.version}")
    (job.web / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                                           encoding="utf-8")
    if not job.state.get("trial"):
        raw = job.data / "web_services/imsr"
        job.python("imsr_exact.py", "--data-root", job.data, "--web", job.web, "--raw", raw)
        job.python("card_parts.py", "--web", job.web)
    for registry in sorted(job.build.glob("card_ids*.tsv")):
        shutil.copyfile(registry, job.repo / "pipeline/frozen" / registry.name)
    job.python("page_counts.py", "--report", job.dir / "page_counts.json", *(("--month", month) if month else ()))
    job.python("downloads.py")


def compare(job):
    job.python("monitor.py", "--data-root", job.data, "--out", job.dir / "monitor.json", aggregates=job.cache / "aggregates/monitor")
    status = job.python("compare_builds.py", "--old-web", job.dir / "old_web", "--new-web", job.web, "--old-tables",
                        job.dir / "old_tables", "--new-tables", job.repo / TABLES, "--data-root", job.data, "--monitor",
                        job.dir / "monitor.json", "--out", job.dir, allowed=(0, 3))
    job.state["stopped"] = status == 3


def commit(job):
    # the record of the version, which the release and its archive contain
    record = job.repo / "notes" / "releases" / job.version
    record.mkdir(parents=True, exist_ok=True)
    for name in ("release_notes.md", "comparison.json", "monitor.json", "vanished_cards.tsv", "new_cards.tsv"):
        shutil.copyfile(job.dir / name, record / name)
    packages = re.findall(r"(?m)^[A-Za-z][\w-]*", (job.repo / "pipeline/requirements.txt").read_text(encoding="utf-8"))
    (record / "environment.txt").write_text(
        f"Python {sys.version.split()[0]}, PYTHONHASHSEED={SEED}, built from commit {job.state['base_commit']}\n"
        + "".join(f"{name}=={metadata.version(name)}\n" for name in packages), encoding="utf-8")
    git(job.repo, "add", "-A")
    if git(job.repo, "status", "--porcelain"):
        git(job.repo, "commit", "--quiet", "-m", f"Monthly data update {job.version}")
    job.state["commit"] = git(job.repo, "rev-parse", "HEAD")


def review_licences(job):
    state = job.state
    manifest = git(job.repo, "show", state["commit"] + ":pipeline/data_manifest.tsv")
    missing = pending(job.dir, checklist(job.version, state["commit"], manifest))
    state.setdefault("quality_stopped", state["stopped"])
    state["licence_pending"] = missing
    state["stopped"] = state["quality_stopped"] or bool(missing)
    job.save()
    report = job.dir / "report.md"
    marker = "<!-- licence-review -->"
    body = report.read_text(encoding="utf-8").split(marker)[-1].lstrip()
    if missing:
        body = ("**Publication blocked: complete licence_review.json**\n\n"
                + ", ".join(missing) + "\n\n" + marker + "\n" + body)
        log("licence review pending: " + ", ".join(missing))
    report.write_text(body, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", required=True, help="Version of the update, such as 2027.01")
    parser.add_argument("--home", type=Path, default=Path.home() / "tsugiito-update")
    parser.add_argument("--snapshots", type=Path, default=DATA / "snapshots")
    parser.add_argument("--base", default="origin/main", help="Commit to start from")
    parser.add_argument("--accept", nargs="*", default=[], metavar="KEY",
                        help="Inputs the author has looked at and accepts although the inspection of the file objects")
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--keep-inputs", action="store_true", help="Trial: fetch nothing, build from the current inputs and tables")
    inputs.add_argument("--inputs", nargs=2, metavar=("DIR", "MANIFEST"), help="Trial: build from this data root and manifest")
    args = parser.parse_args()
    trial = args.keep_inputs or bool(args.inputs)
    args.home.mkdir(parents=True, exist_ok=True)
    lock = (args.home / "lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit("another update is running") from None
    job = Run(args)
    job.state.setdefault("base", args.base)
    job.state["trial"] = trial
    sys.path[:0] = [str(job.repo / "pipeline"), str(job.repo / "src")]
    job.step("prepare", lambda: prepare(job))
    job.step("fetch", lambda: fetch(job, args))
    if not trial:
        job.step("release", lambda: new_release(job))
        job.step("cards", lambda: build(job, job.dir / "cards", after=False))
        job.step("refresh", lambda: refresh(job))
    job.step("build", lambda: build(job, job.build, after=True))
    job.step("install", lambda: install(job, None if trial else f"{datetime.date.today():%B %Y}"))
    job.step("test", lambda: run(sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", cwd=job.repo))
    job.step("compare", lambda: compare(job))
    job.step("report", lambda: job.python("update_report.py", job.dir, "--version", job.version))
    job.step("commit", lambda: commit(job))
    review_licences(job)
    log("stopped: do not publish" if job.state["stopped"] else "ready")
    raise SystemExit(3 if job.state["stopped"] else 0)


if __name__ == "__main__":
    main()
