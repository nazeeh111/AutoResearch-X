"""A prespecified secondary test of adaptive continuation after the primary search began.

It can change the stopping time only. Every possible shortlist already belongs
to a paid fixed-depth control. No terminal record is loaded by the search.
"""

import argparse
import copy
import json
from statistics import fmean

import numpy as np

from arx.exchange import Observation, digest, plan_of, race
from arx.stopping import _bank, backward
from study.calibrate import examples, read
from study.check import require
from study.experiment import env, meter
from study.policies import measure, prior
from study.records import RUN, bundle, checkpoint, encode, frozen, load, released, write
from study.sources import ROOT, STUDY, sha
from study.statistics import metrics, paired
from study.workloads import NAS, Archive, architecture

ADDITION = ("arx/stopping.py", "study/option.py", "study/continuation.md")
TREATMENTS = ("backward", "one-step", "least-squares")


def design(event):
    p = event["p"]
    h = event["turnover"]
    return [1, h, *p, *(v * h for v in p)]


def least_squares(model, bank):
    """Regress the realized advantage of the learned downstream policy."""
    traces = _bank(model, bank)
    n = len(plan_of(model).checkpoints)
    weights = {}
    for t in reversed(range(n)):
        events = [row[t] for row in traces]
        now = np.asarray(
            [
                sum(h.hits[i] for i in s["ranked"][: s["slots"]])
                for h, s in zip(bank, events, strict=True)
            ],
            dtype=float,
        )
        if t == n - 1:
            future = now
            continue
        X = np.asarray([design(s) for s in events])
        reg = np.eye(X.shape[1])
        reg[0, 0] = 0
        w = np.linalg.solve(X.T @ X + reg, X.T @ (future - now))
        weights[str(t)] = w.round(10).tolist()
        future = np.where(X @ w > 0, future, now)
    return weights


def learn(profile):
    old = prior(profile)
    _, bank = examples(5, bool(old["dimensions"]))
    one = copy.deepcopy(old)
    one["retention"] = [table[:1] for table in old["retention"]]
    return {
        "one-step": one,
        "backward": backward(old, bank),
        "least-squares": least_squares(old, bank),
    }


def fitted_stop(model, coefficients, attrs, buy):
    """Compute decisions from paid prefixes. Cache entries are never counted twice."""
    cache = {}

    def paid(i, a, b):
        if (i, b) not in cache:
            cache[i, b] = buy(i, a, b)
        return cache[i, b]

    for t in range(len(coefficients) + 1):
        decision = race(model, paid, attributes=attrs, freeze_at=t)
        if (
            t == len(coefficients)
            or np.dot(coefficients[str(t)], design(decision["events"][-1])) <= 0
        ):
            return decision
    raise RuntimeError("empty schedule")


def evaluate(case, service, models):
    base = prior(case["profile"])
    budget = plan_of(base)
    attrs = case.get("prefix", {}).get("attributes")
    rows = {}
    for name in TREATMENTS:

        def decide(buy):
            if name == "least-squares":
                return fitted_stop(base, models[name], attrs, buy)
            return race(models[name], buy, attributes=attrs)

        row = measure(decide, budget, service)
        matched = case["arms"]["fixed-" + str(len(row["selected"]))]
        for field in ("selected", "stage"):
            require(row[field] == matched[field], "changed a nomination within a fixed depth")
        for field in ("search", "reserve", "levels"):
            require(row["ledger"][field] == matched["ledger"][field], "different information set")
        for field in ("prepaid", "logged_search"):
            if field in matched["ledger"]:
                row["ledger"][field] = matched["ledger"][field]
        if name != "backward":
            del row["events"]
        rows[name] = row
    return rows


def services(cases):
    """Reconstruct eligible observations at the same resolutions as the primary study."""
    for name, ix, data in read("search"):
        positions = {k: j for j, k in enumerate(ix["ids"])}
        for b in range(30):
            key = f"lc/{name}/{b:03d}"
            ids = [positions[i] for i in cases[key]["ids"]]
            yield key, Archive(data[ids, :, 0], data[ids, :, 3])
    for name in NAS:
        inputs, _, _ = architecture(name)
        for k, c in cases.items():
            if k.startswith(f"nas/{name}/"):
                yield k, Archive(inputs[c["ids"]])
    for k, c in cases.items():
        if k.startswith("fresh/"):

            def trained(i, t, live=c["live"]):
                return Observation(tuple(live["quality"][i][:t]), t)

            yield k, trained


def binding(seal):
    return {"primary": seal, "sources": {n: sha((ROOT / n).read_bytes()) for n in ADDITION}}


def search():
    seal, cases = frozen(RUN, STUDY / "models")
    lock = binding(seal)
    require(env() == json.loads((RUN / "freeze.json").read_text())["environment"], "runtime drift")
    models = {}
    timing = {}
    for p in sorted({c["profile"] for c in cases.values()}):
        models[p], timing[p] = meter(lambda: learn(p))
    lock["fitted"] = digest(models)
    context = digest(lock)
    write(RUN / "continuation-models.json", encode(models))
    write(RUN / "continuation-start.json", encode(lock))
    rows = []
    for i, (k, service) in enumerate(services(cases)):
        c = cases[k]
        rows.append(
            checkpoint(
                "continuation", k, context, lambda: evaluate(c, service, models[c["profile"]])
            )
        )
        if (i + 1) % 100 == 0:
            print(i + 1, k, flush=True)
    require([r["key"] for r in rows] == list(cases), "incomplete secondary search")
    commitment = bundle(RUN, "continuation", rows)
    if not (RUN / "continuation.json").exists():
        write(
            RUN / "continuation.json",
            encode({"identity": lock, "archive": commitment, "training": timing}),
        )
    recorded = json.loads((RUN / "continuation.json").read_text())
    require(
        recorded["archive"] == commitment and recorded["identity"] == lock,
        "secondary archive drift",
    )
    print("committed", commitment)


def results(folder):
    cases, terminal = released(folder)
    seal = sha((folder / "freeze.json").read_bytes())
    lock = binding(seal)
    lock["fitted"] = digest(json.loads((folder / "continuation-models.json").read_text()))
    commitment = json.loads((folder / "continuation.json").read_text())
    require(lock == commitment["identity"], "wrong secondary release")
    extra = dict(load(folder, "continuation", commitment["archive"], digest(lock)))
    require(list(extra) == list(cases), "different exposure counts")
    return cases, terminal, extra


def analyze(folder):
    from study.check import assess

    cases, terminal, extra = results(folder)
    answers = {}
    for suite, seed in (("lc", 77701), ("fresh", 77702), ("nas", 77703)):
        blocks = {}
        chosen = {}
        for k, c in cases.items():
            if not k.startswith(suite + "/"):
                continue
            y = terminal[k]
            passed = assess(c, y)
            task = k.split("/")[1]
            scores = {}
            for n in ("exchange", *TREATMENTS):
                r = (c["arms"] if n == "exchange" else extra[k])[n]
                depth = len(r["selected"])
                old = c["arms"][f"fixed-{depth}"]
                require(
                    old["selected"] == r["selected"]
                    and old["ledger"]["levels"] == r["ledger"]["levels"],
                    "mismatched control",
                )
                scores[n] = metrics(c, y, r, passed)["hits"]
                chosen.setdefault(n, []).append(depth)
            blocks.setdefault(task, []).append(scores)
        names = ["exchange", "one-step", "least-squares"]
        table = [
            {n: fmean(s[n] for s in task) for n in ("exchange", *TREATMENTS)}
            for _, task in sorted(blocks.items())
        ]
        delta = np.array([[row["backward"] - row[name] for name in names] for row in table])
        draws = np.random.default_rng(seed).integers(0, len(table), size=(20000, len(table)))
        answers[suite] = {
            "means": {n: fmean(x[n] for x in table) for n in ("exchange", *TREATMENTS)},
            "versus": dict(zip(names, paired(delta, draws, 0.975), strict=True)),
            "changed": sum(a != b for a, b in zip(chosen["exchange"], chosen["backward"])),
            "slots": {n: fmean(ns) for n, ns in chosen.items()},
        }
    return answers


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("search", "score", "verify"))
    phase = parser.parse_args().phase
    if phase == "search":
        _, amount = meter(search)
        print(amount)
    else:
        out = analyze(RUN if phase == "score" else STUDY / "results")
        if phase == "score":
            write(RUN / "continuation-results.json", encode(out))
        print(json.dumps(out, indent=2))
