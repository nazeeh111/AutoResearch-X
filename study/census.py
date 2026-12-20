"""Freeze random challenges, then audit every prospective recipe in a fresh pass."""

import argparse
import json
import math
import random
from collections import defaultdict
from statistics import fmean

import numpy as np

from arx.challenge import audit_weights, missed_fraction
from arx.exchange import digest
from arx.study import exclusive
from study.check import require, victories
from study.experiment import env, meter
from study.misses import population
from study.neural import proposals, seed
from study.records import (
    RUN,
    bundle,
    checkpoint,
    encode,
    frozen,
    interruptions,
    load,
    released,
    write,
)
from study.sources import ROOT, STUDY, sha
from study.statistics import paired
from study.workloads import confirm, gate, live_networks

LOCK = ("arx/challenge.py", "study/census.py", "study/census.md", "study/misses.py")
METHODS = ("keep", "uniform", "entropy", "constrained")


def entropy(scores):
    """Highest inverse temperature feasible under the same risk bound."""
    first, *others = scores
    n = len(others)
    if min(scores) == max(scores):
        return (1 / len(scores),) * len(scores)
    if min(others) == max(others):
        return audit_weights(first, others)
    span = max(scores) - min(scores)
    gaps = [(max(scores) - p) / span for p in scores]

    def trial(t):
        v = [math.exp(-t * x) for x in gaps]
        s = math.fsum(v)
        feasible = all(v[1:]) and s * math.fsum(1 / u for u in v[1:]) <= 2 * n * n
        return tuple(u / s for u in v) if feasible else None

    lo, hi = 0.0, 1.0
    while trial(hi):
        hi *= 2
    for _ in range(60):
        mid = (lo + hi) / 2
        if trial(mid):
            lo = mid
        else:
            hi = mid
    return trial(lo)


def plan(key, arm):
    elected = arm["selected"]
    p = {j: score for e in arm["events"] for j, score in zip(e["ranked"], e["p"], strict=True)}
    reject = sorted(set(p) - set(elected))
    require(len(p) == 48 and len(reject) == 48 - len(elected), "incomplete probabilities")
    order = [elected[-1], *reject]
    forecast = [p[i] for i in order]
    n = len(reject)
    weights = {
        "keep": (1.0,) + (0.0,) * n,
        "uniform": (0.5,) + (0.5 / n,) * n,
        "entropy": entropy(forecast),
        "constrained": audit_weights(forecast[0], forecast[1:]),
    }
    u = random.Random("arx/challenge/1/" + key).random()
    index = {}
    for method, w in weights.items():
        if method != "keep":
            require(math.fsum(1 / z for z in w[1:]) <= 2 * n * n + 1e-7, "excess risk")
        index[method] = next(j for j in range(n + 1) if math.fsum(w[: j + 1]) > u)
    return {
        "core": elected[:-1],
        "order": order,
        "forecast": forecast,
        "weights": weights,
        "uniform_draw": u,
        "index": index,
    }


def schedule(folder, *, commit=False):
    seal, cases = frozen(folder, STUDY / "models")
    lock = {"primary": seal, "sources": {k: sha((ROOT / k).read_bytes()) for k in LOCK}}
    tasks = {k: c for k, c in cases.items() if k.startswith("fresh/")}
    decisions, cost = meter(lambda: {k: plan(k, c["arms"]["exchange"]) for k, c in tasks.items()})
    path = folder / "challenges.json"
    obj = {"lock": lock, "decisions": decisions}
    if commit and not path.exists():
        from study.gate import unopened

        unopened(folder)
        write(path, encode({**obj, "cost": cost}))
    raw = path.read_bytes()
    data = json.loads(raw)
    # Preserve the exact committed weights for scoring. Other libm builds
    # may differ by a few ulps in the entropy-control calculation.
    original = data["decisions"]
    require(lock == data["lock"] and decisions.keys() == original.keys(), "challenge roster")
    for k, row in decisions.items():
        saved = original[k]
        require(row == {**saved, "weights": row["weights"]}, "changed challenge draw")
        require(row["weights"].keys() == saved["weights"].keys(), "changed control")
        for method, w in row["weights"].items():
            require(
                all(abs(a - b) < 1e-12 for a, b in zip(w, saved["weights"][method], strict=True)),
                "changed probabilities",
            )
    print("challenge freeze", sha(raw), len(tasks), flush=True)
    return sha(raw), tasks, {k: original[k] for k in tasks}


def replicate():
    context, tasks, _ = schedule(RUN)
    require(
        env() == json.loads((RUN / "freeze.json").read_bytes())["environment"], "runtime changed"
    )
    rows, previous = [], None
    for key, task in tasks.items():
        _, name, s = key.split("/")
        block = int(s)
        if name != previous:
            nets = live_networks(name)
            previous = name
        require(digest(task["live"]["recipes"]) == digest(proposals(name, block)), "wrong recipes")
        rows.append(
            checkpoint(
                "census", key, context, lambda: confirm(nets, name, block, range(48)), units=11760
            )
        )
        if len(rows) % 4 == 0:
            print("census", len(rows), name, flush=True)
    return {
        "context": context,
        "archive": bundle(RUN, "census", rows),
        "incomplete": [x for x in interruptions() if x["phase"] == "census"],
    }


def verified(folder):
    context, tasks, designs = schedule(folder)
    index = json.loads((folder / "census.json").read_bytes())
    require(index["context"] == context, "wrong challenge binding")
    rows = dict(load(folder, "census", index["archive"], context))
    require(list(tasks) == list(rows), "census roster")
    _, original = released(folder)
    matched = 0
    for key, y in rows.items():
        _, name, s = key.split("/")
        fits = y["fits"]
        require(set(fits) == {str(j) for j in range(-1, 48)}, "missing full run")
        require(
            y["horizon"] == 48 and y["test_rows"] == original[key]["test_rows"],
            "wrong horizon or evaluation population",
        )
        require(
            [r["seed"] for r in fits["-1"]] == [seed("confirm", name, int(s), j) for j in range(5)],
            "wrong seeds",
        )
        require([j for j in range(48) if gate(fits, j)] == y["passed"], "changed hit")
        require(
            [j for j in range(48) if victories(fits, j)[0]] == y["passed"],
            "independent evaluator changed a census outcome",
        )
        require(
            all(len(r["state"]) == 64 for rows0 in fits.values() for r in rows0),
            "missing state hash",
        )
        require(
            set(original[key]["passed"])
            == set(y["passed"]).intersection(original[key]["nominees"]),
            "promotion changed",
        )
        for i, old in original[key]["fits"].items():
            for a, b in zip(old, fits[i], strict=True):
                require(
                    all(a[k] == b[k] for k in ("setting", "seed", "state", "score", "reference")),
                    f"changed paired run {key}/{i}",
                )
                matched += 1
    print(matched, "common job hashes and scores exact", flush=True)
    return tasks, designs, rows


def payoffs(design, passed):
    order = design["order"]
    flags = [i in passed for i in order]
    common = len(set(design["core"]) & passed)
    truth = fmean(flags[1:])
    result = {}
    for name, w in design["weights"].items():
        j = design["index"][name]
        r = {
            "expected": common + math.sumprod(flags, w),
            "realized": common + flags[j],
            "forecast_last": math.sumprod(design["forecast"], w),
            "reject_fraction": truth,
            "rescued": math.sumprod(flags[1:], w[1:]),
            "displaced": flags[0] * (1 - w[0]),
            "audit_chance": 1 - w[0],
        }
        if name != "keep":
            second = math.fsum(1 / z for z in w[1:]) / (4 * (len(flags) - 1) ** 2)
            r.update(estimate=missed_fraction(w, j, flags[j]), variance=second - (truth - 0.5) ** 2)
        result[name] = r
    return result


def summarize(designs, rows):
    groups = defaultdict(list)
    for key, design in designs.items():
        groups[key.split("/")[1]].append(payoffs(design, set(rows[key]["passed"])))
    require(len(groups) == 25 and all(len(g) == 4 for g in groups.values()), "wrong task count")
    means, matrix = {}, []
    for name in METHODS:
        means[name] = {
            k: fmean(fmean(r[name][k] for r in g) for g in groups.values())
            for k in next(iter(groups.values()))[0][name]
        }
    for _, g in sorted(groups.items()):
        matrix.append(
            [
                fmean(r["constrained"]["expected"] - r[n]["expected"] for r in g)
                for n in METHODS[:-1]
            ]
        )
    draws = np.random.default_rng(68001).integers(0, len(matrix), size=(20000, len(matrix)))
    bands = paired(np.array(matrix), draws, 0.95)
    return {"means": means, "versus": dict(zip(METHODS[:-1], bands, strict=True))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("confirm", "verify"))
    phase = parser.parse_args().phase
    folder = RUN if phase == "confirm" else STUDY / "results"
    if phase == "confirm":
        with exclusive(RUN):
            from study.gate import barrier

            barrier(RUN)
            require((RUN / "complete.json").is_file(), "finish the primary comparison first")
            path = RUN / "census.json"
            if not path.exists():
                index, cost = meter(replicate)
                write(path, encode({**index, "cost": cost}))
    cases, plans, reports = verified(folder)
    scores = {**summarize(plans, reports), "census": population(cases, reports)}
    if phase == "confirm":
        write(RUN / "census-results.json", encode(scores))
    else:
        require(
            scores == json.loads((folder / "census-results.json").read_text()),
            "aggregate drift",
        )
    print(json.dumps(scores, indent=2))
