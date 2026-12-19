"""A development-only reliability screen. It never opens freeze or evaluation files."""

from __future__ import annotations

import itertools
import statistics
from pathlib import Path

from .common import check, digest, read
from .contract import gain, validate
from .ledger import Ledger
from .memory import verify_bank
from .policy import forecast
from .provenance import engine
from .study import prior_rows


def reliability(plan, bank):
    """Score held-out orderings, grouping exact recipe repeats to avoid leakage."""
    by_recipe = {}
    for record in bank:
        check(record["split"] == "dev", "test labels cannot calibrate retrieval")
        by_recipe.setdefault(digest(record["recipe"]), []).append(record)
    unique = []
    for group in by_recipe.values():
        unique.append(
            {
                **group[0],
                "short": statistics.fmean(r["short"] for r in group),
                "score": statistics.fmean(r["score"] for r in group),
            }
        )
    # Bound diagnostic latency for custom studies, independently of final quality.
    cases = unique[:32]
    points = []
    ties = flips = 0
    for i, j in itertools.combinations(range(len(cases)), 2):
        pool = [r for k, r in enumerate(cases) if k not in (i, j)]
        a, b = cases[i], cases[j]
        future = gain(plan, b["score"], a["score"])
        if not future:
            ties += 1
            continue
        early = gain(plan, b["short"], a["short"])

        def retrieval(r, used):
            return forecast(plan, r["recipe"], pool, gain(plan, 0, r["short"]) if used else None)

        before = retrieval(a, False) - retrieval(b, False)
        corrected = retrieval(a, True) - retrieval(b, True)

        def hit(x):
            return 0.5 if x == 0 else float(x * future > 0)

        flips += int(early * future < 0)
        points.append((i, j, hit(early), hit(before), hit(corrected)))

    def rates(values):
        if not values:
            return None
        return tuple(statistics.fmean(v[k] for v in values) for k in (2, 3, 4))

    def lifts(values):
        r = rates(values)
        return (r[1] - 0.5, r[2] - r[0]) if r else (0.0, 0.0)

    deletions = [lifts([p for p in points if k not in p[:2]]) for k in range(len(cases))]
    minimum = [min((pair[k] for pair in deletions), default=0.0) for k in (0, 1)]
    baseline, raw, adjusted = rates(points) or (None, None, None)
    usable = len(cases) >= 8 and len(points) >= 15 and min(minimum) > 0
    return {
        "observations": len(bank),
        "distinct_recipes": len(unique),
        "used": len(cases),
        "pairs": len(points),
        "future_ties": ties,
        "order_reversals": flips,
        "short_accuracy": baseline,
        "prior_accuracy": raw,
        "corrected_accuracy": adjusted,
        "worst_drop_one_lifts": minimum,
        "suggested_policy": "arx" if usable else "schedule",
        "scope": "Development horizons only. Heuristic screen, not a guarantee.",
    }


def advise(root):
    root = Path(root)
    header = read(root / "study.json")
    engine(header)
    validate(header["plan"], header["base"]["recipe"])
    log = Ledger(root, "history", digest(header))
    original = header.get(
        "reuse", {"origin": digest(header), "head": log.head, "seed": header["seed"]}
    )
    verify_bank(header, original, log.rows)
    return {"prior_head": log.head, **reliability(header["plan"], prior_rows(log))}
