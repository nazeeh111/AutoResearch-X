"""Write-once checkpoints for complete slates and a verifiable freeze barrier."""

import gzip
import json
import os
import tempfile
import time
from pathlib import Path

from arx.exchange import digest
from study.sources import ROOT, STUDY, WORK, sha

RUN = WORK / "run"
SOURCE = (
    "arx/exchange.py",
    "arx/calibration.py",
    "study/calibrate.py",
    "study/lcbench.mjs",
    "study/mlp.cpp",
    "study/neural.py",
    "study/pmlb.json",
    "study/policies.py",
    "study/workloads.py",
    "study/sources.py",
    "study/records.py",
    "study/experiment.py",
    "study/protocol.md",
    "study/tasks.json",
    "study/dev.json",
    "study/comparisons.json",
    "study/check.py",
    "study/statistics.py",
)


def encode(obj):
    return (json.dumps(obj, allow_nan=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def write(path, raw):
    """Preserve a previously committed result, even through concurrent attempts."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError(f"refusing to overwrite a different {path.name}")
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
            os.link(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def identity(modeldir):
    files = {s: sha((ROOT / s).read_bytes()) for s in SOURCE}
    models = {p.name: sha(p.read_bytes()) for p in sorted(modeldir.glob("*.json"))}
    if len(models) != 7:
        raise ValueError("missing or unexpected forecast bundle")
    return {"sources": files, "models": models}


def checkpoint(phase, key, context, generate, *, units=0):
    path = RUN / "parts" / phase / (key + ".json.gz")
    if path.exists():
        x = json.loads(gzip.decompress(path.read_bytes()))
    else:
        intent = None
        if units:
            # Dispatch only after a durable charge. A hard-killed attempt is
            # charged at the recorded upper bound, including on resumption.
            intent = RUN / "attempts" / phase / key / str(time.time_ns())
            write(
                intent.with_suffix(".start"),
                encode({"key": key, "context": context, "units": units}),
            )
        data = generate()
        x = {"key": key, "context": context, "data": data, "sha": digest(data)}
        if intent is not None:
            x["attempt"] = intent.name
        write(path, gzip.compress(encode(x), mtime=0))
    if x["context"] != context or x["key"] != key or x["sha"] != digest(x["data"]):
        raise ValueError(f"mismatched checkpoint {key}")
    return x


def bundle(folder, name, rows):
    if not rows or len({r["key"] for r in rows}) != len(rows):
        raise ValueError("empty or duplicate roster")
    raw = gzip.compress(b"".join(map(encode, rows)), compresslevel=6, mtime=0)
    write(folder / (name + ".jsonl.gz"), raw)
    return sha(raw)


def load(folder, name, checksum, context):
    raw = (folder / (name + ".jsonl.gz")).read_bytes()
    if sha(raw) != checksum:
        raise ValueError(f"{name} archive changed")
    seen = set()
    for line in gzip.decompress(raw).splitlines():
        row = json.loads(line)
        if row["context"] != context or row["key"] in seen or digest(row["data"]) != row["sha"]:
            raise ValueError(f"incorrect context or altered {name} record")
        seen.add(row["key"])
        yield row["key"], row["data"]


def frozen(folder, modeldir):
    raw = (folder / "freeze.json").read_bytes()
    seal = json.loads(raw)
    if seal["identity"] != identity(modeldir):
        raise ValueError("study source or prior changed since the freeze")
    cases = dict(load(folder, "search", seal["search"], digest(seal["identity"])))
    if len(cases) != seal["count"] or digest(list(cases)) != seal["keys"]:
        raise ValueError("incomplete freeze")
    enrollment(cases)
    return sha(raw), cases


def released(folder=STUDY / "results", modeldir=STUDY / "models"):
    sealed, cases = frozen(folder, modeldir)
    end = json.loads((folder / "complete.json").read_text())
    if end["freeze"] != sealed:
        raise ValueError("confirmation belongs to a different search")
    terminal = dict(load(folder, "outcomes", end["outcomes"], sealed))
    if list(cases) != list(terminal):
        raise ValueError("terminal records do not cover the frozen slate")
    from study.check import check_all

    check_all(cases, terminal, replay=False)
    return cases, terminal


def interruptions():
    """A matching committed checkpoint settles exactly one durable intent."""
    lost = []
    for path in sorted((RUN / "attempts").glob("**/*.start")):
        phase = path.relative_to(RUN / "attempts").parts[0]
        attempt = json.loads(path.read_text())
        dest = RUN / "parts" / phase / (attempt["key"] + ".json.gz")
        if dest.exists():
            row = json.loads(gzip.decompress(dest.read_bytes()))
            if (
                row.get("attempt") == path.stem
                and row["context"] == attempt["context"]
                and row["sha"] == digest(row["data"])
            ):
                continue
        lost.append({"phase": phase, **attempt})
    return lost


def enrollment(cases):
    """Reject missing arms, altered coverage and reuse before opening outcomes."""
    populations = json.loads((STUDY / "tasks.json").read_text())
    panels = json.loads((STUDY / "comparisons.json").read_text())["panels"]
    slates = {
        "lc": {name: 30 for name in populations["held_out_lc"]},
        "nas": {
            name: (n - 80) // 48
            for name, (n, _) in populations["architecture_rows_and_columns"].items()
        },
        "fresh": {name: 4 for name in populations["fresh_rows"]},
    }
    keys = [
        f"{suite}/{name}/{block:03d}"
        for suite, counts in slates.items()
        for name, n in counts.items()
        for block in range(n)
    ]
    if set(keys) != set(cases):
        raise ValueError("cohort enrollment differs")
    dev = set(populations["development_openml_task_and_rows"])
    if dev.intersection(slates["lc"]) or dev.intersection(slates["fresh"]):
        raise ValueError("development task in assessment")
    for key, row in cases.items():
        if set(row["arms"]) != set(panels[key.split("/")[0]]["arms"]):
            raise ValueError("missing comparator")
