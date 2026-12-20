"""Count reversals only on comparable, measured pairs. Never impute an outcome."""

from collections import Counter, defaultdict
from itertools import combinations
from statistics import fmean

from study.check import assess, require, victories


def reversals(early, late, hits):
    """Explicit ties. Compare higher-is-better scores at both endpoints."""
    out = Counter(pairs=0, tied=0, reversed=0, discordant_hits=0, hit_pairs=0)
    for i, j in combinations(early, 2):
        out["pairs"] += 1
        x, y = early[i] - early[j], late[i] - late[j]
        if x == 0 or y == 0:
            out["tied"] += 1
        elif (x < 0) != (y < 0):
            out["reversed"] += 1
        if (i in hits) != (j in hits) and x != 0:
            out["hit_pairs"] += 1
            out["discordant_hits"] += int((i in hits) != (x > 0))
    return out


def count(case, outcome):
    """One aligned row per slate for the audited population and each original policy."""
    fresh = "live" in case
    arms = case["arms"]
    source = case["live"] if fresh else case["prefix"]
    hits = assess(case, outcome)
    first = arms["exchange"]["events"][0]
    cohort = first["ranked"][:32] if first["at"] == 0 else first["ranked"]
    early = {i: source["quality"][i][0] for i in cohort}
    lost, helped, failed, strict = set(), set(), set(), set()
    if fresh:
        fits = outcome["fits"]
        require(set(fits) == {str(i) for i in range(-1, 48)}, "incomplete census")
        late = [fmean(row["reference"] for row in fits[str(j)]) for j in range(48)]
        for j in range(48):
            _, d = victories(fits, j)
            if min(d[:3]) > 0:
                if min(d[3:]) <= 0:
                    lost.add(j)
                if min(d[3:]) < 0:
                    strict.add(j)
            else:
                failed.add(j)
                if min(d[3:]) > 0:
                    helped.add(j)
    else:
        late = outcome["endpoint"]
    tested = set().union(*(row["selected"] for row in arms.values()))
    total = reversals(early, late, hits)
    total.update(
        eligible=len(hits),
        slates=1,
        unseen_by_all=len(hits - tested),
        hidden_slates=bool(hits - tested),
        union=len(tested),
        empty=not hits,
    )
    if fresh:
        total.update(
            original_sweep=48 - len(failed),
            lost_transfer=len(lost),
            strict_loss=len(strict),
            gained_transfer=len(helped),
        )
    per_policy = {}
    for name, row in arms.items():
        ids = set(row["selected"])
        paid = row["ledger"]["levels"]
        r = Counter(
            found=len(ids & hits),
            missed=len(hits - ids),
            slots=len(ids),
            missed_all=bool(hits and not hits & ids),
            unseen_hits=sum(paid[i] == 0 for i in hits),
            dropped_early=sum(paid[i] <= 1 for i in hits - ids),
        )
        if fresh:
            r.update(
                original_sweep=len(ids - failed),
                lost_transfer=len(ids & lost),
                strict_loss=len(ids & strict),
                gained_transfer=len(ids & helped),
            )
        per_policy[name] = r
    return total, per_policy


def population(cases, rows):
    total = Counter()
    methods = defaultdict(Counter)
    for key, case in cases.items():
        data, each = count(case, rows[key])
        total.update(data)
        for n, r in each.items():
            methods[n].update(r)
    return {"total": dict(total), "methods": {k: dict(v) for k, v in methods.items()}}
