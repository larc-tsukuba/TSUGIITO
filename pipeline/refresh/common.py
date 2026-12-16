"""What the refresh scripts share: the genes of the cards, tables with a provenance comment, and polite web requests.

The refresh scripts rewrite the pinned side tables (src/tsugiito/data, pipeline/frozen/pathology_calls.tsv) from their sources.
Raw answers are kept in a directory given by the caller and are not asked for twice, so an interrupted run can be
repeated. Downloaded files are untrusted data: they are read as data only.
"""
import csv
import gzip
from http.client import IncompleteRead
import io
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

PIPELINE = Path(__file__).resolve().parent.parent
TABLES = PIPELINE.parent / "src" / "tsugiito" / "data"
FROZEN = PIPELINE / "frozen"
AGENT = "tsugiito-build/1.0"  # a generic client name; no contact details are sent
sys.path.insert(0, str(PIPELINE))


def card_genes(web, roles=("unknown", "known")):
    """Every gene in the given roles of any card, from the index of each card set: {MGI id: symbol}."""
    genes = {}
    for path in sorted(Path(web).glob("cards*_index.json")):
        for card in json.loads(path.read_text(encoding="utf-8")):
            for role in roles:
                genes[card[f"{role}_mgi"]] = card[f"{role}_gene"]
    if not genes:
        raise SystemExit(f"No card index under {web}")
    return genes


def rows_of(path):
    """The rows of a tab-separated table, plain or gzipped, without its provenance comment."""
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8", newline="") as handle:
        yield from csv.DictReader((line for line in handle if not line.startswith("#")), delimiter="\t")


def write_table(path, header, columns, rows):
    """Write rows (lists or dicts) under a provenance comment; a .gz file carries no time stamp, so that the same rows
    give the same bytes. The file appears only when it is complete."""
    path = Path(path)
    text = io.StringIO()
    text.write(header.rstrip("\n") + "\n")
    writer = csv.writer(text, delimiter="\t", lineterminator="\n")
    writer.writerow(columns)
    count = 0
    for count, row in enumerate(rows, 1):
        writer.writerow([row[column] for column in columns] if isinstance(row, dict) else row)
    body = text.getvalue().encode("utf-8")
    temporary = path.with_name(path.name + ".part")
    temporary.write_bytes(gzip.compress(body, mtime=0) if path.suffix == ".gz" else body)
    temporary.replace(path)
    print(f"{path.name}: {count:,} rows, {path.stat().st_size:,} bytes", flush=True)


def ask(url, data=None, timeout=300, tries=5):
    """The body of one request, asked again after a growing wait on a network or server error."""
    for attempt in range(1, tries + 1):
        try:
            request = urllib.request.Request(url, data=data, headers={"User-Agent": AGENT})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError, IncompleteRead) as error:
            code = getattr(error, "code", None)
            if attempt == tries or (code is not None and code < 500 and code != 429):
                raise
            print(f"asking again after {error}", flush=True)
            time.sleep(10 * attempt)
    raise RuntimeError("unreachable")
