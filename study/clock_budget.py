"""Retrospective LCBench deadline sensitivity. Never feeds a score back to search."""

import argparse
import json
import math
from collections import defaultdict
from statistics import fmean

import numpy as np

from study.check import assess, require
from study.records import RUN, encode, released, write
from study.sources import STUDY
from study.statistics import paired

FACTORS = (0.5, 1.0, 2.0)


def finish_times(arm, seconds):
    """Bill all screening first, then each nominee's remaining recorded runtime."""
    ledger = arm["ledger"]
    now = ledger["logged_search"]
    require(now > 0 and math.isfinite(now), "invalid screening bill")
    times = []
    for i, paid in zip(arm["selected"], ledger["prepaid"], strict=True):
        extra = seconds[i] - paid
        require(math.isfinite(extra) and 0 <= extra <= seconds[i], "invalid remaining runtime")
        now += extra
        times.append((i, now))
    return times


def by_deadline(sequence, hits, cap):
    done = [i for i, t in sequence if t <= cap]
    winners = [time for i, time in sequence if time <= cap and i in hits]
    return {
        "hits": len(winners),
        "any": int(bool(winners)),
        "complete": int(len(done) == len(sequence)),
        "finalists": len(done),
        "restricted_s": winners[0] if winners else cap,
        "restricted_fraction": winners[0] / cap if winners else 1.0,
        "allocated_s": cap,
    }


def analyze(folder):
    cases, outcomes = released(folder)
    refs = json.loads((folder / "historical.json").read_bytes())
    names = json.loads((STUDY / "comparisons.json").read_bytes())["panels"]["lc"]["arms"]
    # Scale by reference jobs only. No screen, nomination, or threshold is re-fit.
    times = {k: 375 / 50 * v["reference"] / 80 for k, v in refs.items() if v["stage"] == "final"}
    require(len(times) == 27 and min(times.values()) > 0, "invalid task prices")
    samples = defaultdict(lambda: defaultdict(list))
    for key, case in cases.items():
        if not key.startswith("lc/"):
            continue
        _, task, _ = key.split("/")
        y = outcomes[key]
        successes = assess(case, y)
        for name in names:
            arm = case["arms"][name]
            sequence = finish_times(arm, y["seconds"])
            for scale in FACTORS:
                point = by_deadline(sequence, successes, times[task] * scale)
                samples[task][scale, name].append(point)
    require(set(samples) == set(times), "missing task")

    def mean(rows):
        return {f: fmean(d[f] for d in rows) for f in rows[0]}

    means = {}
    tasks = sorted(samples)
    contrasts = []
    for scale in FACTORS:
        suite = {}
        for name in names:
            group = [samples[t][scale, name] for t in tasks]
            require(all(len(x) == 30 for x in group), "missing slate")
            suite[name] = mean([mean(x) for x in group])
            if name != "exchange":
                contrasts.append(
                    [
                        fmean(
                            a["hits"] - b["hits"]
                            for a, b in zip(
                                samples[t][scale, "exchange"], samples[t][scale, name], strict=True
                            )
                        )
                        for t in tasks
                    ]
                )
        means[str(scale)] = suite
    draws = np.random.default_rng(85071).integers(0, len(tasks), size=(20000, len(tasks)))
    bands = paired(np.asarray(contrasts).T, draws, 0.95)
    keys = ((str(s), p) for s in FACTORS for p in names if p != "exchange")
    for (scale, p), band in zip(keys, bands, strict=True):
        means[scale][p]["gap"] = band
    return {"deadlines": times, "profiles": means, "contrasts": len(bands)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true")
    args = parser.parse_args()
    folder = RUN if args.local else STUDY / "results"
    result = analyze(folder)
    path = folder / "deadlines.json"
    if args.local:
        write(path, encode(result))
    else:
        require(encode(result) == path.read_bytes(), "deadline analysis drift")
    print("Verified", result["contrasts"], "retrospective contrasts")
    for scale, rows in result["profiles"].items():
        print(
            scale,
            [
                (n, round(r["hits"], 3))
                for n, r in sorted(rows.items(), key=lambda x: -x[1]["hits"])[:5]
            ],
        )
