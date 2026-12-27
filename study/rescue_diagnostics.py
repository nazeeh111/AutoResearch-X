"""Compute the registered diagnostics, physical ledger, and later sequential replay."""

import argparse
from pathlib import Path
from statistics import fmean

from arx.common import digest, read
from study.boundary_jobs import PANEL, SCREEN
from study.check import require
from study.experiment import meter
from study.records import encode, load, write
from study.rescue_archives import DESIGN, MIXTURES, expected, miss
from study.rescue_study import BANK, PRICES, PUBLIC, outcomes
from study.sequential_metrics import BUDGETS, panel


def sample_check(cases):
    groups = {"1-4": [], "5-20": []}
    stress = {label: [] for label in ("history", "reverse", "current")}
    for orders, truth in cases.values():
        good = [all(truth[i]) for i in orders["history"]]
        if any(good):
            groups["1-4" if sum(good) < 5 else "5-20"].append(good)
        for method in stress:
            v = [all(truth[i]) for i in orders[method]]
            stress[method].append(expected(v, MIXTURES["ranked"]))

    def describe(group):
        if not group:
            return dict(n=0)
        values = {m: [miss(good, mix) for good in group] for m, mix in MIXTURES.items()}
        return dict(
            n=len(group),
            avg={m: fmean(v) for m, v in values.items()},
            worst={m: max(v) for m, v in values.items()},
        )

    stats = {k: describe(v) for k, v in groups.items()}
    if groups["5-20"]:
        require(stats["5-20"]["worst"]["ranked"] <= float(DESIGN.risk) + 1e-12, "excess miss risk")
    return dict(nonempty=stats, sensitivity={k: fmean(v) for k, v in stress.items()})


def ledger(screen, exam, metas):
    # These categories are nested inside measured stage clocks. Never add
    # physical census costs to independently billed hypothetical policies.
    def totals(rows, fields):
        return {k: sum(r[k] for r in rows) for k in fields}

    def fits(rows):
        return dict(
            runs=len(rows),
            **totals(
                rows, ("training_ns", "evaluation_ns", "reference_ns", "cpu_ns", "reference_cpu_ns")
            ),
        )

    restarts = [r for x in screen.values() for r in x["screen"]["retest"]]
    evaluations = [r for x in exam.values() for t in x["exam"] for r in t]
    starts = [r["screen"]["timing"] for r in screen.values()]
    planning = [r["planning"] for r in screen.values()]
    base = totals(starts, ("training_ns", "evaluation_ns"))
    stages = {}
    for phase, meta in metas.items():
        stages[phase] = dict(
            attempts=len(meta["attempts"]),
            units=len(meta["attempts"]) * PRICES[phase],
            **{k: meta[k] for k in ("fit", "setup", "elapsed")},
        )
    history = {}
    for phase, unit in (("screen", SCREEN), ("exam", PANEL)):
        raw = read(BANK / (phase + ".json"))
        bill = raw["bill"]
        require(bill["completed_units"] == 120 * unit, "changed prior bill")
        history[phase] = dict(completed=120 * unit, attempted=bill["charged_units"])
    return dict(
        stages=stages,
        prior=history,
        initial=base,
        retests=fits(restarts),
        finals=fits(evaluations),
        planning=totals(planning, ("wall_ns", "cpu_ns")),
    )


def calculate(folder):
    summary = read(folder / "analysis.json")
    metas = {}

    def phase(name):
        m = metas[name] = read(folder / (name + ".json"))
        return dict(load(folder, name, m["archive"], m["context"]))

    screen, exam = phase("screen"), phase("exam")
    require(
        digest(metas["exam"]) == summary["exam"] and screen.keys() == exam.keys(), "wrong census"
    )
    cases = {}
    for key, r in screen.items():
        orders = r["plan"]["orders"]
        cases[key] = ({**orders, "reverse": orders["history"][::-1]}, outcomes(exam[key]["exam"]))
    stats = sample_check(cases)
    require(
        abs(stats["sensitivity"]["history"] - summary["report"]["overall"]["ranked"]["sample"])
        < 1e-12,
        "original expectation changed",
    )
    results = {str(b): panel(cases, b) for b in BUDGETS}
    for b, r in results.items():
        print(
            b,
            r["design"]["protected"],
            {k: round(v["hits"], 4) for k, v in r["overall"].items()},
            flush=True,
        )
    return dict(
        data=digest(summary),
        diagnostics=stats,
        ledger=ledger(screen, exam, metas),
        sequential=results,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=PUBLIC)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    res, price = meter(lambda: calculate(args.input))
    if args.save:
        write(args.save, encode(dict(report=res, analysis=price)))
    else:
        check = read(PUBLIC / "diagnostics.json")
        require(check["report"] == res, "diagnostic results changed")
    print("sample risks", res["diagnostics"])
