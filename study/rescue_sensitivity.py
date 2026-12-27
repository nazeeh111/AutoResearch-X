"""Post-hoc overlap and single-winner checks. Keep the registered panels intact."""

import argparse
import gzip
from collections import Counter
from statistics import fmean, median

import numpy as np

from arx.common import decode, read
from arx.sequential import SequentialAudit
from study.check import require
from study.records import encode, load, write
from study.rescue_study import PUBLIC, outcomes
from study.sequential_metrics import expected
from study.sources import STUDY

ALIASES = {"chess": "kr-vs-kp", "segmentation": "segment"}


def without_aliases():
    """Flag known name and dimension matches. This cannot exclude all corpus overlap."""
    tasks = read(STUDY / "rare_tasks.json")
    previous = read(STUDY / "tasks.json")["development_openml_task_and_rows"]
    matches = {
        n: t for n, v in tasks.items() for t, (_, size) in previous.items() if v["rows"] == size
    }
    require(matches == ALIASES, "review changed table crosswalk")
    data = read(PUBLIC / "rare/results.json")["report"]["by_task"]
    kept = sorted(data.keys() - matches.keys())
    require(len(kept) == 8, "wrong panel")
    d = np.array(
        [data[k]["sequential"]["target_units"] - data[k]["uniform"]["target_units"] for k in kept]
    )
    indexes = np.random.default_rng(470127).integers(0, len(d), size=(20000, len(d)))
    ci = np.quantile(d[indexes].mean(axis=1), [0.025, 0.975]).tolist()
    times = Counter()
    workers = decode(gzip.decompress((PUBLIC / "worker-repeat.json.gz").read_bytes()))
    for row in workers["rows"]:
        k = row["spec"]["key"].split("/")[0]
        if k not in matches:
            for arm in ("fifo", "sync-fifo"):
                times[k, arm] += row["arms"][arm]["timer"]["wall_ns"]
    ratios = [v / times[k, "sync-fifo"] for (k, a), v in times.items() if a == "fifo"]
    require(len(ratios) == 25, "missing timings")
    return dict(
        excluded=matches,
        retained=kept,
        delta=float(d.mean()),
        interval=ci,
        fewer=int((d < -1e-12).sum()),
        more=int((d > 1e-12).sum()),
        time_ratio=median(ratios),
        faster=sum(v < 1 for v in ratios),
    )


def singletons(folder):
    """Apply the 73-check design to every single-winner matrix, whatever its difficulty."""

    def read_stage(phase):
        m = read(folder / (phase + ".json"))
        return dict(load(folder, phase, m["archive"], m["context"]))

    short = read_stage("screen")
    long = read_stage("exam")
    require(short.keys() == long.keys(), "different rosters")
    design = SequentialAudit(20, 6, 1)
    records = {}
    for key, screen in short.items():
        order = screen["plan"]["orders"]["history"]
        truth = outcomes(long[key]["exam"])
        rows = [truth[i] for i in order]
        counts = [r.count(False) for r in rows]
        if counts.count(0) != 1:
            continue

        def detection(h, shuffle):
            hit = expected(rows, design.budget, h, shuffle)["any"]
            return min(1.0, hit)

        hit = detection(design.protected, True)
        require(hit >= 0.95 - 1e-12, "risk limit exceeded")
        records[key] = dict(
            rank=counts.index(0) + 1,
            failures=[counts.count(j) for j in range(7)],
            sequential=hit,
            uniform=detection(0, True),
            fixed=detection(design.protected, False),
            greedy=detection(len(rows), True),
            full=(design.budget // 6) / 20,
        )
    return dict(
        groups=records,
        mean={
            k: fmean(r[k] for r in records.values())
            for k in ("sequential", "uniform", "fixed", "greedy", "full")
        },
    )


def calculate():
    return dict(
        exploratory=True,
        sensitivity=without_aliases(),
        first=singletons(PUBLIC),
        second=singletons(PUBLIC / "rare"),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    data = calculate()
    out = PUBLIC / "sensitivity.json"
    if args.save:
        write(out, encode(data))
    require(data == read(out), "changed sensitivity analysis")
    print("Post hoc exclusions", data["sensitivity"])
    for name in ("first", "second"):
        print(name, "single-winner groups", len(data[name]["groups"]), data[name]["mean"])
