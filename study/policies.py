"""Predeclared funding controls. The only live evaluator handle returns one paid prefix."""

import json
import math
import random
import time
from functools import lru_cache
from statistics import fmean

from arx.exchange import Observation, descriptors, digest, features, forecast, plan_of, race
from study.calibrate import ARCHIVE, CONTEXT, FRESH, SHORT, examples
from study.sources import STUDY


def schedules(budget):
    # Each (checkpoint, number retained) starts from all 48 proposals.
    if budget in (ARCHIVE, CONTEXT):
        return {
            "one-epoch": ((1, 12), (21, 3)),
            "three-epoch": ((3, 8), (21, 3)),
            "halving": ((2, 16), (7, 8), (21, 3)),
            "tuned": ((1, 24), (3, 18), (9, 7), (21, 3)),
            "early-six": ((1, 30), (2, 15), (3, 6)),
        }
    if budget == SHORT:
        return {"one-epoch": ((1, 12), (11, 3)), "halving": ((1, 16), (7, 7), (10, 3))}
    if budget == FRESH:
        return {"halving": ((2, 14), (5, 7), (32, 5)), "narrow": ((3, 18), (23, 7), (32, 4))}
    raise ValueError("unregistered schedule")


def cost(budget, schedule):
    width = budget.size
    spent = last = 0
    for t, n in schedule:
        if not last < t < budget.horizon or not 0 < n <= width:
            raise ValueError("infeasible promotion")
        spent += (t - last) * width
        last, width = t, n
    reserve = width * (budget.restarts * budget.horizon or (budget.horizon - last))
    return spent, reserve


def point(batch, *_):
    return [o.curve[-1] for o in batch]


def extrapolate(batch, *_):
    """Power-law tail U(t) = a + b / sqrt(t), halfway shrunk to current quality."""
    t = len(batch[0].curve)
    if t < 2:
        return point(batch)
    x = [1 / math.sqrt(i + 1) for i in range(t)]
    center = fmean(x)
    ss = sum((v - center) ** 2 for v in x)

    def score(y):
        b = sum((v - center) * a for v, a in zip(x, y)) / ss
        return (y[-1] + fmean(y) + b * (1 / math.sqrt(50) - center)) / 2

    return [score(o.curve) for o in batch]


def screen(budget, schedule, observe, rule=point):
    if sum(cost(budget, schedule)) != budget.total:
        raise ValueError("unequal budget")
    ids = list(range(budget.size))
    last = 0
    events = []
    for t, k in schedule:
        batch = [observe(i, last, t) for i in ids]
        priority = rule(batch)
        order = sorted(range(len(ids)), key=lambda j: (-priority[j], ids[j]))
        ranked = [ids[j] for j in order]
        events.append({"at": t, "ranked": ranked})
        ids = ranked[:k]
        last = t
    return {"events": events, "selected": ids, "stage": None}


def forest_bank():
    """Nonparametric terminal-hit control, fitted only on historical LCBench slates."""
    from sklearn.ensemble import ExtraTreesClassifier

    train, _ = examples(5, True)
    states = [list(range(48)) for _ in train]
    context = [descriptors(h.attributes) for h in train]
    out = {}
    dormant = []
    for t, k in zip((0, *CONTEXT.checkpoints), (*CONTEXT.widths()[1:], 3), strict=True):
        x = []
        y = []
        for h, idx, c in zip(train, states, context):
            x.extend(features([h.curves[j][:t] for j in idx], [c[j] for j in idx]))
            y.extend(h.hits[j] for j in idx)
        out[t] = ExtraTreesClassifier(
            n_estimators=64, min_samples_leaf=5, max_features=0.75, n_jobs=1, random_state=174
        ).fit(x, y)
        # Predict on historical slates as well. Hold back the same number of
        # unseen proposals, under the forest's own ordering, for a funded audit.
        predictions = out[t].predict_proba(x)[:, 1].reshape(len(states), -1)
        for j, (idx, prediction) in enumerate(zip(states, predictions)):
            ranked = sorted(range(len(idx)), key=lambda a: (-prediction[a], idx[a]))
            order = [idx[a] for a in ranked]
            if not t:
                dormant.append(order[k])
            if t == 1:
                order.insert(k - 1, dormant[j])
            idx[:] = order[:k]
    return out


def tree_score(bank):
    def apply(batch, context, *_):
        return (
            bank[len(batch[0].curve)]
            .predict_proba(features([o.curve for o in batch], context))[:, 1]
            .tolist()
        )

    return apply


@lru_cache(maxsize=None)
def prior(name):
    return json.loads((STUDY / "models" / (name + ".json")).read_text())


def no_reentry(model, attributes, observe):
    """Replace the one reopened trial by its extra first step on the initial slate."""
    ctx = descriptors(attributes)
    ids = list(range(48))
    events = []
    for t, k in ((0, 33), (1, 18), (5, 6)):
        batch = [observe(i, 0 if t == 1 else 1, t) for i in ids] if t else [Observation((), 0)] * 48
        _, s = forecast(model, batch, [ctx[i] for i in ids])
        ranked = sorted(range(len(ids)), key=lambda a: (-s[a], ids[a]))
        order = [ids[a] for a in ranked]
        events.append({"at": t, "ranked": order})
        ids = order[:k]
    return {"events": events, "selected": ids, "stage": None}


def controls(profile, attributes, key, forest=None):
    model = prior(profile)
    b = plan_of(model)
    out = {}

    def flexible(m=model, **kw):
        return lambda observe: race(
            m, observe, attributes=attributes if m["dimensions"] else None, **kw
        )

    out["exchange"] = flexible()
    if profile == "counts":
        out.update({name: flexible(prior(name)) for name in ("curves", "wide", "best", "priced")})
        out["no-reentry"] = lambda obs: no_reentry(model, attributes, obs)
        if forest is not None:
            for j in range(len(b.checkpoints)):
                out[f"trees-{b.slots - j}"] = flexible(score=tree_score(forest), freeze_at=j)
    for j in range(len(b.checkpoints)):
        out[f"fixed-{b.slots - j}"] = flexible(freeze_at=j)
    for j in range(4):
        out[f"point-{6 - j}"] = flexible(
            prior("wide") if profile == "counts" else model, freeze_at=j, score=point
        )

    # Keep marginal retention probabilities but mask the measured turnover signal.
    flat = json.loads(json.dumps(model))
    for stage in flat["retention"]:
        for table in stage:
            table[:] = [[fmean(pair) for pair in zip(*table)]] * 2
    out["no-turnover"] = flexible(flat)

    def lottery(batch, ctx, ids):
        t = len(batch[0].curve)
        _, s = forecast(model, batch, ctx)
        if t not in b.checkpoints[: b.slots - 4]:
            return s
        r = b.slots - b.checkpoints.index(t)
        protected = sorted(range(len(ids)), key=lambda i: (-s[i], ids[i]))[:r]
        rng = random.Random(f"{key}/{t}/alternative")
        return [
            2 + r - protected.index(i) if i in protected else rng.random() for i in range(len(ids))
        ]

    out["random-audit"] = flexible(freeze_at=b.slots - 4, score=lottery)
    for name, steps in schedules(b).items():
        # Compare the same families on every architecture collection, including
        # short histories for which a 21-epoch screen cannot be purchased.
        if profile == "curves" and name not in {"one-epoch", "halving"}:
            continue
        out[name] = lambda observe, plan=steps: screen(b, plan, observe)
    if profile == "counts":
        out["slope"] = lambda observe: screen(b, schedules(b)["halving"], observe, extrapolate)
    return out


def measure(policy, budget, service):
    """Replay each policy against its own information set, including cache hits."""
    levels = [0] * budget.size
    call_ns = call_cpu = 0
    cap = max(budget.checkpoints[-1], *(s[-1][0] for s in schedules(budget).values()))
    floor = 3 * (budget.restarts * budget.horizon or budget.horizon - cap)

    def buy(i, start, t):
        nonlocal call_ns, call_cpu
        if not 0 <= i < len(levels) or levels[i] != start or not start < t <= cap:
            raise ValueError("request outside paid prefix")
        if sum(levels) + t - start > budget.total - floor:
            raise ValueError("confirmation reserve exhausted")
        a, c = time.perf_counter_ns(), time.process_time_ns()
        o = service(i, t)
        call_ns += time.perf_counter_ns() - a
        call_cpu += time.process_time_ns() - c
        if len(o.curve) != t or not all(map(math.isfinite, o.curve)) or not math.isfinite(o.cost):
            raise ValueError("invalid response")
        levels[i] = t
        return o

    a, c = time.perf_counter_ns(), time.process_time_ns()
    decision = policy(buy)
    cpu = time.process_time_ns() - c
    wall = time.perf_counter_ns() - a
    selected = decision["selected"]
    if (
        len(set(selected)) != len(selected)
        or not 3 <= len(selected) <= budget.slots
        or any(not 0 <= i < budget.size or levels[i] != max(levels) for i in selected)
    ):
        raise ValueError("incorrect number of distinct nominees")
    reserve = sum(budget.restarts * budget.horizon or budget.horizon - levels[i] for i in selected)
    if sum(levels) + reserve != budget.total:
        raise ValueError("debits do not balance")
    ledger = {
        "search": sum(levels),
        "reserve": reserve,
        "levels": levels,
        "cpu_ns": cpu - call_cpu,
        "wall_ns": wall - call_ns,
        "access_cpu_ns": call_cpu,
        "access_ns": call_ns,
    }
    return {
        "selected": selected,
        "stage": decision["stage"],
        "ledger": ledger,
        "trace": digest(decision),
        "events": decision["events"],
    }
