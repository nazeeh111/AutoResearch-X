"""Order the three frozen decisions before the first assessment dispatch.

The underlying primary search and scorer are pinned at their original versions.
The release entry point holds one lock across the preflight and every scorer.
"""

import argparse
import json
import subprocess
import sys
import time

from arx.exchange import digest
from arx.study import exclusive
from study import census, option
from study.check import require
from study.experiment import meter
from study.records import RUN, encode, load, write
from study.sources import ROOT, sha


def unopened(folder):
    names = (
        "complete.json",
        "outcomes.jsonl.gz",
        "census.json",
        "census.jsonl.gz",
        "parts/confirm",
        "attempts/fit",
        "parts/fit",
        "attempts/census",
        "parts/census",
    )
    require(
        not any((folder / n).exists() for n in names)
        and not (folder.parent / "final").exists()
        and not any((folder / "costs").glob("*-confirm.*")),
        "assessment already started before all decisions were frozen",
    )


def bundle_id(folder):
    """Verify coverage and the fitted stopping rules without accessing any labels."""
    primary = sha((folder / "freeze.json").read_bytes())
    lock = option.binding(primary)
    lock["fitted"] = digest(json.loads((folder / "continuation-models.json").read_bytes()))
    continuation = (folder / "continuation.json").read_bytes()
    extra = json.loads(continuation)
    require(extra["identity"] == lock, "stopping source changed before assessment")
    archive = dict(load(folder, "continuation", extra["archive"], digest(lock)))
    require(
        len(archive) == 1514
        and digest(list(archive)) == json.loads((folder / "freeze.json").read_bytes())["keys"]
        and all(set(row) == set(option.TREATMENTS) for row in archive.values()),
        "missing stopping decisions",
    )
    challenges, _, _ = census.schedule(folder)
    return {
        "primary": primary,
        "continuation": sha(continuation),
        "challenges": challenges,
        "launcher": sha((ROOT / "study/gate.py").read_bytes()),
    }


def barrier(folder, *, create=False):
    path = folder / "barrier.json"
    if create and not path.exists():
        identity = bundle_id(folder)
        unopened(folder)
        write(path, encode({"sealed_ns": time.time_ns(), "identity": identity}))
    else:
        require(path.exists(), "run the complete search phase first")
        identity = bundle_id(folder)
    raw = path.read_bytes()
    seal = json.loads(raw)
    require(seal["identity"] == identity, "changed post-freeze decisions")
    attempts = list((folder / "costs").glob("*-confirm.*"))
    if any(
        (folder / n).exists()
        for n in ("complete.json", "parts/confirm", "attempts/fit", "parts/fit")
    ):
        require(any(p.suffix == ".start" for p in attempts), "missing assessment intent")
    for attempt in attempts:
        require(int(attempt.name.split("-")[0]) > seal["sealed_ns"], "earlier assessment attempt")
    print("all decisions frozen", sha(raw), flush=True)
    return sha(raw)


def finish_search():
    if (RUN / "barrier.json").exists():
        return barrier(RUN)
    unopened(RUN)
    if not (RUN / "continuation.json").exists():
        started = time.time_ns()
        write(
            RUN / "costs" / f"{started}-continuation.start",
            encode({"phase": "continuation", "started": started}),
        )
        _, times = meter(option.search)
        write(
            RUN / "costs" / f"{started}-continuation.json",
            encode({"phase": "continuation", **times}),
        )
        print("stopping policies", times, flush=True)
    census.schedule(RUN, commit=True)
    return barrier(RUN, create=True)


def primary():
    barrier(RUN)
    subprocess.run(
        [sys.executable, "-B", "-m", "study.experiment", "confirm"], check=True, cwd=ROOT
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("search", "primary", "verify"))
    phase = parser.parse_args().phase
    if phase == "verify":
        barrier(ROOT / "study/results")
    else:
        with exclusive(RUN):
            if phase == "search":
                finish_search()
            else:
                primary()
