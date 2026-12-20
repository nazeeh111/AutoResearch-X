"""Portable receipt verifier. Uses only the standard library and the released files."""

import argparse
import json
import math
from functools import lru_cache

from arx.exchange import Observation, digest, plan_of, race
from study.records import released
from study.sources import STUDY


def require(condition, message):
    if not condition:
        raise ValueError(message)


@lru_cache(maxsize=None)
def profile(name):
    require(name in {"fresh", "short", "curves", "counts"}, "unexpected primary policy")
    return json.loads((STUDY / "models" / (name + ".json")).read_text())


def victories(fits, i):
    base, candidate = fits["-1"], fits[str(i)]
    deltas = [a["reference"] - b["reference"] for a, b in zip(candidate, base, strict=True)]
    passed = min(deltas) > 0 and math.fsum(r["reference"] for r in candidate) >= 0.99 * math.fsum(
        r["reference"] for r in base
    )
    return passed, deltas


def assess(case, outcome):
    if case["profile"] == "fresh":
        return {int(i) for i in outcome["fits"] if i != "-1" and victories(outcome["fits"], i)[0]}
    return {i for i, y in enumerate(outcome["endpoint"]) if y > outcome["target"]}


def rerun(case):
    model = profile(case["profile"])
    source = case["live"] if "live" in case else case["prefix"]

    def recall(i, old, t):
        values = source["quality"][i]
        cost = source["elapsed"][i][t - 1] if "elapsed" in source else t
        return Observation(tuple(values[:t]), cost)

    return race(model, recall, attributes=source.get("attributes"))


def check_case(name, case, outcome, *, replay=True):
    b = plan_of(profile(case["profile"]))
    arms = case["arms"]
    primary = arms["exchange"]
    nominees = set()
    for method, arm in arms.items():
        paid = arm["ledger"]
        levels = paid["levels"]
        chosen = arm["selected"]
        ids = set(chosen)
        nominees.update(ids)
        reserve = sum(b.restarts * b.horizon or b.horizon - levels[i] for i in chosen)
        cap = 21 if b.horizon == 50 else 11 if b.horizon == 20 else 32
        require(len(chosen) == len(ids) and 3 <= len(ids) <= b.slots, name + " duplicate finalists")
        require(
            len(levels) == 48 and all(type(t) is int and 0 <= t <= cap for t in levels),
            name + " unbilled observation",
        )
        require(
            all(0 <= i < 48 and levels[i] == max(levels) > 0 for i in chosen), name + " bad nominee"
        )
        require(
            paid["reserve"] == reserve and sum(levels) == paid["search"] == b.total - reserve,
            name + " unbalanced bill for " + method,
        )
    require(sorted(nominees) == outcome["nominees"], name + " wrong assessment set")
    result = rerun(case) if replay else primary
    selected = result["selected"]
    require(
        (not replay or digest(result) == primary["trace"])
        and result["events"] == primary["events"]
        and result["stage"] == primary["stage"]
        and selected == primary["selected"],
        name + " changed decision",
    )
    fixed = arms["fixed-" + str(len(selected))]
    require(
        fixed["selected"] == selected and fixed["ledger"]["levels"] == primary["ledger"]["levels"],
        name + " adaptive path disagrees with fixed-depth replay",
    )
    if "live" in case:
        fits = outcome["fits"]
        require(set(fits) == {str(i) for i in nominees | {-1}}, name + " missing fresh jobs")
        seeds = [r["seed"] for r in fits["-1"]]
        require(
            len(set(seeds)) == len(seeds) == 5 and case["live"]["seed"] not in seeds,
            name + " seed reuse",
        )
        for idx, rows in fits.items():
            require(
                [r["seed"] for r in rows] == seeds
                and [r["setting"] for r in rows] == ["same"] * 3 + ["more"] * 2,
                name + " lost pairing",
            )
            for row in rows:
                require(
                    len(row["state"]) == 64
                    and math.isfinite(row["score"])
                    and row["score"] <= 0
                    and abs(row["score"] - row["reference"]) < 1e-9,
                    name + " changed terminal state or loss",
                )
        require(
            sorted(assess(case, outcome)) == outcome["passed"], name + " confirmation verdict drift"
        )
        for i in range(48):
            n = max(a["ledger"]["levels"][i] for a in arms.values())
            for field in ("quality", "wall_ns", "cpu_ns", "training_ns", "evaluation_ns"):
                require(len(case["live"][field][i]) == n, name + " incomplete cached trial")
    else:
        require(
            len(outcome["endpoint"]) == 48
            and math.isfinite(outcome["target"])
            and all(map(math.isfinite, outcome["endpoint"])),
            name + " invalid endpoint",
        )
        require(
            len(outcome["references"]) == 80
            and all(map(math.isfinite, outcome["references"]))
            and sorted(outcome["references"])[71] == outcome["target"],
            name + " wrong target",
        )
        for i, k in enumerate(primary["ledger"]["levels"]):
            require(len(case["prefix"]["quality"][i]) == k, name + " unfunded prefix")
        if "seconds" in outcome:
            for arm in arms.values():
                charges = arm["ledger"]["prepaid"]
                require(
                    len(charges) == len(arm["selected"])
                    and sum(charges) <= arm["ledger"]["logged_search"] + 1e-5
                    and all(
                        0 < charge <= outcome["seconds"][i]
                        for i, charge in zip(arm["selected"], charges)
                    ),
                    name + " inconsistent cumulative time",
                )
    return result


def check_all(cases, outcomes, *, replay=True):
    require(list(cases) == list(outcomes), "incorrect case manifest")
    panels = json.loads((STUDY / "comparisons.json").read_text())["panels"]
    seen = {}
    n = 0
    for key, case in cases.items():
        suite = key.split("/")[0]
        require(set(case["arms"]) == set(panels[suite]["arms"]), key + " wrong policies")
        check_case(key, case, outcomes[key], replay=replay)
        if "ids" in case:
            ids = seen.setdefault(key.rsplit("/", 1)[0], set())
            require(
                len(set(case["ids"])) == 48 and not ids.intersection(case["ids"]),
                "repeated candidate on same task",
            )
            ids.update(case["ids"])
        n += len(case["arms"])
    return n


def example(cases, outcomes):
    # Pick a reproducible prospective success, falling back to the first failure.
    jobs = [key for key in cases if key.startswith("fresh/")]
    for key in jobs:
        hits = assess(cases[key], outcomes[key])
        for i in cases[key]["arms"]["exchange"]["selected"]:
            if i in hits:
                return key, i
    return jobs[0], cases[jobs[0]]["arms"]["exchange"]["selected"][0]


def display(cases, outcomes, key, trial):
    row = cases[key]
    result = check_case(key, row, outcomes[key])
    selected = result["selected"]
    trial = selected[0] if trial is None else trial
    require(trial in selected, "trial was not nominated")
    print(f"{key}   •   trial {trial}   •   seal {result['seal'][:16]}")
    for event in result["events"]:
        where = event["ranked"].index(trial) + 1 if trial in event["ranked"] else "-"
        print(
            f"  {event['at']:>2}  rank {str(where):>2}   {event['action']:<10}"
            f"  {event['paid']:4d} spent   {event.get('reserve', '-'):>4} reserved"
        )
    if "live" in row:
        fits = outcomes[key]["fits"]
        passed, delta = victories(fits, trial)
        print("  Fresh paired losses in nats per example")
        for a, b, d in zip(fits["-1"], fits[str(trial)], delta):
            print(
                f"  {a['setting']:>4}  {a['seed']:10d}  {-a['score']:.6f} → {-b['score']:.6f}"
                f"   gain {d:+.6f}   state {b['state'][:12]}"
            )
        print("  Promoted" if passed else "  Baseline retained")
    else:
        out = outcomes[key]
        print(f"  Archival quality {out['endpoint'][trial]:.6f} against {out['target']:.6f}")


def train_again(cases, outcomes, key, trial):
    from study.sources import fetch
    from study.workloads import confirm, live_networks

    require(key.startswith("fresh/"), "retraining applies to fresh campaigns")
    fetch("penn")
    _, name, block = key.split("/")
    result = confirm(live_networks(name), name, int(block), {trial})
    for role in ("-1", str(trial)):
        for new, old in zip(result["fits"][role], outcomes[key]["fits"][role], strict=True):
            require(
                new["seed"] == old["seed"] and abs(new["score"] - old["score"]) < 1e-8,
                "fresh restart mismatch",
            )
    exact = sum(
        new["state"] == old["state"]
        for role in ("-1", str(trial))
        for new, old in zip(result["fits"][role], outcomes[key]["fits"][role], strict=True)
    )
    print(f"  Ten fits agree within 1e−8, {exact}/10 checkpoint hashes identical")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--case")
    p.add_argument("--trial", type=int)
    p.add_argument("--all", action="store_true")
    p.add_argument("--train", action="store_true")
    args = p.parse_args()
    cases, outcomes = released()
    if args.all:
        arms = check_all(cases, outcomes)
        print(f"Verified {len(cases):,} primary decisions and {arms:,} campaign budgets")
    key, trial = (args.case, args.trial) if args.case else example(cases, outcomes)
    require(key in cases, "unknown slate")
    trial = trial if trial is not None else cases[key]["arms"]["exchange"]["selected"][0]
    display(cases, outcomes, key, trial)
    if args.train:
        train_again(cases, outcomes, key, trial)


if __name__ == "__main__":
    main()
