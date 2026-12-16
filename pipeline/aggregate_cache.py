"""Reuse source aggregates only inside a checksum-verified monthly build."""

import hashlib
import json
import os
import sys
import tempfile
from functools import cache
from pathlib import Path

from inputs import manifest_rows


def pack(value):
    """Keep sets and tuple keys without deserializing executable objects."""
    if isinstance(value, dict):
        return ["dict", [[pack(k), pack(v)] for k, v in value.items()]]
    if isinstance(value, (set, list, tuple)):
        return [type(value).__name__, [pack(x) for x in value]]
    return value


def unpack(value):
    if not isinstance(value, list):
        return value
    kind, items = value
    if kind == "dict":
        return {unpack(k): unpack(v) for k, v in items}
    return {"set": set, "tuple": tuple, "list": list}[kind](map(unpack, items))


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


@cache
def recipe():
    here = Path(__file__).parent
    import numpy as np
    import pandas as pd

    h = hashlib.sha256(str((sys.version, np.__version__, pd.__version__)).encode())
    for path in sorted([*here.glob("*.py"), *here.parent.glob("src/tsugiito/**/*.py"), here / "requirements.txt"]):
        h.update(path.name.encode())
        h.update(path.read_bytes())
    return h.hexdigest()


def reuse(name, sources, context, compute):
    directory = os.getenv("TSUGIITO_AGGREGATES")
    if not directory:
        return compute()
    manifest = manifest_rows()
    identity = fingerprint([recipe(), name, {k: manifest[k]["sha256"] for k in sources.split()}, context])
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    target = root / (name + ".json")
    if target.is_file():
        with target.open("rb") as stream:
            if stream.readline().strip() == identity.encode():
                expected = stream.readline().strip()
                data = stream.read()
                if hashlib.sha256(data).hexdigest().encode() == expected:
                    print("Reuse aggregate:", name, flush=True)
                    return unpack(json.loads(data))
    value = compute()
    data = json.dumps(pack(value), allow_nan=False, separators=(",", ":")).encode()
    with tempfile.NamedTemporaryFile(dir=root, delete=False) as stream:
        stream.write((identity + "\n" + hashlib.sha256(data).hexdigest() + "\n").encode())
        stream.write(data)
    Path(stream.name).replace(target)
    return value
