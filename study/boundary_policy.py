"""Compile blind policies and execute them using only authorized Boolean responses."""

from math import fsum
from random import Random

import numpy as np

from arx import audit_weights, deferred_audit, follow_plan, missed_fraction, proxy_plan
from arx.exchange import descriptors, features
from study.boundary_jobs import BUDGET, IDS, SLOTS, K, N, decisions, halves, proxy_signals, ranked
from study.check import require
from study.neural import seed

AUDITS = ("early", "early-reuse", "uniform", "unpriced", "deferred")
RULES = (
    "value",
    "no-preview",
    "veto",
    "ranked",
    "complete",
    "probability",
    "current",
    "halving",
    "random",
    *AUDITS,
)


def frame(prefix, recipes):
    short = [c[:8] for c in prefix["curves"]]
    X = features(short, descriptors(recipes))
    return [
        list(x) + [c[t] - prefix["base"][t] for t in (1, 7)] for x, c in zip(X, short, strict=True)
    ]


def fit(bank):
    """One forest fitted strictly on historical development examples."""
    from sklearn.ensemble import ExtraTreesClassifier

    x, y = [], []
    for case in bank.values():
        x.extend(frame(case["screen"], case["recipes"]))
        for signal, outcome in zip(proxy_signals(case), decisions(case), strict=True):
            t = outcome.index(False) if False in outcome else K
            y.append(int(signal) * (K + 1) + t)
    return ExtraTreesClassifier(
        n_estimators=128, min_samples_leaf=8, max_features=0.7, n_jobs=1, random_state=51239
    ).fit(x, y)


def freeze(key, row, model):
    """Only the first eight units and the precise halving cohorts inform priority."""
    a = row["screen"]
    current = ranked(a["curves"], 8, IDS)
    top, later = halves(a["curves"])
    halving = ranked(a["curves"], 22, top) + later
    probabilities = np.full((N, 2 * (K + 1)), 1e-5)
    probabilities[:, model.classes_] += model.predict_proba(frame(a, row["recipes"]))
    probabilities /= probabilities.sum(axis=1)[:, None]
    joint = probabilities.reshape(N, 2, K + 1)
    # survival[i][t-1] is the estimated chance of passing all of the first t tests.
    survival = np.cumsum(joint.sum(axis=1)[:, ::-1], axis=1)[:, ::-1][:, 1:].tolist()
    quality = sorted(IDS, key=lambda i: (-survival[i][-1], i))
    order = sorted(IDS, key=lambda i: (-survival[i][-1] / (1 + fsum(survival[i][:-1])), i))
    tables = {
        name: proxy_plan(
            order, joint.tolist(), 4 * BUDGET, price=4, setup=1, allow_proxy=name == "value"
        )
        for name in ("value", "no-preview")
    }
    return dict(
        priority=order,
        halving=halving,
        current=current,
        probability=quality,
        random=IDS,
        survival=survival,
        draw=Random(seed("boundary lottery", key)).random(),
        tables=tables,
    )


def simple(order, passes, *, credits=BUDGET, probe=None, complete=False):
    """Buy no candidate prefix unless the entire decision is affordable."""
    jobs, queries, confirmed = [], [], []
    left = credits * 4
    for i in order:
        debit = (1 + int(not queries)) if probe is not None else 0
        if left < 4 * K + debit:
            break
        if probe is not None:
            left -= debit
            ok = probe(i)
            queries.append((i, ok, "+", debit))
            if not ok:
                continue
        keep = True
        for j in range(K):
            left -= 4
            won = passes(i, j)
            jobs.append((i, j, won))
            keep = keep and won
            if not keep and not complete:
                break
        if keep:
            confirmed.append(i)
    return dict(jobs=jobs, queries=queries, confirmed=confirmed, unspent=left)


def run(plan, method, probe, passes, *, draw=None):
    order = plan["priority"]
    if method in ("value", "no-preview"):
        return follow_plan(plan["tables"][method], probe, passes)
    if method in ("complete", "ranked", "veto"):
        return simple(
            order, passes, complete=method == "complete", probe=probe if method == "veto" else None
        )
    if method in ("random", "probability", "current", "halving"):
        return simple(plan[method], passes, credits=BUDGET + 2 * int(method == "random"))
    require(method in AUDITS, "unregistered method")
    u = plan["draw"] if draw is None else draw
    p = plan["survival"]
    if method.startswith("early"):
        head = order[SLOTS - 1]
        others = order[SLOTS:]
        w = audit_weights(p[head][-1], [p[i][-1] for i in others])
        choice = next((t for t in range(len(w)) if u < fsum(w[: t + 1])), len(w) - 1)
        first = order[SLOTS - 1 + choice]
        heads = order[: SLOTS - 1] + [first]
        remaining = [i for i in order if i not in heads]
        result = simple(heads + remaining, passes, complete=method == "early")
        result["lottery"] = dict(
            head=head, remaining=others, weights=list(w), choice=choice, paid=0, known=0
        )
        result["estimate"] = missed_fraction(w, choice, first in result["confirmed"])
        return result
    result = deferred_audit(order, SLOTS, p, u, passes, variant=method, extra=BUDGET - SLOTS * K)
    result["unspent"] *= 4
    result["queries"] = []
    return result


def evaluate(plan, signals, truth, method, *, draw=None):
    """Enforce read order independently from the policy, including every setup fee."""
    balance = 4 * (BUDGET + 2 * int(method == "random"))
    depths = [0] * N
    preview = set()
    jobs = []
    started = []
    queries = []

    def proxy(i):
        nonlocal balance
        cost = 1 + int(not preview)
        require(
            i in IDS and not depths[i] and i not in preview and balance >= cost + 4 * K,
            "unfunded or repeated proxy",
        )
        balance -= cost
        preview.add(i)
        queries.append((i, signals[i], cost))
        return signals[i]

    def required(i, j):
        nonlocal balance
        require(
            i in IDS and j == depths[i] and 0 <= j < K and balance >= 4 * (K - j),
            "nonsequential or unaffordable comparison",
        )
        if not j:
            started.append(i)
        depths[i] += 1
        balance -= 4
        won = truth[i][j]
        jobs.append((i, j, won))
        return won

    result = run(plan, method, proxy, required, draw=draw)
    require(
        result["jobs"] == jobs
        and result["unspent"] == balance
        and queries == [(i, v, c) for i, v, _, c in result["queries"]],
        "incorrect debit",
    )
    require(
        result["confirmed"] == [i for i in started if depths[i] == K and all(truth[i])],
        "unauthorized promotion",
    )
    return result
