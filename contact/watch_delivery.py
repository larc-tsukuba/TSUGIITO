"""Start the private delivery workflow only when a message is ready.

Windows Task Scheduler runs a fixed local copy as the signed-in operator.
The separate readiness key cannot read, acknowledge or create messages.
"""
import ctypes
import datetime
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys

REPO = "akikuno/TSUGIITO-contact"
HOST = "tsugiito-contact-dev.akuno.workers.dev"
GH = Path(r"C:\Program Files\GitHub CLI\gh.exe")


def readiness_key(folder):
    class Blob(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]

    raw = (folder / "ready.dpapi").read_bytes()
    buf = ctypes.create_string_buffer(raw)
    source = Blob(len(raw), ctypes.addressof(buf))
    out = Blob()
    if not ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(source), None, None, None, None, 1, ctypes.byref(out)
    ):
        raise RuntimeError("Readiness key unavailable")
    try:
        return ctypes.string_at(out.data, out.size).decode("ascii")
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(out.data))


def ready(folder):
    conn = http.client.HTTPSConnection(HOST, timeout=15)
    try:
        conn.request("POST", "/inbox/ready", body=b"{}", headers={
            "Authorization": "Bearer " + readiness_key(folder),
            "Content-Type": "application/json",
        })
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError("Readiness check failed")
        value = json.loads(response.read(128))["ready"]
        if type(value) is not bool:
            raise ValueError("Invalid readiness flag")
        return value
    finally:
        conn.close()


def gh(*args):
    return subprocess.run(
        [GH, *args], check=True, timeout=25, text=True, encoding="utf-8",
        env={**os.environ, "GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1"},
        stdin=subprocess.DEVNULL, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW,
    ).stdout.strip()


def check(folder, dry_run=False):
    waiting = ready(folder)
    if not waiting and not dry_run:
        return "idle"
    repo = json.loads(gh("api", "repos/" + REPO))
    if repo.get("private") is not True or repo.get("full_name") != REPO:
        raise RuntimeError("Private repository unavailable")
    workflow = "repos/" + REPO + "/actions/workflows/deliver.yml"
    if json.loads(gh("api", workflow))["state"] != "active":
        raise RuntimeError("Workflow disabled")
    runs = json.loads(gh("api", workflow + "/runs?branch=main&per_page=10"))["workflow_runs"]
    if any(run["status"] != "completed" for run in runs):
        return "busy"
    if dry_run:
        return "ready" if waiting else "idle"
    gh("workflow", "run", "deliver.yml", "--repo", REPO, "--ref", "main", "-f", "check=false")
    return "dispatched"


if __name__ == "__main__":
    folder = Path(__file__).resolve().parent
    dry_run = sys.argv[1:] == ["--dry-run"]
    if sys.argv[1:] and not dry_run:
        sys.exit(2)
    try:
        result = check(folder, dry_run)
    except Exception as exc:
        result = "error " + type(exc).__name__
    if dry_run:
        print(result)
    else:
        stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
        (folder / "last-check.txt").write_text(stamp + " " + result + "\n", encoding="ascii")
    sys.exit(int(result.startswith("error")))
