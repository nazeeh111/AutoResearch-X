"""Spend a confirmation slot only when recoveries are worth the displaced tests.

A trusted caller buys each requested prefix. The scheduler has no endpoint,
data loader, execution privileges or access to unpurchased observations.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from itertools import groupby
from json import dumps
from math import exp, fsum, isfinite, log, log1p, sqrt
from typing import Callable, Sequence


@dataclass(frozen=True)
class Budget:
    """Prices in identical units of training. Zero restarts means continuation."""

    size: int = 48
    warm: int = 39
    checkpoints: tuple[int, ...] = (2, 5, 10, 20)
    horizon: int = 50
    slots: int = 6
    restarts: int = 0

    def __post_init__(self):
        values = (self.size, self.warm, self.horizon, self.slots, *self.checkpoints)
        if any(type(v) is not int or v <= 0 for v in values):
            raise ValueError("expected positive integer counts")
        if type(self.restarts) is not int or self.restarts < 0:
            raise ValueError("negative or noninteger restart count")
        if (
            not self.checkpoints
            or not len(self.checkpoints) <= self.slots <= self.warm <= self.size
        ):
            raise ValueError("each possible decision must retain a confirmation reserve")
        path = (self.opening, *self.checkpoints, self.horizon)
        if any(a >= b for a, b in zip(path, path[1:])):
            raise ValueError("checkpoints must increase strictly between 1 and the horizon")
        self.widths()

    @property
    def opening(self) -> int:
        # At zero we can see only the proposed attributes.
        return int(self.checkpoints[0] > 1)

    @property
    def audits(self) -> int:
        if self.opening or len(self.checkpoints) < 2:
            return 0
        return (self.reserve(0) - self.reserve(1)) % (self.checkpoints[1] - 1)

    def reopen(self, ranked, previous):
        """Use leftover step credits to start previously rejected proposals."""
        n = self.audits
        if not n:
            return ranked
        cut = self.widths()[2] - n
        return ranked[:cut] + previous[self.warm : self.warm + n] + ranked[cut:]

    def reserve(self, stage: int) -> int:
        fee = self.horizon * self.restarts or (self.horizon - self.checkpoints[stage])
        return (self.slots - stage) * fee

    @property
    def total(self) -> int:
        return (
            self.size * self.opening
            + self.warm * (self.checkpoints[0] - self.opening)
            + self.reserve(0)
        )

    def widths(self) -> tuple[int, ...]:
        sizes = [self.size, self.warm]
        for j, (a, b) in enumerate(zip(self.checkpoints, self.checkpoints[1:])):
            n, remainder = divmod(self.reserve(j) - self.reserve(j + 1), b - a)
            reopened = self.audits if j == 0 else 0
            if (
                remainder != reopened
                or reopened > self.size - self.warm
                or not self.slots - j <= n - reopened <= sizes[-1]
            ):
                raise ValueError("an exchange must buy an integral, affordable set of prefixes")
            sizes.append(n)
        return tuple(sizes)


def ranks(values):
    """Midranks in (0, 1). The ordering of tied inputs conveys no information."""
    result = [0.0] * len(values)
    start = 0
    for _, group in groupby(sorted(range(len(values)), key=values.__getitem__), values.__getitem__):
        indices = list(group)
        for i in indices:
            result[i] = (start + len(indices) / 2) / len(values)
        start += len(indices)
    return result


def descriptors(rows):
    """Scale numerical proposal attributes against the original slate once."""
    columns = [ranks(list(col)) for col in zip(*rows, strict=True)]
    return [tuple(2 * col[i] - 1 for col in columns) for i in range(len(rows))]


def features(curves, context):
    """Scale and translation invariant features of the currently paid cohort."""
    n, t = len(curves), len(curves[0])
    if not t:
        return [(1.0, *r) for r in context]
    last = [c[-1] for c in curves]
    mu = fsum(last) / n
    scale = sqrt(fsum((v - mu) ** 2 for v in last) / n)

    def gaps(values):
        best = max(values)
        return [log1p(12 * (best - v) / scale) if scale else 0.0 for v in values]

    cols = [ranks(last), gaps(last)]
    if t > 1:
        w = max(1, round(t / 5))
        recent = [fsum(c[-w:]) / w for c in curves]
        mean = [fsum(c) / t for c in curves]
        peak = [max(c) for c in curves]
        change = [x - c[t // 2 - 1] for x, c in zip(recent, curves)]
        cols += [
            ranks(mean),
            ranks(change),
            ranks(recent),
            gaps(mean),
            gaps(recent),
            gaps(peak),
            ranks([p - v for p, v in zip(peak, last)]),
        ]
    cols.extend(zip(*context, strict=True))
    centers = [fsum(col) / n for col in cols]
    return [(1.0, *(col[i] - m for col, m in zip(cols, centers))) for i in range(n)]


@dataclass(frozen=True)
class Observation:
    """Cumulative resource cost and a metric prefix. Larger scores are better."""

    curve: tuple[float, ...]
    cost: float


def forecast(model, observations, context):
    xs = features([o.curve for o in observations], context)
    t = len(observations[0].curve)
    w = model["weights"][str(t)]
    logits = [fsum(a * b for a, b in zip(row, w, strict=True)) for row in xs]
    p = [1 / (1 + exp(-max(-40, min(40, z)))) for z in logits]
    order = [z - (model["price"] * log(o.cost) if t else 0.0) for z, o in zip(logits, observations)]
    return p, order


def options(model, stage, probabilities, turnover):
    """Conditional retention of genuine hits. The stopping value is exactly zero."""
    slots = model["budget"]["slots"] - stage
    choices = [{"stage": stage, "recover": 0.0, "lose": 0.0, "net": 0.0}]
    for h, table in enumerate(model["retention"][stage], stage + 1):
        keep = [(1 - turnover) * a + turnover * b for a, b in zip(*table, strict=True)]
        if len(keep) != len(probabilities) or not all(0 <= x <= 1 for x in keep):
            raise ValueError("inconsistent conditional survival table")
        gain = fsum(p * q for p, q in zip(probabilities[slots:], keep[slots:]))
        loss = fsum(p * (1 - q) for p, q in zip(probabilities[:slots], keep[:slots]))
        # A future slate cannot contain more successes than it has slots,
        # even if independent regression errors inflate the fitted sum.
        ceiling = model["budget"]["slots"] - h - fsum(probabilities[:slots])
        choices.append(
            {
                "stage": h,
                "recover": gain,
                "lose": loss,
                "ceiling": ceiling,
                "net": min(gain - loss, ceiling),
            }
        )
    return choices


def plan_of(model):
    return Budget(**{**model["budget"], "checkpoints": tuple(model["budget"]["checkpoints"])})


def digest(value):
    data = dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(data.encode()).hexdigest()


def race(
    model: dict,
    observe: Callable[[int, int, int], Observation],
    *,
    attributes: Sequence[Sequence[float]] | None = None,
    freeze_at: int | None = None,
    score=None,
    on_batch=None,
) -> dict:
    """Run the search only. Return the nomination and its complete decision path.

    observe(index, paid, requested) extends one trial, returning its full prefix.
    on_batch receives the requested (trial, paid, until) triples before dispatch.
    For controls only, freeze_at fixes the stage or score replaces the forecast.
    A fresh confirmation must run outside this function, after the slate is sealed.
    """
    budget = plan_of(model)
    if freeze_at is not None and (
        type(freeze_at) is not int or not 0 <= freeze_at < len(budget.checkpoints)
    ):
        raise ValueError("invalid fixed depth")
    if score is not None and freeze_at is None:
        raise ValueError("a different forecast needs its own calibrated continuation values")
    if attributes is not None and any(not isfinite(x) for row in attributes for x in row):
        raise ValueError("nonfinite proposal descriptor")
    context = descriptors(attributes if attributes is not None else [()] * budget.size)
    if len(context) != budget.size or len(context[0]) != model["dimensions"]:
        raise ValueError("wrong proposal shape for this forecast")
    proposals = list(range(budget.size))
    events, seen, previous = [], {}, []
    paid = 0
    widths = budget.widths()
    prior_measured = set()
    prior = []
    for i, t in enumerate((budget.opening, *budget.checkpoints)):
        stage = i - 1
        batch = []
        if t and on_batch is not None:
            on_batch(tuple((j, len(seen[j].curve) if j in seen else 0, t) for j in proposals))
        for idx in proposals:
            old = seen.get(idx, Observation((), 0))
            if not t:
                batch.append(old)
                continue
            start = len(old.curve)
            o = observe(idx, start, t)
            if (
                not isinstance(o, Observation)
                or type(o.curve) is not tuple
                or len(o.curve) != t
                or o.curve[:start] != old.curve
                or not all(isfinite(y) for y in o.curve)
                or not isfinite(o.cost)
                or o.cost < old.cost
                or o.cost <= 0
            ):
                raise ValueError(f"invalid paid prefix for trial {idx}")
            batch.append(o)
            seen[idx] = o
            paid += t - start
        rows = [context[k] for k in proposals]
        if score is None:
            prob, priority = forecast(model, batch, rows)
        else:
            prob = [0.0] * len(batch)
            priority = score(batch, rows, proposals)
        if len(priority) != len(proposals) or not all(isfinite(z) for z in priority):
            raise ValueError("invalid ordering")
        order = sorted(range(len(proposals)), key=lambda j: (-priority[j], proposals[j]))
        ranked = [proposals[j] for j in order]
        now = [prob[j] for j in order]
        measured = ranked
        if i == 1 and budget.audits:
            ranked = budget.reopen(ranked, previous)
            now = budget.reopen(now, prior)
        event = {
            "at": t,
            "paid": paid,
            "ranked": ranked,
            "p": [round(p, 7) for p in now],
            "measured": round(fsum(o.cost for o in seen.values()), 9),
        }
        events.append(event)
        if i:
            slots = budget.slots - stage
            current = ranked[:slots]
            turnover = len(set(current).difference(previous[:slots])) / slots
            if i == 1 and budget.audits:
                event["reopened_if_funded"] = previous[budget.warm : budget.warm + budget.audits]
            bets = options(model, stage, now, turnover) if score is None else []
            places = {trial: j for j, trial in enumerate(previous)}
            # Only compare trials which were actually ranked at both depths.
            recurring = [j for j in measured if j in prior_measured]
            inversions = sum(
                places[a] > places[b] for j, a in enumerate(recurring) for b in recurring[j + 1 :]
            )
            event.update(
                slots=slots,
                turnover=turnover,
                options=[{k: round(v, 10) for k, v in a.items()} for a in bets],
                reversals=inversions,
                reserve=budget.reserve(stage),
            )
            if paid + budget.reserve(stage) != budget.total:
                raise ValueError("unbalanced confirmation reserve")
            stop = (
                stage == freeze_at
                if freeze_at is not None
                else max(bets, key=lambda a: a["net"])["stage"] == stage
            )
            if stop:
                event["action"] = "replicate" if budget.restarts else "finish"
                break
            event.update(action="challenge", challengers=ranked[slots : widths[i + 1]])
        else:
            event["action"] = "explore"
        prior_measured = set(measured)
        prior = now
        previous, proposals = ranked, ranked[: widths[i + 1]]
    result = {
        "budget": asdict(budget),
        "model": digest(model),
        "stage": stage,
        "selected": current,
        "events": events,
        "observations": digest({str(j): [o.curve, o.cost] for j, o in seen.items()}),
    }
    return {**result, "seal": digest(result)}
