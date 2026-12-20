"""Public inputs only. Use the same pinned bytes on a fresh checkout and on resume."""

import csv
import gzip
import hashlib
import io
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "work" / "v2"
STUDY = ROOT / "study"
PINS = {
    "lc": ("ltiao/LCBenchLite", "42ea3c2f1138920d62a089fefd793490a801233e"),
    "reader": ("hyparam/hyparquet", "ead965f1f6aa388ed557ca078b1808858bba8768"),
    "nas": ("MITAutoML/accelerating_nas", "82ed099d8ef1c8b2f4b362232be72cbc55c36d69"),
    "penn": ("ramhiser/penn-ml-benchmarks", "1a3eb3b1c05d7f826da9e722f98a9157614d8a09"),
}
PMLB = (
    "Hill_Valley_with_noise",
    "analcatdata_authorship",
    "balance-scale",
    "cars",
    "ionosphere",
    "led24",
    "magic",
    "mofn-3-7-10",
    "monk2",
    "mushroom",
    "nursery",
    "optdigits",
    "parity5+5",
    "pendigits",
    "ring",
    "satimage",
    "spambase",
    "texture",
    "threeOf9",
    "tic-tac-toe",
    "twonorm",
    "vowel",
    "waveform-40",
    "wine-quality-red",
    "xd6",
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def path(name):
    return f"datasets/classification/{name}/{name}.tsv.gz"


def git(name, *args):
    return subprocess.check_output(["git", "-C", WORK / name, *args], text=True).strip()


def fetch(name):
    """Fetch only explicitly pinned objects. Never change an existing checkout."""
    owner, rev = PINS[name]
    root = WORK / name
    if not root.exists():
        root.mkdir(exist_ok=False, parents=True)
        git(name, "init", "-q")
        git(name, "remote", "add", "origin", f"https://github.com/{owner}.git")
        git(name, "config", "remote.origin.promisor", "true")
        git(name, "config", "remote.origin.partialclonefilter", "blob:none")
    if not (root / ".git").is_dir():
        raise ValueError(f"{name} is not a git checkout")
    if subprocess.run(
        ["git", "-C", root, "rev-parse", "--verify", "--quiet", "HEAD"], stdout=subprocess.DEVNULL
    ).returncode:
        if git(name, "remote", "get-url", "origin") != f"https://github.com/{owner}.git":
            raise ValueError("unexpected input remote")
        git(name, "fetch", "-q", "--depth=1", "--filter=blob:none", "origin", rev)
        if name in {"lc", "penn"}:
            git(name, "update-ref", "HEAD", rev)
        else:
            git(name, "checkout", "-q", "--detach", rev)
    if git(name, "rev-parse", "HEAD") != rev:
        raise ValueError(f"wrong {name} version")
    if name in {"lc", "penn"}:
        files = (
            [path(n) for n in PMLB]
            if name == "penn"
            else [
                f
                for f in git(name, "ls-tree", "-r", "--name-only", "HEAD").splitlines()
                if f.endswith(("/metrics.parquet.gzip", "/config.parquet.gzip"))
            ]
        )
        missing = [f for f in files if not (root / f).exists()]
        if missing:
            git(name, "checkout", "-q", "HEAD", "--", *missing)
    elif git(name, "status", "--porcelain"):
        raise ValueError(f"modified {name} checkout")
    return root


def verified(name, filename):
    """Read from the pinned Git tree, independent of worktree contents."""
    data = subprocess.check_output(
        ["git", "-C", WORK / name, "cat-file", "blob", f"{PINS[name][1]}:{filename}"]
    )
    return data


def penn(name, *, final=False):
    """Remove identifiers and target-derived columns, then group before splitting."""
    import numpy as np

    if name not in PMLB:
        raise ValueError("unknown task")
    data = verified("penn", path(name))
    # The original EPistasisLab repository now serves pointers. Pin the actual content too.
    refs = json.loads((STUDY / "pmlb.json").read_text())
    if sha(data) != refs[name]:
        raise ValueError(f"incorrect source bytes for {name}")
    reader = csv.reader(io.StringIO(gzip.decompress(data).decode()), delimiter="\t")
    header = next(reader)
    deny = {"target"}
    if name == "cars":
        deny.add("brand")
    if name == "vowel":
        deny.update(("Speaker Number", "Train or Test", "Sex"))
    if not deny.issubset(header):
        raise ValueError("unexpected dataset schema")
    rows = list(reader)
    if len(rows) != json.loads((STUDY / "tasks.json").read_text())["fresh_rows"][name]:
        raise ValueError("source population changed")
    cols = [j for j, h in enumerate(header) if h not in deny]
    x = np.array([[r[j] for j in cols] for r in rows], dtype="<f8", order="C")
    if not np.isfinite(x).all():
        raise ValueError("nonfinite features")
    x[x == 0] = 0  # normalize signed zero before grouping
    groups = [row.tobytes() for row in x]
    # In the vowel task the same speaker can have many different recordings.
    if name == "vowel":
        speakers = [float(r[header.index("Speaker Number")]) for r in rows]
        groups = [str(int(j)).encode() for j in speakers]
    # Fix the partition without consulting labels. Keep duplicates on one side.
    salt = ("arx-exchange/" + name + "/").encode()
    unique = sorted(set(groups), key=lambda g: sha(salt + g))
    split = {
        g: (0 if k < 0.6 * len(unique) else 1 if k < 0.8 * len(unique) else 2)
        for k, g in enumerate(unique)
    }
    part = np.array([split[g] for g in groups], dtype=np.uint8)
    if len(set(part)) != 3:
        raise ValueError("empty split")
    ids = [set(row.tobytes() for row in x[part == k]) for k in range(3)]
    if any(ids[a] & ids[b] for a, b in ((0, 1), (1, 2), (0, 2))):
        raise ValueError("shared input across partitions")
    visible = part <= (2 if final else 1)
    # Do not parse test targets while constructing development tensors.
    index = header.index("target")
    lab = np.array([rows[j][index] for j in np.where(visible)[0]], dtype="<f8")
    labels = np.unique(lab[part[visible] == 0])
    if not np.isin(lab, labels).all():
        raise ValueError("missing training class")
    return x[visible], np.searchsorted(labels, lab).astype("<i4"), part[visible]


if __name__ == "__main__":
    import sys

    for source in sys.argv[1:] or PINS:
        print(source, fetch(source).name, PINS[source][1], flush=True)
