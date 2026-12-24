"""Sequential search controls on the same sealed pool. Each sees twelve eight-unit prefixes."""

import argparse
import gzip
import itertools
import json
import math
from collections import defaultdict
from statistics import fmean

import numpy as np

from arx.common import digest, seed_of
from arx.exchange import descriptors
from arx.policy import population
from arx.population import verify_population
from arx.study import exclusive
from study.boundary_data import TASKS
from study.boundary_jobs import BILL, FULL, IDS, K, decisions, proxy_signals
from study.boundary_policy import fit, frame, simple
from study.boundary_report import summarize
from study.boundary_runs import LOCAL, PUBLIC, chain, read_phase
from study.check import require
from study.experiment import meter
from study.neural import BASE
from study.records import encode, write
from study.sources import ROOT, sha
from study.statistics import paired

METHODS = ("sample", "greedy", "tpe", "openevolve")
CLOSE = ("current", "learned")
GRID = tuple(itertools.product((2, 4), (0.25, 0.5), (0.25, 1.0)))
LIB = ROOT / "work/population"
DIRECTION = {"objective": {"direction": "max"}}
PREVIEW = 12
PRICE = 20


def groups(points, bins):
    return [tuple(min(bins - 1, int((v + 1) * bins / 2)) for v in row) for row in points]


def parzen(pool, values, points, tuning):
    """The categorical density ratio from arx.policy.tpe_score, using integer histograms."""
    bins, f, prior = tuning
    x = groups(points, bins)
    ranked = sorted(values, key=values.get, reverse=True)
    count = max(1, math.ceil(len(ranked) * f))
    good = [[prior] * bins for _ in points[0]]
    bad = [row.copy() for row in good]
    for p, i in enumerate(ranked):
        z = good if p < count else bad
        for k, v in enumerate(x[i]):
            z[k][v] += 1

    def score(i):
        return sum(math.log(good[k][v] / bad[k][v]) for k, v in enumerate(x[i]))

    return max(pool, key=score)


def visit(key, method, recipes, baseline, buy, tuning):
    """Only buy(i) can reveal a new score. Contenders have identical initial proposals."""
    values = {-1: baseline}
    inputs = [*recipes, BASE]
    points = descriptors(inputs)

    def row(i, index, parent=None):
        return {
            "id": f"s{index:03}",
            "score": values[i],
            "recipe": dict(zip("abcdef", inputs[i])),
            "parent": parent,
        }

    records = [row(-1, 0)]
    selected = []
    for j in range(PREVIEW):
        remaining = [i for i in IDS if i not in values]
        parent = None
        if j < 4 or method == "sample":
            choice = remaining[0]
        elif method == "tpe":
            choice = parzen(remaining, values, points, tuning)
        else:
            if method == "greedy":
                parent = max(records, key=lambda r: r["score"])["id"]
            elif method == "openevolve":
                parent, _ = population(records, DIRECTION, seed_of("openers", key, j), LIB)
            else:
                raise ValueError("unknown selection rule")
            center = ([-1] + selected)[int(parent[1:])]

            def distance(i):
                return sum(abs(a - b) for a, b in zip(points[i], points[center]))

            choice = min(remaining, key=distance)
        selected.append(choice)
        values[choice] = buy(choice)
        records.append(row(choice, j + 1, parent))
    return selected, [r["parent"] for r in records[1:]]


def select(key, case, method, tuning, model):
    a = case["screen"]
    touched = []

    def buy(i):
        require(i not in touched and len(touched) < PREVIEW, "invalid purchase")
        touched.append(i)
        return a["curves"][i][7]

    used, parents = visit(key, method, case["recipes"], a["base"][-1], buy, tuning)
    require(len(used) == PREVIEW and touched == used, "incorrect trajectories")
    rest = [i for i in IDS if i not in used]
    current = sorted(used, key=lambda i: (-a["curves"][i][7], i))
    result = dict(visited=used, parents=parents, current=current + rest)
    if model is not None:
        # All features are recomputed on the purchased subset.
        paid = {"curves": [a["curves"][i][:8] for i in used], "base": a["base"]}
        x = frame(paid, [case["recipes"][i] for i in used])
        probs = np.full((PREVIEW, 2 * (K + 1)), 1e-5)
        probs[:, model.classes_] += model.predict_proba(x)
        joint = probs.reshape(PREVIEW, 2, K + 1).sum(axis=1)
        prices = np.array([*range(1, K + 1), K])
        ratios = joint[:, -1] / (joint @ prices)
        result["learned"] = sorted(used, key=lambda i: (-ratios[used.index(i)], i)) + rest
    return result


def apply(order, truth):
    require(sorted(order) == IDS, "incorrect frozen pool")
    result = simple(order, lambda i, j: truth[i][j], credits=PRICE)
    require(
        len(result["jobs"]) <= PRICE and len(result["jobs"]) * 4 + result["unspent"] == 4 * PRICE,
        "unequal confirmation",
    )
    return result


def tune(bank):
    grid = []
    for opt in GRID:
        hits = 0
        for key, c in bank.items():
            rule = select(key, c, "tpe", opt, None)
            hits += len(apply(rule["current"], decisions(c))["confirmed"])
        grid.append(hits)
    return dict(tuning=list(GRID[grid.index(max(grid))]), hits=grid)


def search(stages):
    model, fit_cost = meter(lambda: fit(stages["history"]))
    search_grid, tuning = meter(lambda: tune(stages["history"]))
    proposals = {}
    costs = {}
    for key, case in stages["screen"].items():
        proposals[key] = {}
        costs[key] = {}
        for method in METHODS:
            proposals[key][method], costs[key][method] = meter(
                lambda key=key, case=case, method=method: select(
                    key, case, method, search_grid["tuning"], model
                )
            )
    return dict(grid=search_grid, proposals=proposals), dict(
        forest=fit_cost, tuning=tuning, selection=costs
    )


def result(case, exam, order, used):
    queue, elapsed = meter(lambda: apply(order, decisions(exam)))
    jobs = queue["jobs"]
    intervals = [
        a for a in case["screen"]["costs"] if a["i"] == -1 or (a["i"] in used and a["end"] <= 8)
    ]
    fits = exam["exam"][-1] + [exam["exam"][i][j] for i, j, _ in jobs]
    opening = sum(a["end"] - a["start"] for a in intervals)
    require(opening == 112 and opening + K * FULL + PRICE * FULL == BILL, "different work")
    timed = sum(t["wall_ns"] for t in intervals) + sum(
        t["fit_and_score_ns"] + t["reference_ns"] for t in fits
    )
    cpu = sum(t["cpu_ns"] for t in intervals) + sum(
        t["cpu_ns"] + t["reference_cpu_ns"] for t in fits
    )
    hits = queue["confirmed"]
    initial = BILL
    benefit = 0.0
    if hits:
        length = next(j + 1 for j, (i, k, _) in enumerate(jobs) if i == hits[0] and k == K - 1)
        initial = opening + (K + length) * FULL

        def value(i):
            return math.fsum(r["reference"] for r in exam["exam"][i])

        benefit = 1 - value(hits[0]) / value(-1)
    return (
        dict(
            hits=len(hits),
            any=int(bool(hits)),
            gain=benefit,
            restricted=initial,
            measured_s=timed / 1e9,
            cpu_s=cpu / 1e9,
            occupied=BILL - 24 * queue["unspent"],
        ),
        queue,
        elapsed,
    )


def compare(stages, proposals):
    data = defaultdict(list)
    paths = {}
    timings = {}
    for key, case in stages["screen"].items():
        exam = stages["exam"][key]
        paths[key], timings[key] = {}, {}
        results = {}
        for arm, policy in proposals[key].items():
            for end in CLOSE:
                label = arm + "-" + end
                results[label], paths[key][label], timings[key][label] = result(
                    case, exam, policy[end], policy["visited"]
                )
        data[key.rsplit("/", 1)[0]].append(results)
    labels = list(results)
    means = {
        n: {m: {f: fmean(x[m][f] for x in data[n]) for f in results[m]} for m in labels}
        for n in TASKS
    }
    controls = ("value", "deferred", "current", "ranked")
    counts = {n: {m: v["hits"] for m, v in r.items()} for n, r in means.items()}
    for n in TASKS:
        keys = [k for k in stages["screen"] if k.rsplit("/", 1)[0] == n]
        for ref in controls:

            def actual(key):
                a, b = stages["screen"][key], stages["exam"][key]
                return summarize(
                    a["plan"], proxy_signals(a), decisions(b), ref, b["receipts"][ref]
                )["hits"]

            counts[n][ref] = fmean(actual(key) for key in keys)
    contrasts = [(a, b) for a in controls for b in labels] + [
        (m + "-learned", m + "-current") for m in METHODS
    ]
    x = np.array([[counts[n][a] - counts[n][b] for a, b in contrasts] for n in TASKS])
    draws = np.random.default_rng(318117).integers(0, len(TASKS), size=(20000, len(TASKS)))
    return dict(
        overall={m: {f: fmean(means[t][m][f] for t in TASKS) for f in results[m]} for m in labels},
        comparisons={
            a + " vs " + b: v for (a, b), v in zip(contrasts, paired(x, draws, 0.95), strict=True)
        },
        tasks=means,
        traces=paths,
    ), timings


def binding(root):
    source = {
        n: sha((ROOT / n).read_bytes())
        for n in (
            "study/openers.py",
            "study/openers.md",
            "arx/population.py",
            "arx/policy.py",
            "arx/contract.py",
            "scripts/prepare.py",
        )
    }
    return dict(
        sources=source,
        screen=sha((root / "screen.json").read_bytes()),
        population=verify_population(LIB),
    )


def persist(path, data, cost, save):
    if save:
        raw = encode({"data": data, "times": cost})
        write(path, gzip.compress(raw, mtime=0))
    raw = path.read_bytes()
    old = json.loads(gzip.decompress(raw))
    require(digest(old["data"]) == digest(data), "changed population evidence")
    return sha(raw)


def run(root, action):
    source = binding(root)
    searching = action == "freeze"
    if searching and not (root / "choices.json.gz").exists():
        require(
            not (root / "attempts/exam").exists() and not (root / "exam.json").exists(),
            "cannot make new selections after assessment",
        )
    stages, _ = chain(root, "screen")
    (out, cost), host = meter(lambda: search(stages))
    require(binding(root) == source, "changed population policy")
    choices = persist(
        root / "choices.json.gz", dict(source=source, **out), dict(launch=host, **cost), searching
    )
    print("choices", choices, len(out["proposals"]), out["grid"], flush=True)
    if searching:
        return
    # Reconstruct and verify the proposal seal before exposing any outcomes.
    screen_meta = json.loads((root / "screen.json").read_bytes())
    _, stages["exam"], _ = read_phase(
        root, "exam", source["screen"], stages["screen"], screen_meta["environment"]
    )
    (stats, price), calc = meter(lambda: compare(stages, out["proposals"]))
    data = dict(choices=choices, measurements=sha((root / "exam.json").read_bytes()), **stats)
    seal = persist(
        root / "opponents.json.gz", data, dict(launch=calc, assessment=price), action == "score"
    )
    print("comparisons", seal, len(stats["comparisons"]), flush=True)
    print("means", {k: round(r["hits"], 4) for k, r in stats["overall"].items()})
    if action == "compare":
        original = json.loads(gzip.decompress((PUBLIC / "opponents.json.gz").read_bytes()))["data"]
        require(
            original["measurements"] != data["measurements"]
            and original["choices"] != data["choices"],
            "same timed run",
        )
        for field in ("traces", "comparisons"):
            require(digest(original[field]) == digest(data[field]), "new controller mismatch")
        print("same ordered comparisons and all funded outcomes")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "action", choices=("freeze", "score", "verify", "compare"), nargs="?", default="verify"
    )
    args = p.parse_args()
    if args.action == "verify":
        run(PUBLIC, args.action)
    else:
        with exclusive(LOCAL):
            run(LOCAL, args.action)
