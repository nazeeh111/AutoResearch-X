"""Locked estimands and task-paired comparisons. Run with python -m study.statistics."""

import argparse
import json
from collections import Counter, defaultdict
from statistics import fmean

import numpy as np

from arx.exchange import plan_of
from study.check import assess, profile, require, victories
from study.records import RUN, encode, released
from study.sources import STUDY


def metrics(case, outcome, arm, hits):
    """No imputation of unmeasured outcomes in the fresh panel."""
    ids = arm["selected"]
    ledger = arm["ledger"]
    wins = [i for i in ids if i in hits]
    budget = plan_of(profile(case["profile"]))
    search = ledger["search"]
    work = search + ledger["reserve"]
    first = ids.index(wins[0]) + 1 if wins else 0
    paid = [budget.restarts * budget.horizon or budget.horizon - ledger["levels"][i] for i in ids]
    result = {
        "hits": len(wins),
        "any": int(bool(wins)),
        "slots": len(ids),
        "search": search,
        "reserve": ledger["reserve"],
        "controller_ms": ledger["cpu_ns"] / 1e6,
    }
    if "live" in case:
        work += 244
        search += 244
        live = case["live"]
        fits = outcome["fits"]
        scores = [-fmean(r["score"] for r in fits[str(i)]) for i in ids]
        transfer = 0
        for i in ids:
            _, d = victories(fits, i)
            transfer += int(min(d[:3]) > 0 and min(d[3:]) <= 0)
        result.update(
            mean_loss=fmean(scores),
            baseline_loss=-fmean(r["score"] for r in fits["-1"]),
            harmful_transfers=transfer,
        )
        billed = [r for i in [-1, *ids] for r in fits[str(i)]]

        def used(field):
            return sum(
                sum(seq[:paid]) for seq, paid in zip(live[field], ledger["levels"], strict=True)
            )

        fit = sum(r["fit_and_score_ns"] + r["reference_ns"] for r in billed)
        result.update(
            cpu_s=(
                used("cpu_ns")
                + sum(r["cpu_ns"] + r["reference_cpu_ns"] for r in billed)
                + live["baseline"]["cpu_ns"]
                + ledger["cpu_ns"]
            )
            / 1e9,
            wall_s=(used("wall_ns") + fit + live["baseline"]["wall_ns"] + ledger["wall_ns"]) / 1e9,
            training_s=(used("training_ns") + sum(r["training_ns"] for r in billed)) / 1e9,
            evaluation_s=(
                used("evaluation_ns") + sum(r["evaluation_ns"] + r["reference_ns"] for r in billed)
            )
            / 1e9,
        )
    else:
        endpoint = outcome["endpoint"]
        result.update(
            best=int(max(endpoint) == max(endpoint[i] for i in ids)),
            quality=fmean(endpoint[i] for i in ids),
            top_quality=max(endpoint[i] for i in ids),
        )
        if "seconds" in outcome:
            incremental = [
                outcome["seconds"][i] - cost for i, cost in zip(ids, ledger["prepaid"], strict=True)
            ]
            require(min(incremental) >= 0, "negative terminal charge")
            result["logged_s"] = ledger["logged_search"] + sum(incremental)
            result["logged_restricted_s"] = ledger["logged_search"] + sum(
                incremental[: first or len(ids)]
            )
        else:
            result["native_steps"] = work * case["quantum"]
    result.update(work=work, restricted=search + sum(paid[: first or len(ids)]))
    return result


def paired(y, draws, coverage):
    """Each row is a complete task. Columns are named policy differences."""
    mean = y.mean(axis=0)
    boot = y[draws].mean(axis=1)
    radius = np.quantile(abs(boot - mean).max(axis=1), coverage, method="higher")
    lower, upper = np.quantile(boot, [0.025, 0.975], axis=0)

    def describe(i):
        return {
            "delta": float(mean[i]),
            "ci": [float(lower[i]), float(upper[i])],
            "simultaneous": [float(mean[i] - radius), float(mean[i] + radius)],
            "better_tasks": int(sum(y[:, i] > 1e-12)),
            "worse_tasks": int(sum(y[:, i] < -1e-12)),
        }

    return [describe(i) for i in range(y.shape[1])]


def panel(suite, cases, outcomes, spec):
    cfg = spec["panels"][suite]
    names = cfg["arms"]
    base = spec["policy"]
    tasks = defaultdict(list)
    totals = Counter()
    stages = Counter()
    substitutions = defaultdict(Counter)
    for key, case in cases.items():
        if not key.startswith(suite + "/"):
            continue
        task = key.split("/")[1]
        y = outcomes[key]
        hits = assess(case, y)
        arms = case["arms"]
        rows = {name: metrics(case, y, arms[name], hits) for name in names}
        tasks[task].append(rows)
        main = set(arms[base]["selected"])
        stages[len(main)] += 1
        for name, arm in arms.items():
            old = set(arm["selected"])
            substitutions[name]["recovered"] += len((main - old) & hits)
            substitutions[name]["displaced"] += len((old - main) & hits)
            substitutions[name]["changed"] += int(main != old)
        # The fixed arms ensure that both sides of every comparison were evaluated.
        for event in arms[base]["events"]:
            if len(event.get("options", [])) < 2:
                continue
            slots = event["slots"]
            best = max(event["options"][1:], key=lambda a: a["net"])
            future = plan_of(profile(case["profile"])).slots - best["stage"]
            net = rows[f"fixed-{future}"]["hits"] - rows[f"fixed-{slots}"]["hits"]
            label = "buy" if best["net"] > 0 else "stop"
            totals[label + "_decisions"] += 1
            totals[label + "_predicted"] += best["net"]
            totals[label + "_net"] += net
            totals[label + "_helpful"] += int(net > 0)
            totals[label + "_harmful"] += int(net < 0)
    require(
        len(tasks) == cfg["tasks"] and sum(stages.values()) == cfg["cases"], "incorrect study size"
    )
    per_task = {}
    for name, rows in sorted(tasks.items()):
        per_task[name] = {p: {k: fmean(v[p][k] for v in rows) for k in rows[0][p]} for p in names}
        # Expected fixed-depth mixture with the adaptive arm's depth frequencies.
        per_task[name]["mix"] = {
            "hits": fmean(per_task[name]["fixed-" + str(v[base]["slots"])]["hits"] for v in rows)
        }
    mean = {
        p: {k: fmean(t[p][k] for t in per_task.values()) for k in next(iter(per_task.values()))[p]}
        for p in [*names, "mix"]
    }
    contrasts = [p for p in names if p != base] + ["mix"]
    diffs = np.array(
        [[t[base]["hits"] - t[p]["hits"] for p in contrasts] for t in per_task.values()]
    )
    draws = np.random.default_rng(cfg["seed"]).integers(
        0, len(tasks), size=(spec["draws"], len(tasks))
    )
    comparisons = dict(zip(contrasts, paired(diffs, draws, spec["family_coverage"]), strict=True))
    if cfg["primary"]:
        comparisons_passed = all(comparisons[p]["simultaneous"][0] > 0 for p in contrasts)
    else:
        comparisons_passed = None
    return {
        "tasks": per_task,
        "means": mean,
        "comparisons": comparisons,
        "depths": dict(stages),
        "substitutions": {p: dict(v) for p, v in substitutions.items()},
        "actions": dict(totals),
        "dominates": comparisons_passed,
    }


def summarize(cases, outcomes):
    spec = json.loads((STUDY / "comparisons.json").read_text())
    return {name: panel(name, cases, outcomes, spec) for name in spec["panels"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true", help="use a new local run")
    args = parser.parse_args()
    data = released(RUN if args.local else STUDY / "results")
    result = summarize(*data)
    for name, summary in result.items():
        print(name, summary["means"]["exchange"], "joint superiority", summary["dominates"])
    if args.local:
        from study.records import write

        write(RUN / "statistics.json", encode(result))
