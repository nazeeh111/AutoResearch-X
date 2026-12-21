"""Independent follow-up population. Keep both assessment partitions out of search."""

import ctypes as ct
import gzip
import json
import random
import re
import subprocess
from functools import lru_cache

import numpy as np

from study.check import require
from study.neural import FLAGS, HORIZON, Network
from study.sources import STUDY, WORK, fetch, git, sha, verified

UPSTREAM = "7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68"
ROSTER = json.loads((STUDY / "regression.json").read_bytes())


def filename(name):
    require(name in ROSTER, "unknown regression task")
    return f"datasets/regression/{name}/{name}.tsv.gz"


def prepare():
    root = fetch("penn")
    missing = [filename(n) for n in ROSTER if not (root / filename(n)).exists()]
    if missing:
        git("penn", "checkout", "-q", "HEAD", "--", *missing)


def provenance():
    """Optional audit against a separate checkout of EpistasisLab/pmlb."""
    require(git("pmlb", "rev-parse", "HEAD") == UPSTREAM, "unexpected upstream checkout")
    panels = json.loads((STUDY / "tasks.json").read_bytes())
    prior = (
        set(panels["development_openml_task_and_rows"])
        | set(panels["held_out_lc"])
        | set(panels["fresh_rows"])
    )
    names = {name.split("_", 1)[1].lower() for name in ROSTER}
    require(not names.intersection(n.lower() for n in prior), "overlap with an earlier panel")
    require(len({r["sha256"] for r in ROSTER.values()}) == len(ROSTER), "duplicate file")
    for name, r in ROSTER.items():
        root = f"datasets/{name}/"

        def blob(f):
            return subprocess.check_output(
                ["git", "-C", WORK / "pmlb", "cat-file", "blob", f"{UPSTREAM}:{root}{f}"]
            )

        meta = blob("metadata.yaml")
        fields = re.findall(r"^\s+- name:\s*([^\n]+)", meta.decode(), flags=re.M)
        require(
            sha(meta) == r["metadata"]
            and "task: regression" in meta.decode()
            and [f.strip(" \"'") for f in fields] + ["target"] == r["header"].split("\t"),
            "schema mismatch",
        )
        lines = blob(name + ".tsv.gz").decode().splitlines()
        require(
            lines
            == [
                "version https://git-lfs.github.com/spec/v1",
                "oid sha256:" + r["sha256"],
                "size " + str(r["bytes"]),
            ],
            "upstream pointer changed",
        )
        raw = verified("penn", filename(name))
        require(sha(raw) == r["sha256"] and len(raw) == r["bytes"], "mirror mismatch")
        print(name, r["sha256"], "schema and LFS pointer verified", flush=True)


def partition(raw, name, *, through=1):
    require(through in (1, 3, 4), "unknown assessment boundary")
    rows = gzip.decompress(raw).splitlines()
    cols = rows[0].decode().split("\t")
    spec = ROSTER[name]
    require(
        sha(raw) == spec["sha256"]
        and len(raw) == spec["bytes"]
        and cols == spec["header"].split("\t")
        and len(rows) == spec["n"] + 1
        and len(cols) == spec["columns"] + 1
        and cols[-1] == "target",
        "unexpected source",
    )
    take = list(range(len(cols) - 1))
    if name.startswith("505_"):
        take = [i for i, c in enumerate(cols) if c.startswith("absorbance_")]
        require(len(take) == 100, "unexpected spectra")
    if name.startswith("4544_"):
        require(
            cols[:-1] == [f"V{i}" for i in range(1, 119) if i != 100], "unexpected music schema"
        )
        take = [i for i in take if cols[i] not in {"V117", "V118"}]
    x = np.array(
        [[float(v) for v in row.rsplit(b"\t", 1)[0].split(b"\t")] for row in rows[1:]], dtype="<f8"
    )[:, take]
    require(np.isfinite(x).all(), "nonfinite predictor")
    x[x == 0] = 0.0
    # Identical retained inputs always fall in the same group, even across names.
    bucket = np.array(
        [int(sha(b"sealed-regression/1/" + row.tobytes())[:12], 16) % 100 for row in x]
    )
    group = np.searchsorted([50, 70, 80, 90], bucket, side="right")
    counts = np.bincount(group, minlength=5)
    require(min(counts) >= 8, "insufficient assessment coverage")
    valid = np.flatnonzero(group <= through)
    y = np.array([float(rows[j + 1].rsplit(b"\t", 1)[1]) for j in valid], dtype="<f8")
    require(np.isfinite(y).all(), "nonfinite response")
    return x[valid], y, group[valid], counts.tolist()


def data(name, *, through=1):
    return partition(verified("penn", filename(name)), name, through=through)


@lru_cache(maxsize=1)
def native_regression():
    src = STUDY / "regressor.cpp"
    WORK.mkdir(exist_ok=True, parents=True)
    lib = WORK / ("regressor-" + sha(src.read_bytes())[:14] + ".so")
    subprocess.run(
        ["c++", *FLAGS, "-Wall", "-Wextra", "-Werror", str(src), "-o", str(lib)], check=True
    )
    fun = ct.CDLL(str(lib)).regress
    f = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")
    i = ct.c_int
    fun.argtypes = [i, i, f, ct.c_uint32, f, f, i, f, i, i, i, f, f, i, ct.c_bool, f]
    fun.restype = i
    return fun


class Regressor(Network):
    """Reuse deterministic state continuation and the ordinary independent check."""

    def __init__(self, source, setting):
        x, y, groups, _ = source
        require(setting in ("dev", "original", "expanded", "long"), "unknown setting")
        train = np.flatnonzero(groups <= int(setting in ("expanded", "long")))
        valid = np.flatnonzero(
            groups == {"dev": 1, "original": 2, "expanded": 3, "long": 4}[setting]
        )
        require(len(valid) > 0 and not np.intersect1d(train, valid).size, "invalid split")
        if setting == "dev" and len(valid) > 256:
            valid = np.array(random.Random(281).sample(valid.tolist(), 256))
        mean, std = x[train].mean(0), x[train].std(0)
        a = np.clip((x - mean) / np.where(std > 1e-10, std, 1), -6, 6)
        self.scale = float(y[train].std())
        require(self.scale > 0 and np.isfinite(self.scale), "constant training response")
        b = (y - y[train].mean()) / self.scale
        self.x, self.v = [np.ascontiguousarray(a[group], dtype="<f8") for group in (train, valid)]
        self.y, self.w = b[train], b[valid]
        self.dim, self.k = self.x.shape[1], 1
        self.count = (self.dim + 1) * 16 + 17
        self.train = self.double_length if setting == "long" else native_regression()

    @staticmethod
    def double_length(
        d, k, cfg, seed, x, y, n, state, start, end, horizon, v, z, size, last_only, scores
    ):
        # The inherited confirm() always starts from zero. Stretch the optimizer
        # schedule as well as the number of updates. Only one terminal score.
        require(last_only and start == 0 and end == horizon == HORIZON, "incomplete long run")
        return native_regression()(
            d, k, cfg, seed, x, y, n, state, 0, 2 * end, 2 * horizon, v, z, size, True, scores
        )

    def evaluate(self, recipe, state):
        boundary = (self.dim + 1) * 16
        a = state[:boundary].reshape(self.dim + 1, 16)
        h = self.v @ a[:-1] + a[-1]
        z = np.where(h > 0, h, h * recipe[4])
        pred = z @ state[boundary : boundary + 16] + state[boundary + 16]
        return -float(np.mean(np.abs(pred - self.w)))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", action="store_true")
    args = parser.parse_args()
    prepare()
    if args.upstream:
        provenance()
    for name in ROSTER:
        source = data(name)
        net = Regressor(source, "dev")
        print(name, net.dim, source[-1], flush=True)
