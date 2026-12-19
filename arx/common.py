"""Canonical records and atomic receipts. No deserialization of executable objects."""

from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
from pathlib import Path


def encode(obj):
    return json.dumps(
        obj, allow_nan=False, ensure_ascii=True, separators=(",", ":"), sort_keys=True
    )


def _unique(pairs):
    items = dict(pairs)
    if len(items) != len(pairs):
        raise ValueError("duplicate JSON keys")
    return items


def decode(raw):
    obj = json.loads(raw, object_pairs_hook=_unique)
    encode(obj)  # also rejects non-finite exponents and NaN
    return obj


def digest(raw):
    if not isinstance(raw, bytes):
        raw = encode(raw).encode()
    return hashlib.sha256(raw).hexdigest()


def read(path):
    return decode(Path(path).read_bytes())


def atomic(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not isinstance(content, bytes):
        content = (encode(content) + "\n").encode()
    fd, name = tempfile.mkstemp(prefix=".stage-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
        parent = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    finally:
        Path(name).unlink(missing_ok=True)


def check(test, reason):
    if not test:
        raise ValueError(reason)


def number(value, lo=-1e30, hi=1e30):
    return type(value) in (int, float) and lo <= value <= hi and math.isfinite(value)


def seed_of(*parts):
    return int(digest(parts)[:8], 16)


def source_id():
    root = Path(__file__).parent
    files = [
        root / (name + ".py")
        for name in "common contract policy population ledger study tasks training worker audit provenance literals memory".split()
    ]
    return digest({p.name: digest(p.read_bytes()) for p in files})
