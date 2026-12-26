"""New fixed-pool audit study. No test labels are parsed in the screen stage."""

import argparse
import csv
import gzip
import io
import json
import math
import re
import time
from functools import lru_cache
from pathlib import Path
from random import Random
from statistics import fmean

import numpy as np

from arx.common import digest, read
from arx.rescue import RescueDesign, _assess
from arx.study import exclusive
from study.boundary_data import _array, _partition, network
from study.boundary_jobs import checked
from study.boundary_policy import frame
from study.check import require
from study.experiment import env, meter
from study.neural import BASE, native, proposals, seed
from study.records import bundle, encode, load, write
from study.rescue_metrics import BUDGET, HORIZON, MISSES, OPENING, SLOTS, K, N, measure
from study.sources import ROOT, STUDY, fetch, git, path, sha, verified
from study.statistics import paired

PUBLIC = STUDY / "results/rescue"
LOCAL = ROOT / "work/v3/rescue"
TASKS = read(STUDY / "rescue_tasks.json")
KEYS = [f"{n}/{i}" for n in sorted(TASKS) for i in range(8)]
BANK = STUDY / "results/boundary"
DESIGN = RescueDesign(N, SLOTS, MISSES)
PRICES = {"screen": OPENING + 24 * 24, "exam": (24 + 1) * K * HORIZON}
SOURCES = (
    "arx/common.py",
    "arx/study.py",
    "arx/exchange.py",
    "arx/rescue.py",
    "study/rescue_study.py",
    "study/rescue_metrics.py",
    "study/rescue_tasks.json",
    "study/rescue_protocol.md",
    "study/neural.py",
    "study/mlp.cpp",
    "study/boundary_data.py",
    "study/boundary_jobs.py",
    "study/boundary_policy.py",
    "study/check.py",
    "study/statistics.py",
    "study/records.py",
    "study/experiment.py",
    "study/sources.py",
    "requirements-exchange.txt",
)


def identity():
    return {
        "sources": {n: sha((ROOT / n).read_bytes()) for n in SOURCES},
        "prior": {
            n: sha((BANK / n).read_bytes())
            for n in ("screen.json", "exam.json", "screen.jsonl.gz", "exam.jsonl.gz")
        },
    }


def outcomes(rows):
    """A greater than 1% loss reduction on every pair. No partial positive votes."""
    require(len(rows) == 25 and all(len(row) == K for row in rows), "incomplete assessment")

    def wins(field):
        return [
            [r[field] > 0.99 * b[field] for r, b in zip(row, rows[-1], strict=True)]
            for row in rows[:-1]
        ]

    result = wins("reference")
    require(result == wins("score"), "independent verdict disagrees")
    return result


def model():
    """Fit once from completed earlier tasks, restricted to their 20 cheap rejects."""
    from sklearn.ensemble import ExtraTreesRegressor

    def previous(phase):
        seal = read(BANK / (phase + ".json"))
        return dict(load(BANK, phase, seal["archive"], seal["context"]))

    screen, exam = previous("screen"), previous("exam")
    require(len(screen) == 120 and screen.keys() == exam.keys(), "incomplete prior")
    x, y = [], []
    for key in sorted(screen):
        require(key.split("/")[0] not in TASKS, "history overlap")
        row = screen[key]
        features = frame(row["screen"], row["recipes"])
        winner = outcomes(exam[key]["exam"])
        for i in discarded(row["screen"]):
            x.append(features[i])
            y.append(int(all(winner[i])))
    return ExtraTreesRegressor(
        n_estimators=96, min_samples_leaf=8, max_features=0.7, n_jobs=1, random_state=87411
    ).fit(x, y)


@lru_cache(maxsize=1)
def inputs(name, exam):
    """Group repeated features and learn scaling on training inputs only."""
    spec = TASKS[name]
    raw = verified("penn", path(name))
    require(sha(raw) == spec["sha256"], "wrong dataset bytes")
    reader = csv.reader(io.StringIO(gzip.decompress(raw).decode()), delimiter="\t")
    header = next(reader)
    rows = list(reader)
    require(
        header == spec["header"]
        and len(rows) == spec["rows"]
        and all(len(row) == len(header) for row in rows),
        "changed dataset schema",
    )
    keep = [j for j, k in enumerate(header) if k != "target" and k not in spec["drop"]]
    x = _array([[r[j] for j in keep] for r in rows])
    g = _partition(x, "rescue/" + name, (0.60, 0.75, 0.875))
    use = np.flatnonzero(g < (4 if exam else 2))
    y = np.array([float(rows[i][header.index("target")]) for i in use])
    x, g = x[use], g[use]
    labels = np.unique(y[g == 0])
    require(len(labels) == spec["classes"] and np.isin(y, labels).all(), "unseen class")
    parts = [set(r.tobytes() for r in x[g == j]) for j in range(4 if exam else 2)]
    require(all(parts) and len(set.union(*parts)) == sum(map(len, parts)), "feature overlap")
    data = x, np.searchsorted(labels, y).astype("<i4"), g
    networks = (
        [network(data, j, HORIZON) for j in (2, 3)]
        if exam
        else [network(data, 1, h) for h in (HORIZON, 24)]
    )
    return np.bincount(g).tolist(), networks


def settings(key):
    name, index = key.split("/")
    recipes = [list(r) for r in proposals("rescue/" + name, int(index))[:24]]
    seeds = [seed("rescue", key, i) for i in range(K + 2)]
    require(len(set(seeds)) == len(seeds), "reused seed")
    require(len({BASE, *map(tuple, recipes)}) == 25, "duplicate recipe")
    return recipes, seeds


def discarded(screen):
    return sorted(range(24), key=lambda i: (-screen["curves"][i][7], i))[4:]


def priority(screen, recipes, forest):
    ids = discarded(screen)
    # Only retest may read the 24-unit signal.
    features = frame({"curves": screen["curves"], "base": screen["base"]}, recipes)
    scores = forest.predict([features[i] for i in ids])
    p = dict(zip(ids, scores.tolist(), strict=True))
    c = screen["curves"]
    orders = {
        "history": sorted(ids, key=lambda i: (-p[i], i)),
        "current": ids,
        "slope": sorted(ids, key=lambda i: (c[i][2] - c[i][7], i)),
        "retest": sorted(ids, key=lambda i: (-screen["retest"][i]["reference"], i)),
    }
    return {"orders": orders, "forecast": [p[i] for i in ids]}


def generate(key, phase, forest):
    name = key.split("/")[0]
    recipes, seeds = settings(key)
    sizes, (a, b) = inputs(name, phase == "exam")
    if phase == "exam":
        trials = [
            [(a, b)[j % 2].confirm(r, s)[0] for j, s in enumerate(seeds[2:])]
            for r in [*recipes, BASE]
        ]
        return {"sizes": sizes, "exam": trials}

    def curve(recipe, split=False):
        state = a.initial()
        values = []
        start = 0
        for end in [4, 8] if split else [8]:
            values += a.advance(recipe, seeds[0], state, start, end)
            timings["training_ns"] += a.fit_ns
            timings["evaluation_ns"] += a.eval_ns
            start = end
        return values, sha(state.tobytes())

    timings = {"training_ns": 0, "evaluation_ns": 0}
    baseline = curve(BASE)
    require(baseline == curve(BASE, split=True), "baseline checkpoint mismatch")
    runs = [curve(r) for r in recipes]
    screen = {
        "base": baseline[0],
        "baseline": baseline[1],
        "curves": [r[0] for r in runs],
        "states": [r[1] for r in runs],
        "timing": timings,
        "retest": [b.confirm(r, seeds[1])[0] for r in recipes],
    }
    choice, price = meter(lambda: priority(screen, recipes, forest))
    # The draw is for a single concrete trace only. Estimates integrate over all samples.
    sample = DESIGN.draw(Random(seed("audit trace", key)).randrange)
    return dict(
        sizes=sizes,
        recipes=recipes,
        seeds=seeds,
        screen=screen,
        plan=choice,
        planning=price,
        sample=sample,
    )


def timings(row):
    keys = {"cpu_ns", "wall_ns", "rss_high_water", "subprocess_cpu_ns"}
    require(
        row.keys() == keys and all(type(v) is int and v >= 0 for v in row.values()), "bad meter"
    )


def validate(key, r, phase, forest, screen):
    timings(r["meter"])
    sizes = r["sizes"]
    require(
        len(sizes) == (2 if phase == "screen" else 4)
        and all(type(n) is int and n > 0 for n in sizes)
        and (phase == "screen" or sum(sizes) == TASKS[key.split("/")[0]]["rows"]),
        "changed splits",
    )

    recipes, seeds = settings(key)
    if phase == "screen":
        require(r["seeds"] == seeds and r["recipes"] == recipes, "changed candidates")
        a = r["screen"]
        require(len(a["curves"]) == len(a["states"]) == len(a["retest"]) == 24, "lost trial")
        timings(r["planning"])
        require(
            all(
                len(c) == 8 and all(math.isfinite(v) and v <= 0 for v in c)
                for c in [a["base"], *a["curves"]]
            )
            and all(re.fullmatch("[0-9a-f]{64}", s) for s in [a["baseline"], *a["states"]]),
            "bad prefix",
        )
        require(
            a["timing"].keys() == {"training_ns", "evaluation_ns"}
            and all(type(v) is int and v >= 0 for v in a["timing"].values()),
            "bad training meter",
        )
        for v in a["retest"]:
            checked(v, seeds[1])
        require(priority(a, recipes, forest) == r["plan"], "priority changed")
        require(
            r["sample"] == DESIGN.draw(Random(seed("audit trace", key)).randrange),
            "audit draw changed",
        )
    else:
        require(r["sizes"][:2] == screen[key]["sizes"], "split mismatch")
        for row in r["exam"]:
            for v, s in zip(row, seeds[2:], strict=True):
                checked(v, s)
        outcomes(r["exam"])


def run_phase(folder, phase, anchor, forest, screen, environment, fit):
    """Write before work, resume at slate boundaries and charge interrupted slates in full."""
    manifest = folder / (phase + ".json")
    if not manifest.exists():
        directory = folder / "parts" / phase
        intent = folder / "attempts" / phase
        write(folder / (phase + ".start"), encode([environment, anchor]))
        if phase == "screen":
            require(not (folder / "exam.start").exists(), "cannot refreeze after assessment")

        def prepare():
            root = fetch("penn")
            missing = [path(n) for n in TASKS if not (root / path(n)).is_file()]
            if missing:
                git("penn", "checkout", "-q", "HEAD", "--", *missing)
            native()

        _, setup = meter(prepare)

        def compute():
            rows = []
            for i, key in enumerate(KEYS):
                file = directory / (key + ".gz")
                if not file.exists():
                    token = str(time.time_ns())
                    write(intent / token, encode([anchor, key, PRICES[phase]]))
                    r, timing = meter(lambda: generate(key, phase, forest))
                    data = dict(**r, meter=timing, attempt=token)
                    record = dict(key=key, context=anchor, data=data, sha=digest(data))
                    validate(key, data, phase, forest, screen)
                    write(file, gzip.compress(encode(record), mtime=0))
                record = json.loads(gzip.decompress(file.read_bytes()))
                require(
                    record["key"] == key
                    and record["context"] == anchor
                    and record["sha"] == digest(record["data"]),
                    "broken checkpoint",
                )
                rows.append(record)
                if (i + 1) % 8 == 0:
                    print(phase, i + 1, key, flush=True)
            return bundle(folder, phase, rows)

        archive, elapsed = meter(compute)
        attempts = {f.name: read(f) for f in intent.iterdir() if not f.name.startswith(".")}
        write(
            manifest,
            encode(
                dict(
                    context=anchor,
                    archive=archive,
                    environment=environment,
                    attempts=attempts,
                    setup=setup,
                    fit=fit,
                    elapsed=elapsed,
                )
            ),
        )


def replay(folder, phase, anchor, forest, screen):
    meta = read(folder / (phase + ".json"))
    require(meta["context"] == anchor, "unrecognized stage")
    for field in ("fit", "elapsed", "setup"):
        timings(meta[field])
    directory = folder / "attempts" / phase
    if directory.exists():
        actual = {f.name: read(f) for f in directory.iterdir() if not f.name.startswith(".")}
        require(actual == meta["attempts"], "changed local charges")
    data = dict(load(folder, phase, meta["archive"], anchor))
    require(list(data) == KEYS, "missing slate")
    receipts = meta["attempts"].copy()
    for key, r in data.items():
        validate(key, r, phase, forest, screen)
        require(receipts.pop(r["attempt"], None) == [anchor, key, PRICES[phase]], "unpaid work")
    require(
        all(v[0] == anchor and v[1] in KEYS and v[2] == PRICES[phase] for v in receipts.values()),
        "invalid retry",
    )
    print(phase, "verified", len(data), "retries", len(receipts), meta["archive"], flush=True)
    return data, meta


def projections(r):
    return {
        k: v
        for k, v in r.items()
        if k not in ("planning", "meter", "attempt", "timing") and not k.endswith("_ns")
    }


def fingerprint(rows):
    def science(item):
        if isinstance(item, dict):
            return {k: science(v) for k, v in projections(item).items()}
        if isinstance(item, list):
            return [science(x) for x in item]
        return item

    return digest(science(rows))


def trace(search, exam):
    truth = outcomes(exam["exam"])
    order = search["plan"]["orders"]["history"]
    jobs = []

    def passed(i, j):
        r = truth[order[i]][j]
        jobs.append([order[i], j, r])
        return r

    result = _assess(DESIGN, search["sample"], K, passed)
    return {
        **result,
        "jobs": jobs,
        "trial_ids": [order[i] for i in result["qualified"]],
        "sampled_ids": [order[i] for i in search["sample"]],
    }


def summary(screen, exam):
    counts = {
        "qualified": 0,
        "missed": 0,
        "lost_transfer": 0,
        "worse_on_transfer_mean": 0,
        "ordinary": 0,
        "reversed": 0,
        "pairs": 0,
        "slates_with_five_missed": 0,
    }
    records, traces = {}, {}
    for key, r in screen.items():
        truth = outcomes(exam[key]["exam"])
        order = r["plan"]["orders"]
        rejects = order["current"]
        scores = [fmean(x["reference"] for x in row) for row in exam[key]["exam"][:-1]]
        early = [c[7] for c in r["screen"]["curves"]]
        for i in range(24):
            for j in range(i):
                delta = (early[i] - early[j]) * (scores[i] - scores[j])
                counts["pairs"] += int(delta != 0)
                counts["reversed"] += int(delta < 0)
        ordinary = sum(all(t[::2]) for t in truth)
        good = sum(map(all, truth))
        missed = sum(all(truth[i]) for i in rejects)
        counts["qualified"] += good
        counts["ordinary"] += ordinary
        counts["lost_transfer"] += ordinary - good

        # Failing a margin is weaker evidence than actual harm.
        def transfer(row):
            return fmean(x["reference"] for x in row[1::2])

        anchor = transfer(exam[key]["exam"][-1])
        counts["worse_on_transfer_mean"] += sum(
            all(t[::2]) and transfer(row) < anchor
            for t, row in zip(truth, exam[key]["exam"][:-1], strict=True)
        )
        counts["missed"] += missed
        counts["slates_with_five_missed"] += int(missed >= MISSES)
        records[key] = measure(order, truth)
        traces[key] = trace(r, exam[key])
    methods = list(next(iter(records.values())))
    tasks = {}
    for name in TASKS:
        rows = [v for k, v in records.items() if k.split("/")[0] == name]
        tasks[name] = {m: {k: fmean(r[m][k] for r in rows) for k in rows[0][m]} for m in methods}
    metrics = next(iter(tasks.values()))
    overall = {m: {k: fmean(r[m][k] for r in tasks.values()) for k in metrics[m]} for m in methods}
    rng = np.random.default_rng(180261)
    draws = rng.integers(0, len(TASKS), size=(20000, len(TASKS)))

    def contrast(field, controls):
        y = np.array([[r["ranked"][field] - r[m][field] for m in controls] for r in tasks.values()])
        return dict(zip(controls, paired(y, draws, 0.95), strict=True))

    # One primary contrast, all 10 other rankings in each secondary family.
    comparisons = {k: contrast(k, methods[1:]) for k in overall["ranked"]}
    return dict(
        budget=BUDGET,
        counts=counts,
        overall=overall,
        by_task=tasks,
        traces=traces,
        primary=contrast("sample", ["uniform"])["uniform"],
        comparisons=comparisons,
        fingerprints={"screen": fingerprint(screen), "exam": fingerprint(exam)},
    )


def assess(folder, phase):
    anchor = identity()
    training = phase in ("screen", "exam")
    environment = env() if training else None
    forest, fit = meter(model)
    screen = None
    for name in ("screen", "exam"):
        if name == phase:
            require(
                identity() == (anchor if name == "screen" else anchor["source"]), "source drift"
            )
            run_phase(folder, name, digest(anchor), forest, screen, environment, fit)
        data, meta = replay(folder, name, digest(anchor), forest, screen)
        if training:
            require(meta["environment"] == environment, "changed execution environment")
        if name == "screen":
            screen = data
            if phase == "screen":
                require(identity() == anchor, "source changed during search")
                return
            anchor = {"freeze": digest(meta), "source": anchor}
    require(identity() == anchor["source"], "source changed during the study")
    report, compute = meter(lambda: summary(screen, data))
    require(
        meta["environment"] == read(folder / "screen.json")["environment"], "unmatched platforms"
    )
    result = folder / "analysis.json"
    if phase == "exam" and not result.exists():
        write(
            result,
            encode(dict(report=report, model=meta["fit"], analysis=compute, exam=digest(meta))),
        )
    record = read(result)
    timings(record["model"])
    timings(record["analysis"])
    require(record["model"] == meta["fit"], "changed assessment fit")
    require(record["exam"] == digest(meta) and record["report"] == report, "analysis changed")
    if phase == "compare":
        require(
            all(
                (folder / f).read_bytes() != (PUBLIC / f).read_bytes()
                for f in ("screen.jsonl.gz", "exam.jsonl.gz")
            ),
            "same timed archives",
        )
        require(read(PUBLIC / "analysis.json")["report"] == report, "reproduction differs")
        print("All frozen priorities, trials, state hashes and conclusions matched.")
    print("outcomes", report["counts"])
    print("ranked minus uniform", report["primary"])
    for m, r in report["overall"].items():
        print(m, {k: round(v, 5) for k, v in r.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "phase", choices=("screen", "exam", "verify", "compare"), nargs="?", default="verify"
    )
    parser.add_argument("--work", type=Path, default=LOCAL)
    args = parser.parse_args()
    if args.phase == "verify":
        assess(PUBLIC, "verify")
    elif args.phase == "compare":
        assess(PUBLIC, "verify")
        assess(args.work, "compare")
    else:
        require(
            not args.work.resolve().is_relative_to((STUDY / "results").resolve()),
            "choose a private work folder",
        )
        with exclusive(args.work):
            assess(args.work, args.phase)
