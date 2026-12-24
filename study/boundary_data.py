"""Independent task roster for pricing the last confirmation.

Assessment responses are materialized only by the second stage. The series
repos have distinct official files. Only their TRAIN blobs are read at search.
"""

import csv
import gzip
import io
import json
import random
import subprocess
from functools import lru_cache

import numpy as np

from study.check import require
from study.neural import Network
from study.sources import PMLB, STUDY, WORK, fetch, git, penn, sha, verified

SPEC = json.loads((STUDY / "boundary.json").read_bytes())
TABLES = SPEC["tables"]
SERIES = {n: (repo, c, r) for repo, c in SPEC["series"].items() for n, r in c["tasks"].items()}
TASKS = tuple(sorted((*TABLES, *SERIES)))
# Development uses only the training and validation rows from the earlier classifier work.
# The comparison requires exact feature grouping, so leave out the speaker-based vowel task.
BANK = tuple(n for n in PMLB if n != "vowel")


def data_path(n):
    return f"datasets/classification/{n}/{n}.tsv.gz"


def inputs(history):
    root = fetch("penn")
    if history:
        return
    missing = [data_path(n) for n in TABLES if not (root / data_path(n)).is_file()]
    if missing:
        git("penn", "checkout", "-q", "HEAD", "--", *missing)
    for repo, meta in SPEC["series"].items():
        dst = WORK / repo
        url = f"https://github.com/{meta['repo']}.git"
        if not dst.exists():
            dst.mkdir()
            git(repo, "init", "-q")
            git(repo, "remote", "add", "origin", url)
            git(repo, "config", "remote.origin.promisor", "true")
            git(repo, "config", "remote.origin.partialclonefilter", "blob:none")
        require(
            (dst / ".git").is_dir() and git(repo, "remote", "get-url", "origin") == url,
            "unexpected series source",
        )
        if subprocess.run(
            ["git", "-C", dst, "rev-parse", "--verify", "--quiet", "HEAD"],
            stdout=subprocess.DEVNULL,
        ).returncode:
            git(repo, "fetch", "-q", "--depth=1", "--filter=blob:none", "origin", meta["revision"])
            git(repo, "update-ref", "HEAD", meta["revision"])
        require(git(repo, "rev-parse", "HEAD") == meta["revision"], "incorrect series snapshot")


def _array(x):
    a = np.ascontiguousarray(x, dtype="<f8")
    require(a.ndim == 2 and np.isfinite(a).all(), "invalid inputs")
    a[a == 0] = 0.0
    return a


def _partition(x, salt, sides):
    """Group exact feature vectors before deciding which labels to parse."""
    keys = [r.tobytes() for r in x]
    grouped = sorted(set(keys), key=lambda b: sha(salt.encode() + b))
    cuts = [int(len(grouped) * p) for p in sides]
    lookup = {k: sum(j >= c for c in cuts) for j, k in enumerate(grouped)}
    return np.array([lookup[k] for k in keys])


def table(raw, n, terminal):
    spec = TABLES[n]
    read = csv.reader(io.StringIO(gzip.decompress(raw).decode()), delimiter="\t")
    header = next(read)
    require(header == spec["header"] and "target" in header, "schema mismatch")
    keep = [i for i, k in enumerate(header) if k != "target" and k not in spec["drop"]]
    rows = list(read)
    require(
        len(rows) == spec["rows"] and all(len(r) == len(header) for r in rows), "wrong table size"
    )
    x = _array([[r[j] for j in keep] for r in rows])
    groups = _partition(x, "boundary/" + n, (0.60, 0.75, 0.875))
    use = np.flatnonzero(groups <= (3 if terminal else 1))
    y = np.array([float(rows[i][header.index("target")]) for i in use])
    return x[use], y, groups[use]


def _series(n, split):
    repo, c, paths = SERIES[n]
    path, blob = paths[split]
    full = c["revision"] + ":" + path
    require(git(repo, "rev-parse", full) == blob, "unrecognized time series")
    raw = subprocess.check_output(["git", "-C", WORK / repo, "cat-file", "blob", full])
    lines = raw.decode("utf-8-sig").splitlines()
    if path.endswith(".ts"):
        start = next(i for i, s in enumerate(lines) if s.strip().lower() == "@data")
        rows = [s.rsplit(":", 1) for s in lines[start + 1 :] if s.strip()]
        xx, y = [r[0].split(",") for r in rows], [r[1] for r in rows]
    else:
        rows = [s.split("\t") for s in lines if s.strip()]
        xx, y = [r[1:] for r in rows], [r[0] for r in rows]
    values = _array(xx)
    require(values.shape[1] >= 24, "time series is too short")
    x = _array(np.column_stack([t.mean(axis=1) for t in np.array_split(values, 24, axis=1)]))
    return x, np.asarray(y, dtype="<f8")


def series(n, terminal):
    x, y = _series(n, "train")
    group = _partition(x, "boundary/dev/" + n, (0.80,))
    if not terminal:
        return x, y, group
    v, w = _series(n, "test")
    # Retain the original file boundary even when a benchmark contains copies.
    seen = {r.tobytes() for r in x}
    mask = np.array([r.tobytes() not in seen for r in v])
    test = _partition(v[mask], "boundary/replicate/" + n, (0.50,)) + 2
    return np.vstack([x, v[mask]]), np.concatenate([y, w[mask]]), np.concatenate([group, test])


def history(n):
    require(n in BANK, "historical population changed")
    x, y, g = penn(n)
    groups = g.copy()
    groups[g == 0] = _partition(x[g == 0], "bank/dev/" + n, (0.80,))
    groups[g == 1] = _partition(x[g == 1], "bank/repeat/" + n, (0.50,)) + 2
    return x, y, groups


@lru_cache(maxsize=1)
def data(n, terminal=False):
    require(set(BANK).isdisjoint(TASKS), "overlap with learning set")
    if n in BANK:
        x, y, group = history(n)
    elif n in TABLES:
        raw = verified("penn", data_path(n))
        require(sha(raw) == TABLES[n]["sha256"], "unexpected classifier file")
        x, y, group = table(raw, n, terminal)
    else:
        x, y, group = series(n, terminal)
    classes = np.unique(y[group == 0])
    require(2 <= len(classes) <= 32 and np.isin(y, classes).all(), "absent training class on " + n)
    if n in TABLES:
        require(len(classes) == TABLES[n]["classes"], "wrong class count")
    if not terminal:
        dev = group < 2
        x, y, group = x[dev], y[dev], group[dev]
    parts = [{r.tobytes() for r in x[group == i]} for i in range(4 if terminal else 2)]
    require(
        all(parts) and sum(map(len, parts)) == len(set.union(*parts)), "cross-partition duplicate"
    )
    return x, np.searchsorted(classes, y).astype("<i4"), group


def network(source, part, horizon):
    """Only complete restarts stretch the horizon. A prefix never sees assessment rows."""
    x, y, g = source
    tr = g <= int(part == 3)
    te = np.flatnonzero(g == part)
    require(part in (1, 2, 3) and te.size > 0 and not tr[te].any(), "bad evaluation block")
    if part == 1 and len(te) > 256:
        te = np.array(random.Random(8801).sample(te.tolist(), 256))
    sd = x[tr].std(axis=0)
    scaled = np.clip((x - x[tr].mean(axis=0)) / np.where(sd > 1e-10, sd, 1.0), -6, 6)
    net = Network(scaled[tr], y[tr], scaled[te], y[te])
    native = net.train

    def train(d, k, cfg, seed, x, y, n, state, start, end, h, v, z, size, final, scores):
        if final:
            require(start == 0 and end == h, "incomplete clean restart")
            end = horizon
        return native(
            d, k, cfg, seed, x, y, n, state, start, end, horizon, v, z, size, final, scores
        )

    net.train = train
    return net


if __name__ == "__main__":
    # Structural preflight never invokes a trainer or reads a new task's test file.
    inputs(False)
    for name in (*BANK, *TASKS):
        try:
            x, y, g = data(name, name in BANK)
            print(name, x.shape, len(set(y[g == 0])), np.bincount(g).tolist(), flush=True)
        except Exception as err:
            print(name, "INVALID", type(err).__name__, str(err)[:120], flush=True)
            raise
