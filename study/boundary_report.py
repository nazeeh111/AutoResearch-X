"""Predeclared contrasts. Enumerate each audit draw against the complete measurement panel."""

import math
from collections import Counter, defaultdict
from statistics import fmean

import numpy as np

from study.boundary_data import SERIES, TASKS
from study.boundary_jobs import (
    BILL,
    COMMON,
    FULL,
    IDS,
    SHORT,
    SLOTS,
    K,
    N,
    decisions,
    proxy_signals,
    ranked,
)
from study.boundary_policy import AUDITS, RULES, evaluate
from study.check import require
from study.misses import reversals
from study.statistics import paired

PRIMARY = (("value", "veto"), ("deferred", "early-reuse"))
SECONDARY = tuple(
    (arm, ref)
    for arm in ("value", "deferred")
    for ref in RULES
    if ref != arm and (arm, ref) not in PRIMARY and (ref, arm) != ("value", "deferred")
)


def summarize(plan, signals, truth, method, receipt):
    """Expected counts and exact conditional design variance. Never use unqueried values to choose."""
    goal = {i for i, t in enumerate(truth) if all(t)}
    audited = method in AUDITS
    estimand = len(goal - set(plan["priority"][:SLOTS])) / (N - SLOTS)
    first = receipt["lottery"] if audited else None
    weights = first["weights"] if first else [1.0]
    averages = Counter()
    for j, w in enumerate(weights):
        if not w:
            continue
        u = math.fsum(weights[:j]) + w / 2
        r = evaluate(plan, signals, truth, method, draw=u) if first else receipt
        if first:
            require(r["lottery"]["choice"] == j, "inconsistent draw")
        counts = len(r["confirmed"])
        if audited:
            averages["variance"] += w * (r["estimate"] - estimand) ** 2
            averages["unbiased"] += w * r["estimate"]
        averages["hits"] += w * counts
        averages["any"] += w * int(counts > 0)
        averages["tested"] += w * sum(s == 0 for _, s, _ in r["jobs"])
    if audited:
        require(abs(averages.pop("unbiased") - estimand) < 1e-9, "biased audit")
        require(averages["variance"] <= 0.5 + 1e-9, "variance cap exceeded")
        averages["estimate"] = receipt["estimate"]
        averages["population"] = estimand
    return dict(averages)


def work(method, case, exam):
    """Serial training cost and measured constituent durations of the realized assignment."""
    plan = case["plan"]
    r = exam["receipts"][method]
    a = case["screen"]
    if method == "halving":
        order = ranked(a["curves"], 2, IDS)
        levels = [2 if i not in order[:12] else 22 if i in plan["halving"][:6] else 6 for i in IDS]
    else:
        levels = [0 if method == "random" else 8] * N
    live = [z for z in a["costs"] if z["i"] < 0 or z["end"] <= levels[z["i"]]]
    base = sum(z["end"] - z["start"] for z in live) + K * FULL
    require(base == COMMON - (192 if method == "random" else 0), "search billing gap")
    queries = r["queries"]
    proxy = [a["cheap"][-1], *(a["cheap"][i] for i, *_ in queries)] if queries else []
    taken = len(proxy) * SHORT + len(r["jobs"]) * FULL + base
    require(taken + SHORT * r["unspent"] == BILL, "mismatched expense")
    fits = exam["exam"]
    confirmed = r["confirmed"]
    rows = proxy + fits[-1] + [fits[i][j] for i, j, _ in r["jobs"]]
    elapsed = sum(z["wall_ns"] for z in live) + sum(
        z["fit_and_score_ns"] + z["reference_ns"] for z in rows
    )
    cpu = sum(z["cpu_ns"] for z in live) + sum(z["cpu_ns"] + z["reference_cpu_ns"] for z in rows)
    train = sum(z["training_ns"] for z in [*live, *rows])
    val = sum(z["evaluation_ns"] for z in [*live, *rows]) + sum(z["reference_ns"] for z in rows)
    out = dict(
        realized=len(confirmed),
        occupied=taken,
        restricted=BILL,
        probes=len(queries),
        inverted=sum(s == "-" for _, _, s, _ in queries),
        relative_gain=0.0,
        measured_s=elapsed / 1e9,
        cpu_s=cpu / 1e9,
        train_s=train / 1e9,
        evaluation_s=val / 1e9,
    )
    if confirmed:
        chosen = confirmed[0]
        paid = sum(
            q[-1] for q in queries if plan["priority"].index(q[0]) <= plan["priority"].index(chosen)
        )
        n = next(n + 1 for n, (i, j, _) in enumerate(r["jobs"]) if i == chosen and j == K - 1)
        out["restricted"] = base + paid * SHORT + n * FULL

        def loss(i):
            return math.fsum(z["reference"] for z in fits[i])

        out["relative_gain"] = 1 - loss(chosen) / loss(-1)
        require(
            out["restricted"] <= taken and out["relative_gain"] >= 0.01 - 1e-12, "incomplete hit"
        )
    return out


def report(stages, costs):
    counts = Counter()
    groups = defaultdict(list)
    for key, case in stages["screen"].items():
        exam = stages["exam"][key]
        plan = case["plan"]
        signals, truth = proxy_signals(case), decisions(exam)
        receipt = exam["receipts"]
        hits = {i for i in IDS if all(truth[i])}
        early = {i for i in IDS if signals[i]}
        late = [fmean(r["reference"] for r in fit) for fit in exam["exam"][:-1]]
        raw = [r["reference"] for r in case["screen"]["cheap"][:-1]]
        counts.update(reversals(dict(enumerate(raw)), late, hits))
        counts.update(cheap=len(early), both=len(hits & early), late=len(hits), cases=1)
        for i in IDS:

            def passed(a):
                def scores(t):
                    return [z["reference"] for z in exam["exam"][t][a::2]]

                x, y = scores(i), scores(-1)
                return all(u > v for u, v in zip(x, y)) and math.fsum(x) >= 0.99 * math.fsum(y)

            if passed(0):
                counts["ordinary"] += 1
                counts["lost"] += int(not passed(1))
        out = {}
        for m in RULES:
            exact = summarize(plan, signals, truth, m, receipt[m])
            out[m] = {**exact, **work(m, case, exam)}
        groups[key.rsplit("/", 1)[0]].append(out)
    require(
        sorted(groups) == list(TASKS) and all(len(rows) == 6 for rows in groups.values()),
        "incomplete population",
    )
    means = {
        task: {m: {f: fmean(r[m][f] for r in rows) for f in rows[0][m]} for m in RULES}
        for task, rows in groups.items()
    }

    def avg(names):
        return {
            m: {f: fmean(means[t][m][f] for t in names) for f in means[names[0]][m]} for m in RULES
        }

    rng = np.random.default_rng(240501)
    boot = rng.integers(0, len(TASKS), size=(20000, len(TASKS)))

    def intervals(contrasts):
        matrix = np.array(
            [[means[t][a]["hits"] - means[t][b]["hits"] for a, b in contrasts] for t in TASKS]
        )
        return {
            a + " vs " + b: r
            for (a, b), r in zip(contrasts, paired(matrix, boot, 0.95), strict=True)
        }

    return dict(
        primary=intervals(PRIMARY),
        secondary=intervals(SECONDARY),
        totals=dict(counts),
        overall=avg(TASKS),
        tables=avg([n for n in TASKS if n not in SERIES]),
        series=avg(sorted(SERIES)),
        tasks=means,
        costs=costs,
        logical=BILL * len(RULES) * counts["cases"],
        bill=BILL,
    )
