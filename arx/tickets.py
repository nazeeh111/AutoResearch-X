"""JSON round trips for a scheduler running apart from a trusted evaluator."""

import json
import math
from pathlib import Path

from .exchange import Observation, digest, plan_of, race


def default_model():
    """Curve-only transfer model. Fit a local model when earlier full runs exist."""
    return json.loads(Path(__file__).with_name("priors").joinpath("fresh.json").read_text())


def next_action(history, *, model=None, attributes=None, direction="max"):
    """Request a batch or seal nominations. Persist history in a trusted store.

    Each receipt carries the previous ticket, the requested increments and
    optionally cumulative costs. History contains no assessment results.
    """
    model = model if model is not None else default_model()
    if direction not in ("min", "max") or not isinstance(history, list):
        raise ValueError("expected a direction and a list of batch receipts")
    b = plan_of(model)
    prev = digest([model, attributes, direction])
    pos = 0
    paid = {}

    class Pending(Exception):
        pass

    def accept(batch):
        nonlocal prev, pos
        ticket = digest([prev, batch])
        if pos == len(history):
            work = sum(stop - start for _, start, stop in batch)
            spent = sum(len(o.curve) for o in paid.values())
            raise Pending(
                {
                    "action": "measure",
                    "ticket": ticket,
                    "requests": [{"trial": i, "start": s, "until": t} for i, s, t in batch],
                    "spent": spent,
                    "purchase": work,
                    "remaining_after_purchase": b.total - spent - work,
                }
            )
        entry = history[pos]
        if (
            not isinstance(entry, dict)
            or set(entry) != {"ticket", "results"}
            or entry["ticket"] != ticket
        ):
            raise ValueError(f"wrong ticket at batch {pos}")
        rows = entry["results"]
        if not isinstance(rows, list) or len(rows) != len(batch):
            raise ValueError("missing or extra trial")
        for (i, s, t), r in zip(batch, rows, strict=True):
            if (
                not isinstance(r, dict)
                or set(r) not in ({"trial", "values"}, {"trial", "values", "cost"})
                or type(r["trial"]) is not int
                or r["trial"] != i
            ):
                raise ValueError("unexpected trial or receipt field")
            vals = r["values"]
            cost = r.get("cost", t)
            if (
                not isinstance(vals, list)
                or len(vals) != t - s
                or not all(type(v) in (int, float) and math.isfinite(v) for v in [*vals, cost])
                or (model["price"] and "cost" not in r)
            ):
                raise ValueError("send only the requested new measurements and cumulative cost")
            sign = -1 if direction == "min" else 1
            curve = paid[i].curve if s else ()
            paid[i] = Observation(curve + tuple(sign * v for v in vals), cost)
        prev = digest([prev, entry])
        pos += 1

    try:
        result = race(model, lambda i, start, stop: paid[i], attributes=attributes, on_batch=accept)
    except Pending as p:
        return p.args[0]
    if pos != len(history):
        raise ValueError("unrequested measurements after freeze")
    event = result["events"][-1]
    return {
        "action": "freeze",
        "next": event["action"],
        "reserve": event["reserve"],
        "restarts": b.restarts,
        "horizon": b.horizon,
        "receipt_chain": prev,
        **result,
    }
