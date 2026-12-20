"""Fit a small Exchange model from complete, earlier campaigns (optional NumPy)."""

from dataclasses import asdict, dataclass
from math import isfinite

from .exchange import Budget, Observation, descriptors, features, forecast


@dataclass(frozen=True)
class History:
    """A historical slate with complete prefixes and binary outcomes.

    Use a stable key for every trial so that reuse between the two banks is caught.
    Only labels from past training or validation observations may be used.
    """

    keys: tuple[str, ...]
    curves: tuple[tuple[float, ...], ...]
    hits: tuple[bool, ...]
    attributes: tuple[tuple[float, ...], ...] = ()
    costs: tuple[tuple[float, ...], ...] = ()


def _logistic(x, y):
    import numpy as np

    x, y = np.asarray(x), np.asarray(y, dtype=float)
    # A fixed mean-loss penalty is invariant to duplicating the calibration file.
    penalty = len(y) * 0.0015
    beta = np.zeros(x.shape[1])
    reg = np.eye(len(beta)) * penalty
    reg[0, 0] = 0.001
    for _ in range(25):
        p = 1 / (1 + np.exp(-np.clip(x @ beta, -32, 32)))
        step = np.linalg.solve((x.T * (p * (1 - p))) @ x + reg, x.T @ (p - y) + reg @ beta)
        beta -= step
        if abs(step).max() < 1e-8:
            break
    if not np.isfinite(beta).all():
        raise ValueError("could not fit forecast")
    return [round(float(v), 10) for v in beta]


def _frame(history, state, t):
    ids, context = state
    rows = [context[i] for i in ids]
    observations = [
        Observation(history.curves[i][:t], history.costs[i][t - 1] if history.costs and t else t)
        for i in ids
    ]
    return observations, rows


def _rollout(model, bank, budget, *, train):
    widths = budget.widths()
    states = [
        (list(range(budget.size)), descriptors(h.attributes or [()] * budget.size)) for h in bank
    ]
    records = [[] for _ in bank]
    for stage, t in enumerate((budget.opening, *budget.checkpoints)):
        frames = [_frame(h, s, t) for h, s in zip(bank, states)]
        if train:
            x, y = [], []
            for h, (ids, _), (batch, rows) in zip(bank, states, frames):
                x.extend(features([o.curve for o in batch], rows))
                y.extend(h.hits[i] for i in ids)
            model["weights"][str(t)] = _logistic(x, y)
        for rec, (ids, _), (batch, rows) in zip(records, states, frames):
            _, values = forecast(model, batch, rows)
            ranked = sorted(range(len(ids)), key=lambda i: (-values[i], ids[i]))
            order = [ids[k] for k in ranked]
            if stage == 1:
                order = budget.reopen(order, rec[0])
            rec.append(order)
            if stage + 1 < len(widths):
                ids[:] = order[: widths[stage + 1]]
    return records


def _retention(traces, bank, budget):
    """Estimate retention given a hit. Smooth across adjacent ranks and turnover."""
    result = []
    for a, n in enumerate(budget.widths()[1:]):
        if a == 0:
            n += budget.audits
        slots = budget.slots - a
        table = []
        for b in range(a + 1, len(budget.checkpoints)):
            # Fit the two endpoints of a linear interpolation using soft bins.
            won = [[0.0] * n for _ in range(2)]
            seen = [[0.0] * n for _ in range(2)]
            for trace, h in zip(traces, bank):
                order = trace[a + 1]
                turnover = len(set(order[:slots]) - set(trace[a][:slots])) / slots
                final = set(trace[b + 1][: budget.slots - b])
                for rank, i in enumerate(order):
                    if h.hits[i]:
                        for j, weight in enumerate((1 - turnover, turnover)):
                            seen[j][rank] += weight
                            won[j][rank] += weight * (i in final)
            prob = []
            for v, count in zip(won, seen):

                def smooth(row, k):
                    return 2 * row[k] + (row[k - 1] if k else 0) + (row[k + 1] if k + 1 < n else 0)

                # A small prior favors the current order in thin strata. An arm
                # outside the next paid cohort has exactly zero chance of selection.
                prob.append(
                    [
                        round(
                            (smooth(v, k) + 2 * (k < budget.slots - b)) / (smooth(count, k) + 2), 8
                        )
                        if k < budget.widths()[a + 2]
                        else 0.0
                        for k in range(n)
                    ]
                )
            table.append(prob)
        result.append(table)
    return result


def fit(budget: Budget, train, audit, *, price=0.0):
    """Fit quality odds, then estimate reversals on a disjoint validation bank.

    price=0 buys equal training units. A positive value subtracts price times
    log(observed cumulative cost) from the priority, with unit-invariant ordering.
    """
    train, audit = list(train), list(audit)
    if not train or not audit or not isfinite(price) or price < 0:
        raise ValueError("need two nonempty banks and a finite nonnegative price")
    dims = len(train[0].attributes[0]) if train[0].attributes else 0
    size = budget.size
    for h in train + audit:
        if (
            len(h.curves) != size
            or len(h.hits) != size
            or len(h.keys) != size
            or len(set(h.keys)) != size
            or not all(type(v) is bool for v in h.hits)
            or (h.attributes and len(h.attributes) != size)
            or (dims and not h.attributes)
            or any(len(row) != dims or not all(map(isfinite, row)) for row in h.attributes)
            or (h.costs and len(h.costs) != size)
            or any(any(x <= 0 or x > y for x, y in zip(row, row[1:])) for row in h.costs)
            or any(
                len(c) < budget.checkpoints[-1] or not all(map(isfinite, c))
                for c in (*h.curves, *h.costs)
            )
        ):
            raise ValueError("incomplete or invalid historical slate")
    if {k for h in train for k in h.keys} & {k for h in audit for k in h.keys}:
        raise ValueError("training and audit histories must be disjoint")
    model = {"budget": asdict(budget), "dimensions": dims, "price": price, "weights": {}}
    _rollout(model, train, budget, train=True)
    orders = _rollout(model, audit, budget, train=False)
    model["retention"] = _retention(orders, audit, budget)
    return model
