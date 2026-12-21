"""Retrospective sensitivity analyses on the sealed census. No additional training."""

import argparse
from collections import defaultdict
from statistics import fmean

import numpy as np

from arx.exchange import digest
from arx.reserve import reserve_tests
from study.check import require
from study.records import encode, write
from study.refill import LOCAL, METHODS, PUBLIC
from study.refill_runs import BILL, readback
from study.regression import ROSTER
from study.statistics import paired


def compare(arm, short, late, fixed):
    """Use only the chosen prefixes to make admissions. Census labels score them afterward."""
    order = arm["order"]
    slots = len(arm["selected"])
    budget = 10 * slots + 36
    common = BILL - 48 * budget
    require(common == 8 + 2 * arm["ledger"]["search"] + 768, "unequal allocation")

    def first(i, j):
        runs = short["fits"]
        return runs[f"{i}/{j}"]["reference"] > runs[f"-1/{j}"]["reference"] and (
            j < 9 or i in short["passed"]
        )

    def last(i, j):
        runs = late["fits"]
        return runs[str(i)][j]["reference"] > runs["-1"][j]["reference"] and (
            j < 2 or i in late["long_pass"]
        )

    ordinary = reserve_tests(order, budget, [1] * 10, 6, first)
    reverse = reserve_tests(order, budget, [2] * 3, 10, last)
    direct = reserve_tests(order, budget + 10, [2] * 3, 0, last)
    eligible = set(short["passed"])
    mature = set(late["long_pass"])
    actual = set(fixed["confirmed"])
    strict = set(ordinary["selected"]) & mature
    newer = set(reverse["selected"]) & eligible
    just_long = set(direct["selected"])
    complete = set(order[: (budget + 10) // 6]) & mature
    require(actual <= strict and complete <= just_long, "lost protected success")
    require(strict | newer <= eligible & mature, "invalid outcome")

    out = {
        "fixed_reserve": len(actual),
        "conditional": len(strict),
        "reversed": len(newer),
        "direct": len(just_long),
        "direct_complete": len(complete),
        "failed_early": len(just_long - eligible),
        "new_long": len(just_long - strict),
        "lost_long": len(strict - just_long),
    }
    for name, path, base in (
        ("conditional", ordinary, common),
        ("reversed", reverse, common),
        ("direct", direct, common - 480),
    ):
        work = base + 48 * (path["spent"] + path["reserved"])
        require(work + 48 * path["unspent"] == BILL, "overdrawn")
        out[name + "_units"] = work
    return out, digest([ordinary, reverse, direct])


def analyze(stages):
    cases = stages["search"]
    outcomes = stages["confirm"]
    finals = stages["long"]
    by_family = defaultdict(lambda: defaultdict(list))
    identities = []
    for key, case in cases.items():
        name = key.split("/")[0]
        y, z = outcomes[key], finals[key]
        slate = {}
        for method in METHODS:
            result, anchor = compare(case["arms"][method], y, z, z["strategies"][method]["reclaim"])
            identities.append([key, method, anchor])
            slate[method] = result
        by_family[ROSTER[name]["family"]][name].append(slate)

    def mean(group, method, field):
        return fmean(fmean(r[method][field] for r in slates) for slates in group.values())

    def all_methods(group, field):
        return fmean(mean(group, p, field) for p in METHODS)

    groups = [by_family[k] for k in sorted(by_family)]
    require(len(groups) == 12 and len(cases) == 72, "incomplete family")
    columns = list(slate[METHODS[0]])
    arms = {p: {f: fmean(mean(g, p, f) for g in groups) for f in columns} for p in METHODS}
    comparisons = [
        ("conditional", "fixed_reserve"),
        ("reversed", "conditional"),
        ("direct", "conditional"),
    ]
    matrix = np.array(
        [[all_methods(g, a) - all_methods(g, b) for a, b in comparisons] for g in groups]
    )
    boot = np.random.default_rng(99188).integers(0, 12, size=(20000, 12))
    bands = paired(matrix, boot, 0.95)
    return {
        "views": digest(identities),
        "per_policy": arms,
        "means": {f: fmean(arms[p][f] for p in METHODS) for f in columns},
        "differences": {
            a + "-minus-" + b: {k.replace("tasks", "families"): v for k, v in r.items()}
            for (a, b), r in zip(comparisons, bands, strict=True)
        },
        "short_only": sum(
            len(set(y["passed"]) - set(finals[k]["long_pass"])) for k, y in outcomes.items()
        ),
        "long_only": sum(
            len(set(z["long_pass"]) - set(outcomes[k]["passed"])) for k, z in finals.items()
        ),
        "both": sum(len(z["replicated"]) for z in finals.values()),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--local", action="store_true")
    args = p.parse_args()
    folder = LOCAL if args.local else PUBLIC
    _, stages, _ = readback(folder, "long")
    table = analyze(stages)
    path = folder / "sensitivity.json"
    if args.local:
        write(path, encode(table))
    else:
        require(path.read_bytes() == encode(table), "sensitivity analysis changed")
    print("Verified", table["means"], table["differences"])
