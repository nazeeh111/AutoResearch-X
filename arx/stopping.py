"""Conditional hit retention when the next funding decision is itself adaptive."""

from __future__ import annotations

import copy

from .exchange import Observation, options, plan_of, race


def _bank(model, histories):
    """Full validation histories are available only at fitting time."""
    last = len(plan_of(model).checkpoints) - 1
    states = []
    for h in histories:

        def observe(i, start, t):
            return Observation(h.curves[i][:t], h.costs[i][t - 1] if h.costs else t)

        result = race(model, observe, attributes=h.attributes or None, freeze_at=last)
        states.append(result["events"][1:])
    return states


def _conditional(hit, kept, turnover, width, slots):
    """Use the same two strata, rank kernel and two pseudo-counts as the fixed-depth fit."""
    import numpy as np

    weights = np.stack((1 - turnover, turnover))

    def aggregate(x):
        totals = weights @ x.astype(float)
        return (
            2 * totals
            + np.pad(totals[:, 1:], ((0, 0), (0, 1)))
            + np.pad(totals[:, :-1], ((0, 0), (1, 0)))
        )

    counts = aggregate(hit)
    retained = aggregate(hit & kept)
    q = (retained + 2 * (np.arange(hit.shape[1]) < slots)) / (counts + 2)
    q[:, width:] = 0
    return q.round(8).tolist()


def backward(model, histories):
    """Replace fixed-horizon comparisons by a single stopping decision per cut.

    Supply a complete historical audit bank disjoint from the quality fit.
    The returned model works with race() and next_action() without extra
    measurements. The lone alternative at each cut includes later replanning.
    """
    import numpy as np

    histories = list(histories)
    if not histories:
        raise ValueError("need complete earlier slates")
    b = plan_of(model)
    result = copy.deepcopy(model)
    states = _bank(model, histories)
    labels = np.array([h.hits for h in histories], dtype=bool)
    if labels.shape != (len(histories), b.size):
        raise ValueError("historical label shape")
    n = len(b.checkpoints)
    for j in reversed(range(n)):
        events = [trace[j] for trace in states]
        rank = np.asarray([step["ranked"] for step in events])
        slots = b.slots - j
        now = np.zeros_like(labels)
        np.put_along_axis(now, rank[:, :slots], True, axis=1)
        if j == n - 1:
            future = now
            continue
        y = np.take_along_axis(labels, rank, axis=1)
        keep = np.take_along_axis(future, rank, axis=1)
        churn = np.array([step["turnover"] for step in events])
        result["retention"][j] = [_conditional(y, keep, churn, b.widths()[j + 2], slots - 1)]
        # Carry the actual membership of the chosen downstream slate. The
        # objective counts distinct confirmed hits, irrespective of rank.
        for i, event in enumerate(events):
            choice = options(result, j, event["p"], event["turnover"])[1]
            if choice["net"] <= 0:
                future[i] = now[i]
    result["continuation"] = "adaptive"
    return result
