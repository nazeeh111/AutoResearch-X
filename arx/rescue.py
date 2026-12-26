"""Prioritize a frozen list while limiting the risk of missing a group of winners.

The list and the paired test must be fixed before drawing. Probability here is
over a single draw, for arbitrary fixed outcomes. See docs/rescue.md.
"""

from dataclasses import dataclass
from fractions import Fraction
from math import comb
from secrets import randbelow

from .common import check


def _last(lo, hi, valid):
    """Last true integer in a nonempty monotone prefix, including the endpoints."""
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if valid(mid):
            lo = mid
        else:
            hi = mid - 1
    return lo


@dataclass(frozen=True)
class RescueDesign:
    """A distribution on fixed-size subsets of a prioritized list.

    If at least 'misses' candidates qualify, a completed audit sees none
    with probability at most 'risk'. The ranking may be entirely wrong.
    """

    size: int
    slots: int
    misses: int
    risk: Fraction = Fraction(1, 20)

    def __post_init__(self):
        n, t, m = self.size, self.slots, self.misses
        check(all(type(x) is int for x in (n, t, m)) and 1 <= m <= n, "invalid size or miss count")
        check(1 <= t <= n, "slots must be between one and the pool size")
        a = Fraction(str(self.risk))
        check(0 < a < 1, "risk must lie strictly between zero and one")
        object.__setattr__(self, "risk", a)
        need = self.minimum
        check(t >= need, f"need at least {need} slots for this risk and miss count")

    @property
    def minimum(self):
        """Smallest fixed audit size that can meet this risk even without priorities."""
        n, m = self.size, self.misses
        limit = self.risk * comb(n, m)
        return n - _last(0, n, lambda u: comb(u, m) <= limit)

    @property
    def mixture(self):
        """Exact (protected prefix length, probability) pairs. At most two."""
        n, t, m = self.size, self.slots, self.misses
        ways = comb(n - t, m)
        if not ways:
            return ((t, Fraction(1)),)

        def risk(h):
            return Fraction(ways, comb(n - h, m))

        h = _last(0, t, lambda x: risk(x) <= self.risk)
        low = risk(h)
        if low == self.risk:
            return ((h, Fraction(1)),)
        q = (self.risk - low) / (risk(h + 1) - low)
        return ((h, 1 - q), (h + 1, q))

    def draw(self, below=randbelow):
        """Return sorted zero-based ranks. 'below' is for replay or controlled trials."""
        mix = self.mixture
        h, p = mix[0]

        def roll(n):
            r = below(n)
            check(type(r) is int and 0 <= r < n, "invalid lottery draw")
            return r

        if len(mix) == 2 and roll(p.denominator) >= p.numerator:
            h += 1
        # Floyd's uniform sample, without replacement, from [h, size).
        selected = set()
        for j in range(self.size - self.slots + h, self.size):
            i = h + roll(j - h + 1)
            selected.add(j if i in selected else i)
        return [*range(h), *sorted(selected)]

    def lower_tail(self, total, seen):
        """Largest P(sample hits <= seen) over all placements of 'total' winners."""
        n, t = self.size, self.slots
        check(type(total) is int and 0 <= total <= n, "invalid population count")
        check(type(seen) is int and 0 <= seen <= t, "invalid sample count")
        if seen >= total:
            return Fraction(1)
        if total - seen > n - t:
            return Fraction(0)
        # Placing all winners last attains the maximum in every mixture component.
        answer = Fraction(0)
        for h, weight in self.mixture:
            sure = max(0, total - (n - h))
            k = total - sure
            a, b = n - h - k, t - h
            numer = sum(
                comb(k, x) * comb(a, b - x)
                for x in range(max(0, b - a), min(seen - sure, k, b) + 1)
            )
            answer += weight * Fraction(numer, comb(n - h, b))
        return answer

    def upper(self, seen):
        """One-sided upper confidence bound on total winners from the original sample."""
        check(type(seen) is int and 0 <= seen <= self.slots, "invalid sample count")
        return _last(seen, self.size, lambda k: self.lower_tail(k, seen) > self.risk)

    def describe(self):
        return {
            "size": self.size,
            "slots": self.slots,
            "misses": self.misses,
            "risk": str(self.risk),
            "minimum_slots": self.minimum,
            "prefix_lottery": [[h, str(p)] for h, p in self.mixture],
            "worst_case_miss": str(self.lower_tail(self.misses, 0)),
            "upper_if_none": self.upper(0),
        }


def audit_rejects(design, checks, passes, *, reclaim=True):
    """Draw once, then assess fixed required comparisons in budget.

    'passes(rank, check)' must return a bool for the requested pair. Indices are
    zero-based. Use the journal CLI for interrupted or externally executed runs.
    """
    sample = design.draw()
    return {"sample": sample, **_assess(design, sample, checks, passes, reclaim=reclaim)}


def _assess(design, sample, checks, passes, *, reclaim=True):
    """Assess a drawn committee, then offer whole tests to unfunded ranks in order.

    Ranks are zero-based in the original priority list. The authorized assessor
    may only answer the requested (rank, check) with a Boolean. A missing result
    must interrupt the audit. This function cannot promote an edit.
    """
    n, t = design.size, design.slots
    sample = list(sample)
    check(
        len(sample) == t
        and all(type(i) is int and 0 <= i < n for i in sample)
        and sample == sorted(set(sample)),
        "invalid audit sample",
    )
    check(type(checks) is int and checks >= 1 and type(reclaim) is bool, "invalid checks or mode")
    budget = t * checks
    selected = set(sample)
    order = sample + [i for i in range(n) if i not in selected]
    wins, failed = [], []
    used = 0
    for i in order:
        if budget - used < checks:
            break
        ok = True
        for j in range(checks):
            value = passes(i, j)
            check(type(value) is bool, "a missing comparison is not a failed test")
            used += 1
            ok = ok and value
            if reclaim and not ok:
                break
        (wins if ok else failed).append(i)
    hits = len(selected.intersection(wins))
    unresolved = n - len(wins) - len(failed)
    return {
        "qualified": wins,
        "failed": failed,
        "unresolved": unresolved,
        "budget": budget,
        "used": used,
        "sample_hits": hits,
        "remaining_upper": min(unresolved, max(0, design.upper(hits) - len(wins))),
    }
