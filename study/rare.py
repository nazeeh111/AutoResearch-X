"""Single-winner follow-up. The previous prospective census now serves as history."""

import argparse
import csv
import gzip
import io
import json
import time
from functools import lru_cache
from pathlib import Path

import numpy as np

from arx.common import digest, read
from arx.study import exclusive
from study.boundary_data import _array, _partition, network
from study.boundary_jobs import checked
from study.boundary_policy import frame
from study.check import require
from study.experiment import env, meter
from study.neural import BASE, native, proposals, seed
from study.rare_metrics import H, K, summarize
from study.records import bundle, encode, load, write
from study.rescue_study import PUBLIC, discarded, fingerprint, identity, outcomes, timings
from study.sources import ROOT, STUDY, fetch, git, path, sha, verified

SPEC = read(STUDY / "rare_tasks.json")
KEYS = [f"{n}/{j}" for n in sorted(SPEC) for j in range(8)]
LOCAL = ROOT / "work/v3/rare"
ARCHIVE = PUBLIC / "rare"
PHASES = {"screen": 26 * 8, "exam": 25 * K * H}
SOURCE = (
    "study/rare.py",
    "study/rare_metrics.py",
    "study/rare.md",
    "study/rare_tasks.json",
    "study/sequential_metrics.py",
    "arx/sequential.py",
)


def anchor():
    prior = {
        f: sha((PUBLIC / f).read_bytes()) for p in PHASES for f in (p + ".json", p + ".jsonl.gz")
    }
    return digest([identity(), prior, {f: sha((ROOT / f).read_bytes()) for f in SOURCE}])


def fit():
    from sklearn.ensemble import ExtraTreesRegressor

    def history(name):
        seal = read(PUBLIC / (name + ".json"))
        return dict(load(PUBLIC, name, seal["archive"], seal["context"]))

    short, long = history("screen"), history("exam")
    require(short.keys() == long.keys() and len(short) == 136, "history differs")
    x, y = [], []
    for key in sorted(short):
        require(key.split("/")[0] not in SPEC, "overlapping workloads")
        case = short[key]
        features = frame(case["screen"], case["recipes"])
        passed = outcomes(long[key]["exam"])
        for i in discarded(case["screen"]):
            x.append(features[i])
            y.append(int(all(passed[i])))
    return ExtraTreesRegressor(
        n_estimators=96, min_samples_leaf=8, max_features=0.7, n_jobs=1, random_state=87411
    ).fit(x, y)


@lru_cache(maxsize=1)
def data(name, final):
    spec = SPEC[name]
    raw = verified("penn", path(name))
    require(sha(raw) == spec["sha256"] and not spec["drop"], "unrecognized table")
    reader = csv.reader(io.StringIO(gzip.decompress(raw).decode()), delimiter="\t")
    fields = next(reader)
    rows = list(reader)
    require(
        fields == spec["header"]
        and fields[-1] == "target"
        and len(rows) == spec["rows"]
        and all(len(r) == len(fields) for r in rows),
        "wrong schema",
    )
    x = _array([r[:-1] for r in rows])
    g = _partition(x, "insurance/" + name, (0.60, 0.75, 0.875))
    take = np.flatnonzero(g < (4 if final else 2))
    y = np.array([float(rows[i][-1]) for i in take])
    x, g = x[take], g[take]
    labels = np.unique(y[g == 0])
    require(len(labels) == spec["classes"] and np.isin(y, labels).all(), "class mismatch")
    parts = [set(r.tobytes() for r in x[g == j]) for j in range(4 if final else 2)]
    require(all(parts) and len(set.union(*parts)) == sum(map(len, parts)), "split leakage")
    source = x, np.searchsorted(labels, y).astype("<i4"), g
    return np.bincount(g).tolist(), [network(source, j, H) for j in ((2, 3) if final else (1,))]


def settings(key):
    name, number = key.split("/")
    recipes = [list(r) for r in proposals("insurance/" + name, int(number))[:24]]
    seeds = [seed("insurance", key, i) for i in range(1 + K)]
    require(len(set(seeds)) == len(seeds) and len({BASE, *map(tuple, recipes)}) == 25, "duplicate")
    return recipes, seeds


def rank(screen, recipes, forest):
    ids = discarded(screen)
    x = frame(screen, recipes)
    p = forest.predict([x[i] for i in ids]).tolist()
    score = dict(zip(ids, p, strict=True))
    history = sorted(ids, key=lambda i: (-score[i], i))
    curves = screen["curves"]
    return dict(
        forecast=p,
        orders=dict(
            history=history,
            current=ids,
            reverse=history[::-1],
            slope=sorted(ids, key=lambda i: (curves[i][2] - curves[i][7], i)),
        ),
    )


def generate(key, final, forest):
    recipes, seeds = settings(key)
    sizes, nets = data(key.split("/")[0], final)
    if final:
        exam = [
            [nets[j % 2].confirm(r, s)[0] for j, s in enumerate(seeds[1:])]
            for r in [*recipes, BASE]
        ]
        return dict(sizes=sizes, exam=exam)

    net = nets[0]
    cost = {"training_ns": 0, "evaluation_ns": 0}

    def trial(recipe, ends=(8,)):
        state = net.initial()
        values = []
        start = 0
        for end in ends:
            values += net.advance(recipe, seeds[0], state, start, end)
            cost["training_ns"] += net.fit_ns
            cost["evaluation_ns"] += net.eval_ns
            start = end
        return values, sha(state.tobytes())

    baseline = trial(BASE)
    require(baseline == trial(BASE, (4, 8)), "checkpoint mismatch")
    curves, states = zip(*(trial(r) for r in recipes), strict=True)
    screen = dict(base=baseline[0], baseline=baseline[1], curves=list(curves), states=list(states))
    plan, planning = meter(lambda: rank(screen, recipes, forest))
    return dict(
        sizes=sizes,
        recipes=recipes,
        seeds=seeds,
        screen=screen,
        timing=cost,
        plan=plan,
        planning=planning,
    )


def phase(folder, name, context, train, forest, fit_cost, opening):
    meta_file = folder / (name + ".json")
    final = name == "exam"
    intent = folder / "intents" / name
    if train and not meta_file.exists():
        system = env()
        write(folder / (name + ".start"), encode([context, system]))
        require(final or not (folder / "exam.start").exists(), "cannot refreeze")

        def prepare():
            repo = fetch("penn")
            missing = [path(n) for n in SPEC if not (repo / path(n)).exists()]
            if missing:
                git("penn", "checkout", "-q", "HEAD", "--", *missing)
            native()

        _, setup = meter(prepare)

        def compute():
            parts = []
            for i, key in enumerate(KEYS, 1):
                file = folder / "parts" / name / (key + ".gz")
                if not file.exists():
                    token = str(time.time_ns())
                    write(intent / token, encode([context, key, PHASES[name]]))
                    row, timer = meter(lambda: generate(key, final, forest))
                    entry = dict(**row, meter=timer, attempt=token)
                    record = dict(context=context, key=key, data=entry, sha=digest(entry))
                    write(file, gzip.compress(encode(record), mtime=0))
                record = json.loads(gzip.decompress(file.read_bytes()))
                require(
                    record["key"] == key
                    and record["context"] == context
                    and record["sha"] == digest(record["data"]),
                    "broken checkpoint",
                )
                parts.append(record)
                if i % 8 == 0:
                    print(name, i, key, flush=True)
            return bundle(folder, name, parts)

        archive, elapsed = meter(compute)
        attempts = {p.name: read(p) for p in intent.iterdir() if not p.name.startswith(".")}
        write(
            meta_file,
            encode(
                dict(
                    archive=archive,
                    context=context,
                    attempts=attempts,
                    environment=system,
                    setup=setup,
                    fit=fit_cost,
                    elapsed=elapsed,
                )
            ),
        )

    meta = read(meta_file)
    require(meta["context"] == context, "phase seal changed")
    if train:
        require(env() == meta["environment"], "environment changed")
    for f in ("fit", "setup", "elapsed"):
        timings(meta[f])
    rows = dict(load(folder, name, meta["archive"], context))
    require(list(rows) == KEYS, "missing trials")
    bills = meta["attempts"].copy()
    if intent.exists():
        require(
            bills == {p.name: read(p) for p in intent.iterdir() if not p.name.startswith(".")},
            "charge changed",
        )
    for key, row in rows.items():
        recipes, seeds = settings(key)
        require(bills.pop(row["attempt"], None) == [context, key, PHASES[name]], "missing charge")
        timings(row["meter"])
        if final:
            require(
                row["sizes"][:2] == opening[key]["sizes"]
                and sum(row["sizes"]) == SPEC[key.split("/")[0]]["rows"],
                "partition drift",
            )
            for trial in row["exam"]:
                for record, s in zip(trial, seeds[1:], strict=True):
                    checked(record, s)
            outcomes(row["exam"])
        else:
            timings(row["planning"])
            require(
                row["recipes"] == recipes
                and row["seeds"] == seeds
                and rank(row["screen"], recipes, forest) == row["plan"],
                "decision drift",
            )
    require(
        all(v[0] == context and v[1] in KEYS and v[2] == PHASES[name] for v in bills.values()),
        "bad incomplete job",
    )
    print(name, "verified", len(rows), "retries", len(bills), meta["archive"], flush=True)
    return rows, meta


def report(short, long):
    cases = {}
    reversed_pairs = total = 0
    for key, row in short.items():
        matrix = long[key]["exam"]
        costs = [[x["cpu_ns"] + x["reference_cpu_ns"] for x in t] for t in matrix[:-1]]
        cases[key] = row["plan"]["orders"], outcomes(matrix), costs
        early = [c[-1] for c in row["screen"]["curves"]]
        mature = [sum(x["reference"] for x in t) for t in matrix[:-1]]
        for i in range(24):
            for j in range(i):
                d = (early[i] - early[j]) * (mature[i] - mature[j])
                total += int(d != 0)
                reversed_pairs += int(d < 0)
    return dict(
        **summarize(cases),
        reversals=[reversed_pairs, total],
        fingerprints=[fingerprint(short), fingerprint(long)],
    )


def run(folder, action):
    seal = anchor()
    model, fit_cost = meter(fit)
    training = action in PHASES
    short, first = phase(folder, "screen", seal, action == "screen", model, fit_cost, None)
    require(seal == anchor(), "input changed")
    if action == "screen":
        return
    if training:
        require(first["environment"] == env(), "new platform")
    long, second = phase(folder, "exam", digest(first), action == "exam", None, fit_cost, short)
    require(seal == anchor() and first["environment"] == second["environment"], "study changed")
    output, timing = meter(lambda: report(short, long))
    stats = folder / "results.json"
    if training and not stats.exists():
        write(stats, encode(dict(exam=digest(second), report=output, analysis=timing)))
    saved = read(stats)
    timings(saved["analysis"])
    require(saved["exam"] == digest(second) and saved["report"] == output, "changed result")
    print("counts", output["counts"], "primary", output["primary"], flush=True)
    if action == "compare":
        old = read(ARCHIVE / "results.json")
        require(
            old["exam"] != saved["exam"]
            and first["archive"] != read(ARCHIVE / "screen.json")["archive"],
            "expected an independent repeat",
        )

        def science(res):
            for rows in [res["overall"], *res["by_task"].values()]:
                for estimates in rows.values():
                    del estimates["candidate_cpu_s"]
            return res

        require(science(old["report"]) == science(output), "repeat differs")
        print("Rare-winner confirmation and prior choices matched.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "phase", choices=("screen", "exam", "verify", "compare"), nargs="?", default="verify"
    )
    parser.add_argument("--work", type=Path, default=LOCAL)
    args = parser.parse_args()
    if args.phase in ("verify", "compare"):
        run(ARCHIVE, "verify")
        if args.phase == "compare":
            run(args.work, "compare")
    else:
        require(
            not args.work.resolve().is_relative_to((STUDY / "results").resolve()),
            "private work required",
        )
        with exclusive(args.work):
            run(args.work, args.phase)
