"""Fixed reservation scenarios computed from complete, recorded decision times."""

from __future__ import annotations

from pathlib import Path

from .common import check, number, read
from .metrics import analyze, interval


def scenario(plan, results, *, seconds=None, hourly_usd=None, proposal_usd=None):
    """Charge every campaign the same slot, including idle time and unused calls.

    A shorter slot can only remove completed decisions. It cannot revise an
    observed trajectory, create additional trials or move a decision earlier.
    """
    b = plan["budget"]
    horizon = b["seconds"] if seconds is None else seconds
    price = b["hourly_usd"] if hourly_usd is None else hourly_usd
    fee = b["proposal_usd"] if proposal_usd is None else proposal_usd
    check(number(horizon, 1e-9, b["seconds"]), "choose a deadline within the recorded ceiling")
    check(number(price, 0, 1e7) and number(fee, 0, 1e7), "negative or invalid rate")
    booked = horizon * price / 3600 + b["search"] * fee
    cells = {}
    for r in results["campaigns"]:
        active = r["cost"]["wall_s"]
        ready = "quality" in r and active <= horizon
        hit = ready and r["time_to_target_s"] is not None
        cells[r["method"], r["block"]] = {
            "complete": int(ready),
            "target": int(hit),
            "gain": r["gain"] if ready else 0.0,
            "time_to_hit": active if hit else None,
            "wait": active if hit else horizon,
        }
    by_method = {}
    for name in results["methods"]:
        group = [v for (m, _), v in cells.items() if m == name]
        hits = [r["time_to_hit"] for r in group if r["target"]]
        gains = [r["gain"] for r in group]
        by_method[name] = {
            "campaigns": len(group),
            "verified": sum(r["complete"] for r in group),
            "hits": len(hits),
            "target_rate": interval([r["target"] for r in group]),
            "conditional_time_s": interval(hits),
            "capped_wait_s": interval([r["wait"] for r in group]),
            "deployed_gain": interval(gains),
            "gain_per_reserved_usd": interval([g / booked for g in gains]) if booked else None,
        }
    comparisons = {}
    for key in results["effects"]:
        a, b = key.split("-")
        paired = [(v, cells[b, i]) for (m, i), v in cells.items() if m == a and (b, i) in cells]
        comparisons[key] = {
            field: interval([x[field] - y[field] for x, y in paired])
            for field in ("gain", "target", "wait")
        }
    return {
        "simulation": True,
        "seconds": horizon,
        "hourly_usd": price,
        "proposal_usd": fee,
        "reserved_calls": plan["budget"]["search"],
        "reservation_usd": booked,
        "methods": by_method,
        "effects": comparisons,
    }


def price(study, *, seconds=None, hourly_usd=None, proposal_usd=None):
    """Model an equal reservation. The recorded ledger and measured bills remain unchanged."""
    plan = read(Path(study) / "study.json")["plan"]
    return scenario(
        plan, analyze(study), seconds=seconds, hourly_usd=hourly_usd, proposal_usd=proposal_usd
    )
