"""Protected follow-up on disjoint numeric targets. See refill.md for the estimands."""

import json
import math
import random
import re
import time
from collections import defaultdict
from statistics import fmean

import numpy as np

from arx.confirmation import confirmation_queue
from arx.exchange import Observation, digest
from study.calibrate import FRESH
from study.check import require
from study.neural import BASE, proposals, seed
from study.policies import controls, measure
from study.records import identity
from study.regression import ROSTER
from study.sources import ROOT, STUDY, WORK, sha
from study.statistics import paired
from study.workloads import Search

LOCAL = WORK / "refill"
PUBLIC = STUDY / "results" / "refill"
SOURCES = (
    "arx/confirmation.py",
    "study/refill.md",
    "study/refill.py",
    "study/refill_runs.py",
    "study/regression.json",
    "study/regression.py",
    "study/regressor.cpp",
)
MODES = ("complete", "reclaim", "two", "random")
METHODS = tuple(json.loads((STUDY / "comparisons.json").read_bytes())["panels"]["fresh"]["arms"])
PAIRS = tuple(range(10))
CASES = tuple(f"{name}/{block}" for name in ROSTER for block in range(4))


def binding():
    files = identity(STUDY / "models")
    require(
        files["models"]["fresh.json"]
        == "702c9e103bf2b67c9e34cc2f20e0cc29c43604527a7f96d24aca100fe74b997d",
        "changed primary prior",
    )
    return {
        **files,
        "additional": {n: sha((ROOT / n).read_bytes()) for n in SOURCES},
    }


def search(net, name, block):
    lanes = [Search(net, name, block + j) for j in (0, 4)]
    # No candidate has run yet. The constructor reproduces only the baseline.
    lanes[1].recipes = lanes[0].recipes
    require(len(set(lanes[0].recipes)) == 48 and BASE not in lanes[0].recipes, "duplicate recipe")

    def buy(i, t):
        a, b = (lane(i, t).curve for lane in lanes)
        return Observation(tuple(fmean(pair) for pair in zip(a, b, strict=True)), t)

    return {
        "arms": funded(name, block, buy),
        "starts": [x.report() for x in lanes],
        "seeds": [seed("refill", name, block, j) for j in PAIRS],
        "extra": [seed("durability", name, block, j) for j in range(3)],
    }


def funded(name, block, buy):
    arms = {}
    for n, policy in controls("fresh", None, f"refill/{name}/{block}").items():
        arm = measure(policy, FRESH, buy)
        ranked = list(
            dict.fromkeys(i for event in reversed(arm.pop("events")) for i in event["ranked"])
        )
        heads = arm["selected"]
        require(
            sorted(ranked) == list(range(48)) and ranked[: len(heads)] == heads,
            "incomplete ranking",
        )
        tail = ranked[len(heads) :]
        random.Random(f"fallback/{name}/{block}").shuffle(tail)
        arms[n] = {**arm, "order": ranked, "shuffle": heads + tail}
    return arms


def check_search(key, c):
    name, block = key.split("/")
    require(set(c["arms"]) == set(METHODS) and len(c["starts"]) == 2, "missing method or start")
    require(
        c["seeds"] == [seed("refill", name, int(block), j) for j in PAIRS]
        and c["extra"] == [seed("durability", name, int(block), j) for j in range(3)]
        and len(set(c["seeds"] + c["extra"] + [x["seed"] for x in c["starts"]])) == 15,
        "seed overlap",
    )
    for j, lane in enumerate(c["starts"]):
        require(
            lane["seed"] == seed("search", name, int(block) + 4 * j) and len(lane["quality"]) == 48,
            "wrong development seed",
        )
        require(digest(lane["recipes"]) == digest(proposals(name, int(block))), "changed proposals")
        for i, curve in enumerate(lane["quality"]):
            require(
                len(curve) == max(v["ledger"]["levels"][i] for v in c["arms"].values()),
                "incomplete measurements",
            )
    for arm in c["arms"].values():
        n = len(arm["selected"])
        bill = arm["ledger"]
        require(
            3 <= n <= 6
            and sum(bill["levels"]) == bill["search"] == 1527 - 240 * n
            and bill["reserve"] == 240 * n
            and len(bill["levels"]) == 48,
            "invalid reserve",
        )
        for field in ("order", "shuffle"):
            require(
                sorted(arm[field]) == list(range(48)) and arm[field][:n] == arm["selected"],
                "changed order",
            )

    def buy(i, t):
        lanes = (x["quality"][i][:t] for x in c["starts"])
        return Observation(tuple(fmean(pair) for pair in zip(*lanes, strict=True)), t)

    replay = funded(name, int(block), buy)
    for n, r in c["arms"].items():
        require(
            all(r[field] == replay[n][field] for field in ("trace", "order", "shuffle", "selected"))
            and r["ledger"]["levels"] == replay[n]["ledger"]["levels"],
            "changed ranked order",
        )


def material(record, seed):
    require(
        record["seed"] == seed
        and record["score"] <= 0
        and record["reference"] <= 0
        and re.fullmatch("[0-9a-f]{64}", record["state"])
        and abs(record["score"] - record["reference"]) < 1e-9,
        "unverified terminal fit",
    )


def ratio(records, base):
    """Independently computed NumPy errors decide. Stop on ambiguity at the margin."""

    def reduction(field):
        denom = math.fsum(v[field] for v in base)
        require(denom < 0, "zero baseline error")
        return math.fsum(v[field] for v in records) / denom

    result, native = reduction("reference"), reduction("score")
    require((result <= 0.99) == (native <= 0.99), "aggregate decision changed")
    return result


def prefix_winners(order, slots, wins, passed, minimum):
    """Independent oracle for every order. Called only after collecting the census."""
    spent = 0
    found = []
    for i in order:
        first = next((j + 1 for j, won in enumerate(wins[i]) if not won), len(PAIRS))
        spent += max(minimum, first)
        if i in passed and spent <= slots * len(PAIRS):
            found.append(i)
    return found


def check_paths(case, policies, passed, wins):
    for method, variants in policies.items():
        arm = case["arms"][method]
        for mode, result in variants.items():
            depth = {"complete": 10, "two": 2}.get(mode, 1)
            order = arm["shuffle" if mode == "random" else "order"]
            expected = prefix_winners(order, len(arm["selected"]), wins, passed, depth)
            require(result["promoted"] == expected, "missed affordable success")
            result["missed"] = sorted(set(passed) - set(expected))
            result["recovered"] = [i for i in expected if i not in arm["selected"]]


def assess(c, networks=None, recorded=None):
    """Run prospectively on first use. Repeat only from receipts on verification."""
    require((networks is None) != (recorded is None), "choose a single source")
    fits = {}
    costs = {}
    fit_wall = fit_cpu = 0

    def result(i, j):
        nonlocal fit_wall, fit_cpu
        tag = f"{i}/{j}"
        if tag not in fits:
            if recorded is not None:
                r = recorded["fits"][tag]
            else:
                recipe = BASE if i == -1 else c["starts"][0]["recipes"][i]
                begin, cpu = time.perf_counter_ns(), time.process_time_ns()
                r, _ = networks[j % 2].confirm(recipe, c["seeds"][j])
                fit_cpu += time.process_time_ns() - cpu
                fit_wall += time.perf_counter_ns() - begin
            material(r, c["seeds"][j])
            fits[tag] = r
        return fits[tag]

    base = [result(-1, j)["reference"] for j in PAIRS]
    for setting in (0, 1):
        cohort = [result(-1, j) for j in PAIRS[setting::2]]
        ratio(cohort, cohort)

    def witness(i, j):
        record = result(i, j)
        win = record["reference"] > base[j]
        require(win == (record["score"] > result(-1, j)["score"]), "pair sign changed")
        return win

    def ratios(i):
        return [
            ratio([result(i, j) for j in PAIRS[s::2]], [result(-1, j) for j in PAIRS[s::2]])
            for s in (0, 1)
        ]

    def qualifies(i):
        return all(witness(i, j) for j in PAIRS) and max(ratios(i)) <= 0.99

    evaluated = {}
    # Start with the new procedure. No terminal result crosses back to search.
    for name in ("exchange", *(m for m in METHODS if m != "exchange")):
        arm = c["arms"][name]
        n = len(arm["selected"])
        policies = {}
        costs[name] = {}
        for mode in ("reclaim", "complete", "two", "random"):
            order = arm["shuffle" if mode == "random" else "order"]
            minimum = {"two": 2, "complete": 10}.get(mode, 1)
            elapsed, cpu = time.perf_counter_ns() - fit_wall, time.process_time_ns() - fit_cpu
            path = confirmation_queue(order, n, PAIRS, witness, minimum=minimum)
            wins = [i for i in path["survivors"] if qualifies(i)]
            first = wins[0] if wins else -1
            jobs = path["jobs"]
            cost = 2 * arm["ledger"]["search"] + 488
            require(len(jobs) * 48 + cost == 3542, "changed work allocation")
            to_first = next(
                (t for t, (i, j, _) in enumerate(jobs, 1) if i == first and j == 9), len(jobs)
            )
            policies[mode] = {
                "trace": digest(path),
                "started": path["started"],
                "promoted": wins,
                "diagnostics": path["diagnostics"],
                "through_first": cost + to_first * 48,
                "relative_gain": 1 - fmean(ratios(first)),
                "used": [f"{i}/{j}" for i, j, _ in jobs],
            }
            costs[name][mode] = {
                "wall_ns": time.perf_counter_ns() - fit_wall - elapsed,
                "cpu_ns": time.process_time_ns() - fit_cpu - cpu,
            }
        ref = policies["complete"]
        for mode in MODES:
            trial = policies[mode]
            require(
                trial["promoted"][: len(ref["promoted"])] == ref["promoted"]
                and trial["through_first"] <= ref["through_first"],
                "lost protected success",
            )
        evaluated[name] = policies
    # The remaining measurements are an external audit only.
    measured = len(fits)
    for i in range(48):
        for j in PAIRS:
            result(i, j)
    require(len(fits) == 490, "lost comparison")
    result_all = {
        "fits": fits,
        "policies": evaluated,
        "shared_before_audit": measured,
        "passed": [i for i in range(48) if qualifies(i)],
    }
    check_paths(
        c, evaluated, result_all["passed"], [[witness(i, j) for j in PAIRS] for i in range(48)]
    )
    if recorded is not None:
        require(result_all == {k: recorded[k] for k in result_all}, "changed decisions or costs")
    result_all["queue_cost"] = costs if recorded is None else recorded["queue_cost"]
    return result_all


def long_runs(case, initial, network=None, recorded=None):
    """Score on a third, disjoint assessment set after the first gate has closed."""
    require((network is None) != (recorded is None), "choose a single long-run source")
    fits = {}
    # A census is useful to quantify the cost of false negatives. The order
    # below is independent of the winners and never fed back into a decision.
    for i in range(-1, 48):
        trial = []
        for key in case["extra"]:
            if recorded is None:
                recipe = BASE if i == -1 else case["starts"][0]["recipes"][i]
                value, _ = network.confirm(recipe, key)
            else:
                value = recorded["fits"][str(i)][len(trial)]
            material(value, key)
            trial.append(value)
        fits[str(i)] = trial
    base = fits["-1"]
    ratio(base, base)
    gains = {}
    for i in range(48):
        records = fits[str(i)]
        winners = [
            [a[f] > b[f] for a, b in zip(records, base, strict=True)]
            for f in ("reference", "score")
        ]
        require(winners[0] == winners[1], "long pair sign changed")
        if all(winners[0]):
            value = ratio(records, base)
            if value <= 0.99:
                gains[i] = 1 - value
    replicated = sorted(set(initial["passed"]) & set(gains))
    strategies = {}
    seen = {-1}
    for method, variants in initial["policies"].items():
        strategies[method] = {}
        for state, q in variants.items():
            # Exactly six tests. Failures used to pad the bill cannot be promoted.
            ids = q["promoted"]
            order = case["arms"][method]["shuffle" if state == "random" else "order"]
            tested = list(dict.fromkeys(ids + order))[:6]
            seen.update(tested)
            kept = [i for i in ids if i in gains]
            first = kept[0] if kept else -1
            strategies[method][state] = {
                "tested": tested,
                "confirmed": kept,
                "gain": gains.get(first, 0.0),
                "missed": sorted(set(replicated) - set(kept)),
                "failed": [i for i in ids if i not in gains],
                "through_first": 3542 + (tested.index(first) + 2 if kept else 7) * 288,
            }
    result = {
        "fits": fits,
        "strategies": strategies,
        "long_pass": sorted(gains),
        "replicated": replicated,
        "in_union": len(seen) * 3,
    }
    if recorded is not None:
        require(result == {k: recorded[k] for k in result}, "changed replication results")
    return result


def metrics(c, y, z, name, mode):
    arm = c["arms"][name]
    q = y["policies"][name][mode]
    bill = arm["ledger"]
    used = [y["fits"][t] for t in [*(f"-1/{j}" for j in PAIRS), *q["used"]]]
    last = z["strategies"][name][mode]
    used.extend(r for i in [-1, *last["tested"]] for r in z["fits"][str(i)])
    screen_wall = screen_cpu = 0
    training = evaluation = 0
    for lane in c["starts"]:

        def elapsed(key):
            return lane["baseline"][key] + sum(
                sum(line[:paid]) for line, paid in zip(lane[key], bill["levels"], strict=True)
            )

        screen_wall += elapsed("wall_ns")
        screen_cpu += elapsed("cpu_ns")
        for i, x in enumerate(bill["levels"]):
            training += sum(lane["training_ns"][i][:x])
            evaluation += sum(lane["evaluation_ns"][i][:x])
    wall = (
        y["queue_cost"][name][mode]["wall_ns"]
        + screen_wall
        + bill["wall_ns"]
        + sum(r["fit_and_score_ns"] + r["reference_ns"] for r in used)
    )
    cpu = (
        y["queue_cost"][name][mode]["cpu_ns"]
        + screen_cpu
        + bill["cpu_ns"]
        + sum(r["cpu_ns"] + r["reference_cpu_ns"] for r in used)
    )
    return {
        "hits": len(last["confirmed"]),
        "any": int(bool(last["confirmed"])),
        "passed_first_gate": len(q["promoted"]),
        "failed_later": len(last["failed"]),
        "missed": len(last["missed"]),
        "tests": len(q["started"]),
        "relative_gain": last["gain"],
        "restricted_units": last["through_first"],
        "initial_gate_units": q["through_first"],
        "training_s": (training + sum(r["training_ns"] for r in used)) / 1e9,
        "evaluation_s": (evaluation + sum(r["evaluation_ns"] + r["reference_ns"] for r in used))
        / 1e9,
        "baseline_screen_s": sum(lane["baseline"]["wall_ns"] for lane in c["starts"]) / 1e9,
        "controller_s": (bill["wall_ns"] + y["queue_cost"][name][mode]["wall_ns"]) / 1e9,
        "diagnostics": q["diagnostics"],
        "fit_and_search_s": wall / 1e9,
        "fit_and_search_cpu_s": cpu / 1e9,
    }


def summary(cases, outcomes, finals):
    groups = defaultdict(lambda: defaultdict(list))
    for key, c in cases.items():
        name = key.split("/")[0]
        groups[ROSTER[name]["family"]][name].append(
            {(p, m): metrics(c, outcomes[key], finals[key], p, m) for p in METHODS for m in MODES}
        )
    require(len(groups) == 12, "unexpected task families")

    def average(group, tag, field):
        return fmean(fmean(r[tag][field] for r in rows) for rows in group.values())

    contrasts = [
        "full-exchange",
        "full-halving",
        "two",
        "random",
        *[p for p in METHODS if p != "exchange"],
    ]
    delta = []
    methods = {p: {} for p in METHODS}
    sample = next(iter(next(iter(groups.values())).values()))[0]
    for p in METHODS:
        for mode in MODES:
            tag = p, mode
            methods[p][mode] = {
                field: fmean(average(g, tag, field) for g in groups.values())
                for field in sample[tag]
            }
            methods[p][mode]["pooled_hits"] = sum(
                len(z["strategies"][p][mode]["confirmed"]) for z in finals.values()
            )
    for _, g in sorted(groups.items()):

        def y(p, mode="reclaim"):
            return average(g, (p, mode), "hits")

        primary = fmean(y(p) - y(p, "complete") for p in METHODS)
        delta.append(
            [
                primary,
                y("exchange") - y("exchange", "complete"),
                y("halving") - y("halving", "complete"),
                y("exchange") - y("exchange", "two"),
                y("exchange") - y("exchange", "random"),
                *(y("exchange") - y(p) for p in METHODS if p != "exchange"),
            ]
        )
    draws = np.random.default_rng(43971).integers(0, len(groups), size=(20000, len(groups)))
    a = np.array(delta)
    require(np.all(a[:, 0] >= 0), "lost successes in family")

    def families(result):
        return {k.replace("_tasks", "_families"): v for k, v in result.items()}

    main = families(paired(a[:, :1], draws, 0.95)[0])
    del main["simultaneous"]
    return {
        "primary": main,
        "contributions": dict(zip(sorted(groups), a[:, 0].tolist(), strict=True)),
        "comparisons": dict(
            zip(contrasts, map(families, paired(a[:, 1:], draws, 0.95)), strict=True)
        ),
        "means": methods,
        "fits": sum(len(v["fits"]) for v in outcomes.values()),
        "accessed": sum(v["shared_before_audit"] for v in outcomes.values()),
        "second_fits": sum(sum(map(len, v["fits"].values())) for v in finals.values()),
        "second_accessed": sum(v["in_union"] for v in finals.values()),
        "initial_pass": sum(len(y["passed"]) for y in outcomes.values()),
        "long_pass": sum(len(z["long_pass"]) for z in finals.values()),
        "both": sum(len(z["replicated"]) for z in finals.values()),
    }
