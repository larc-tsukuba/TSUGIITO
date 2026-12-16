"""Snapshot mode of fetch_data.py: changed downloads get new checksums, unchanged and manual inputs are carried over."""

import csv
import hashlib
import http.server
import json
import subprocess
import sys
import threading
import zipfile
from pathlib import Path

FETCH = Path(__file__).resolve().parents[1] / "pipeline" / "fetch_data.py"
sys.path.insert(0, str(FETCH.parent))

import pytest  # noqa: E402

import fetch_data  # noqa: E402

FIELDS = ["key", "source", "version_or_access_date", "url", "local_path", "sha256", "licence", "location", "fetch"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def test_snapshot(tmp_path):
    old, new, remote = tmp_path / "old", tmp_path / "new", tmp_path / "remote"
    write(old / "a/same.txt", b"same")
    write(old / "a/changed.txt", b"before")
    write(old / "b/manual.txt", b"manual")
    write(remote / "same.txt", b"same")
    write(remote / "changed.txt", b"after")
    rows = [
        ["same", "S", "v1", (remote / "same.txt").as_uri(), "a/same.txt", sha(b"same"), "", "data", "download"],
        ["changed", "C", "v1", (remote / "changed.txt").as_uri(), "a/changed.txt", sha(b"before"), "", "data",
         "download"],
        ["manual", "M", "v1", "https://example.org", "b/manual.txt", sha(b"manual"), "", "data", "manual"],
        ["bundled", "B", "v1", "", "pipeline/x.tsv", "0" * 64, "", "repo", "bundled"],
    ]
    manifest = tmp_path / "manifest.tsv"
    with manifest.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(FIELDS)
        writer.writerows(rows)
    out = tmp_path / "manifest_new.tsv"
    result = subprocess.run(
        [sys.executable, str(FETCH), str(new), "--manifest", str(manifest), "--snapshot-from", str(old),
         "--manifest-out", str(out), "--date", "2027-01-01"],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr
    assert (new / "a/same.txt").read_bytes() == b"same"
    assert (new / "a/changed.txt").read_bytes() == b"after"
    assert (new / "b/manual.txt").read_bytes() == b"manual"
    with out.open(encoding="utf-8", newline="") as stream:
        written = {row["key"]: row for row in csv.DictReader(stream, delimiter="\t")}
    assert written["changed"]["sha256"] == sha(b"after")
    assert written["changed"]["version_or_access_date"] == "2027-01-01 downloaded"
    assert written["same"]["version_or_access_date"] == "v1"
    assert written["bundled"]["sha256"] == "0" * 64


def manifest_row(key, old, version, path, url):
    return dict(zip(FIELDS, [key, "S", version, url, path, sha((old / path).read_bytes()), "", "data", "download"]))


def test_damaged_files_stop_the_snapshot(tmp_path):
    """A file cut to less than 80%, or with another number of columns, is an error; SIGNOR falls back instead."""
    old, new, remote = tmp_path / "old", tmp_path / "new", tmp_path / "remote"
    for name in ("short.tsv", "wide.tsv", "signor.tsv", "gencc.tsv"):
        write(old / name, b"a\tb\n" * 100)
    write(remote / "short.tsv", b"a\tb\n" * 79)
    write(remote / "wide.tsv", b"a\tb\tc\n" * 100)
    write(remote / "signor.tsv", b"<html>\n")
    write(remote / "gencc.tsv", b"a\tb\tc\n" * 100)
    rows = [manifest_row(key, old, "v1", name, (remote / name).as_uri())
            for key, name in [("short", "short.tsv"), ("wide", "wide.tsv"), ("signor_mouse", "signor.tsv"),
                              ("gencc", "gencc.tsv")]]
    manifest, out = tmp_path / "manifest.tsv", tmp_path / "out.tsv"
    fetch_data.write_manifest(manifest, FIELDS, rows)
    result = subprocess.run(
        [sys.executable, str(FETCH), str(new), "--manifest", str(manifest), "--snapshot-from", str(old),
         "--manifest-out", str(out)], capture_output=True, text=True, check=False)
    assert result.returncode != 0
    report = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
    assert len(report["errors"]) == 2
    assert "less than 80%" in report["errors"][0] and "3 columns instead of 2" in report["errors"][1]
    assert len(report["warnings"]) == 2 and report["changed"] == ["gencc"]
    assert (new / "signor.tsv").read_bytes() == b"a\tb\n" * 100
    # the same snapshot asked for again uses what it has: gencc.tsv is gone from the server and still counts as changed
    (remote / "gencc.tsv").unlink()
    subprocess.run(result.args, capture_output=True, check=False)
    report = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
    assert len(report["errors"]) == 2 and report["changed"] == ["gencc"]


def test_releases_move_to_the_newest_complete_one():
    base = "https://ftp.ensembl.org/pub/release-116/tsv/ensembl-compara/homologies/mus_musculus"
    impc = "https://x/release-25.0/results/{}.csv.gz"
    rows = [
        {"key": "impc_assertions", "version_or_access_date": "25.0", "url": impc.format("a"),
         "local_path": "raw/release-25.0/a.csv.gz"},
        {"key": "impc_statistical_results", "version_or_access_date": "25.0", "url": impc.format("s"),
         "local_path": "raw/release-25.0/s.csv.gz"},
        {"key": "ensembl_paralog", "version_or_access_date": "116", "local_path": "Compara.116.protein_default.tsv.gz",
         "url": f"{base}/Compara.116.protein_default.tsv.gz"},
    ]
    pages = {
        fetch_data.IMPC_RELEASE: '{"dataReleaseVersion": "26.0"}',
        fetch_data.ENSEMBL_RELEASES: "release-9/ release-116/ release-117/ release-118/",
        base.replace("116", "117") + "/": "Compara.117.protein_default.tsv.gz",  # 118 has no homologies yet
    }
    moved, errors, warnings = fetch_data.resolve_releases(rows, pages.get)
    assert errors == warnings == []
    assert moved == {"IMPC": ("25.0", "26.0"), "Ensembl Compara": ("116", "117")}
    assert rows[1]["local_path"] == "raw/release-26.0/s.csv.gz"
    assert rows[2]["url"].endswith("release-117/tsv/ensembl-compara/homologies/mus_musculus/"
                                   "Compara.117.protein_default.tsv.gz")


def string_and_coxpresdb_rows():
    link = "https://stringdb-downloads.org/download/protein.{0}.v12.0/10090.protein.{0}.v12.0.txt.gz"
    return [{"key": key, "source": "STRING", "version_or_access_date": "v12.0", "url": link.format(name),
             "local_path": f"string/10090.protein.{name}.v12.0.txt.gz"}
            for key, name in (("string_links", "links.full"), ("string_aliases", "aliases"))] + [
        {"key": "coxpresdb", "source": "CoExpressDB", "version_or_access_date": "Mmu v22-05",
         "url": "https://zenodo.org/record/1/files/Mmu-u.v22-05.G1-S1.combat_pca.subagging.z.d.zip",
         "local_path": "raw/CoExpressDB-Mmu-u.v22-05.G1-S1.combat_pca.subagging.z.d.zip"}]


def test_string_and_coxpresdb_move_to_the_newest_release():
    rows = string_and_coxpresdb_rows()
    page = "".join(f'<a href="https://zenodo.org/record/{n}/files/{name}.combat_pca.subagging.z.d.zip">' for n, name in (
        (1, "Mmu-u.v22-05.G1-S1"), (2, "Mmu-u.v27-01.G2-S2"), (3, "Mmu-r.v28-01.G3-S3"), (4, "Hsa-u.v28-01.G4-S4")))
    moved, errors, warnings = fetch_data.resolve_releases(rows, {
        fetch_data.STRING_RELEASE: '[{"string_version": "12.10"}]', fetch_data.COXPRESDB_FILES: page}.get)
    assert errors == warnings == []
    assert moved == {"STRING": ("v12.0", "v12.10"), "COXPRESdb": ("Mmu v22-05", "Mmu v27-01")}
    assert rows[1]["url"].endswith("protein.aliases.v12.10/10090.protein.aliases.v12.10.txt.gz")
    assert rows[2]["url"] == "https://zenodo.org/record/2/files/Mmu-u.v27-01.G2-S2.combat_pca.subagging.z.d.zip"
    assert rows[2]["local_path"] == "raw/CoExpressDB-Mmu-u.v27-01.G2-S2.combat_pca.subagging.z.d.zip"


def test_unreadable_string_and_coxpresdb_pages_keep_the_previous_release():
    rows = string_and_coxpresdb_rows()
    moved, errors, warnings = fetch_data.resolve_releases(rows, lambda url: None)
    assert (moved, errors, len(warnings)) == ({}, [], 2) and rows == string_and_coxpresdb_rows()


@pytest.mark.parametrize("complete", [True, False])
def test_string_files_come_from_one_release(tmp_path, monkeypatch, complete):
    """Both files move to the new release, also when the aliases have the same content; without its aliases both stay."""
    old, new, remote = tmp_path / "old", tmp_path / "new", tmp_path / "remote"
    write(remote / "links.v12.5.txt", b"a\tb\n" * 100)
    if complete:
        write(remote / "aliases.v12.5.txt", b"a\tc\n" * 100)
    rows = []
    for key, name in (("string_links", "links"), ("string_aliases", "aliases")):
        write(old / f"{name}.v12.0.txt", b"a\tc\n" * 100)
        rows.append(manifest_row(key, old, "v12.0", f"{name}.v12.0.txt", (remote / f"{name}.v12.0.txt").as_uri())
                    | {"source": "STRING"})
    manifest, out = tmp_path / "manifest.tsv", tmp_path / "out.tsv"
    fetch_data.write_manifest(manifest, FIELDS, rows)
    monkeypatch.setattr(fetch_data, "read_url", lambda url: None)
    monkeypatch.setattr(fetch_data.resolve_releases, "__defaults__", (lambda url: '[{"string_version": "12.5"}]',))
    monkeypatch.setattr(sys, "argv", ["fetch_data.py", str(new), "--manifest", str(manifest), "--snapshot-from", str(old),
                                      "--manifest-out", str(out)])
    fetch_data.main()
    written = fetch_data.read_manifest(out)[1]
    report = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
    if complete:
        assert [row["version_or_access_date"] for row in written] == ["v12.5", "v12.5"]
        assert report["warnings"] == [] and report["releases"] == {"STRING": ["v12.0", "v12.5"]}
        assert sorted(path.name for path in new.glob("*.txt")) == ["aliases.v12.5.txt", "links.v12.5.txt"]
        return
    assert written == rows
    assert report["changed"] == [] and report["releases"] == {} and len(report["warnings"]) == 2
    assert sorted(path.name for path in new.glob("*.txt")) == ["aliases.v12.0.txt", "links.v12.0.txt"]


def test_biogrid_species_files(tmp_path, monkeypatch):
    def download(url, path):
        with zipfile.ZipFile(path, "w") as packed:
            for species in ("Mus_musculus", "Homo_sapiens", "Danio_rerio"):
                packed.writestr(f"BIOGRID-ORGANISM-{species}-5.0.262.tab3.txt", species)
        return "x"
    monkeypatch.setattr(fetch_data, "download", download)
    item = {"key": "biogrid_mouse", "url": "u", "local_path": "raw/BIOGRID-ORGANISM-Mus_musculus-5.0.261.tab3.txt"}
    previous = tmp_path / "previous"
    previous.write_bytes(b"old")
    (tmp_path / "raw").mkdir()
    (tmp_path / "raw/BIOGRID-ORGANISM-Mus_musculus-5.0.262.tab3.txt").hardlink_to(previous)
    assert fetch_data.fetch_biogrid([item], tmp_path) == {
        "biogrid_mouse": ("5.0.262", "raw/BIOGRID-ORGANISM-Mus_musculus-5.0.262.tab3.txt", sha(b"Mus_musculus"))}
    assert previous.read_bytes() == b"old"
    assert not (tmp_path / "biogrid_latest.zip").exists()


def test_a_cut_archive_is_found_by_its_contents(tmp_path):
    """A zip file with half of the lines keeps its one member, so the uncompressed size has to tell."""
    for name, lines in (("old.zip", 1000), ("cut.zip", 500), ("grown.zip", 1010)):
        with zipfile.ZipFile(tmp_path / name, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("mouse.txt", "a\tb\n" * lines)
    assert "less than 80%" in fetch_data.inspect(tmp_path / "cut.zip", tmp_path / "old.zip")
    assert fetch_data.inspect(tmp_path / "grown.zip", tmp_path / "old.zip") == ""


class BreakingServer(http.server.BaseHTTPRequestHandler):
    """Sends at most 1,000 bytes of the rest of a file and closes the connection; `changes` gives every answer another ETag."""
    body, changes, answers = bytes(range(256)) * 12, False, 0

    def do_GET(self):
        cls = type(self)
        cls.answers += 1
        etag = f'"{cls.answers if cls.changes else 1}"'
        start = 0
        if self.headers.get("Range") and self.headers.get("If-Range") == etag:
            start = int(self.headers["Range"].removeprefix("bytes=").rstrip("-"))
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{len(self.body) - 1}/{len(self.body)}")
        else:
            self.send_response(200)
        self.send_header("ETag", etag)
        self.send_header("Content-Length", str(len(self.body) - start))
        self.end_headers()
        self.wfile.write(self.body[start:start + 1000])
        self.close_connection = True

    def log_message(self, *_):
        pass


@pytest.mark.parametrize(("changes", "expected"), [(False, True), (True, False)])
def test_a_broken_transfer_goes_on_with_the_same_file_only(tmp_path, changes, expected):
    BreakingServer.changes, BreakingServer.answers = changes, 0
    with http.server.HTTPServer(("127.0.0.1", 0), BreakingServer) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        path = tmp_path / "dump"
        done = fetch_data.transfer(f"http://127.0.0.1:{server.server_port}/dump", path, pause=0)
        server.shutdown()
    assert done == expected
    if expected:
        assert path.read_bytes() == BreakingServer.body
