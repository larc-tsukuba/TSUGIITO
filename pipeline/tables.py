"""Streaming readers and release paths."""

import csv
import gzip
import re
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
FROZEN = HERE / "frozen"
ONTOLOGY = HERE.parent / "src/tsugiito/data/mp.obo"


def records(path, delimiter="\t"):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream, delimiter=delimiter)


def rows(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            if not line.startswith(("#", "!")):
                yield line.rstrip("\r\n").split("\t")


def pair_key(a, b):
    return tuple(sorted((a, b)))


def obo(path):
    terms = {}
    for block in path.read_text().split("[Term]\n")[1:]:
        fields = defaultdict(list)
        for line in block.split("\n[", 1)[0].splitlines():
            key, _, value = line.partition(": ")
            fields[key].append(value.split(" ! ", 1)[0])
        if fields["id"] and fields["is_obsolete"] != ["true"]:
            terms[fields["id"][0]] = fields
    return terms


def pmids(value):
    return set(re.findall(r"(?<!\d)[1-9]\d*(?!\d)", value))
