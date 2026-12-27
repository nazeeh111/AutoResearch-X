"""Minimax retesting when every required check must pass. No outcome model."""

from dataclasses import dataclass
from fractions import Fraction
from functools import cached_property, lru_cache
from math import comb
from secrets import randbelow

from .common import check
from .rescue import _last


@lru_cache(maxsize=4096)
def _ways(losers, checks, room):
    """Count vectors in {1,...,checks}^losers whose sum fits in room."""
    if room < losers:
        return 0
    if room >= losers * checks:
        return checks**losers
    return sum(
        (-1) ** j * comb(losers, j) * comb(room - j * checks, losers)
        for j in range((room - losers) // checks + 1)
    )


def _tail(n, checks, budget, protected, total, seen):
    """Worst probability of seeing at most 'seen' complete passes.

    Put the winners last. Each loser fails exactly one randomly placed check.
    To see winner y+1 we pay for y+1 full passes and the preceding losers.
    """
    q = seen + 1
    room = budget - q * checks
    if total < q or room < 0:
        return Fraction(1)
    r = n - protected
    forced = max(0, total - r)
    if forced >= q:
        return Fraction(0)
    # j-th winner in the randomly ordered tail. b tail losers precede it.
    j, k = q - forced, total - forced
    denominator = comb(r, k) * checks ** (n - total)
    success = 0
    for b in range(r - k + 1):
        losers = protected - forced + b
        if losers > room:
            break
        count = comb(j + b - 1, b) * comb(r - j - b, k - j)
        success += count * _ways(losers, checks, room) * checks ** (n - total - losers)
    return 1 - Fraction(success, denominator)


@dataclass(frozen=True)
class SequentialAudit:
    """Audit any ranked pool at a hard cap on equally priced, necessary checks.

    Fix every paired outcome before randomization. Each success needs all
    checks. Missing evidence must interrupt the audit. The probability is over
    one draw of candidate and check orders. See docs/rescue.md for assumptions.
    """

    size: int
    checks: int
    misses: int
    budget: int | None = None
    risk: Fraction = Fraction(1, 20)

    def __post_init__(self):
        n, k, m = self.size, self.checks, self.misses
        check(
            all(type(v) is int for v in (n, k, m)) and 1 <= m <= n and k >= 1,
            "invalid pool or checks",
        )
        try:
            risk = Fraction(str(self.risk))
        except (ValueError, ZeroDivisionError) as exc:
            raise ValueError("invalid risk") from exc
        check(0 < risk < 1, "risk must lie strictly between zero and one")
        object.__setattr__(self, "risk", risk)
        if self.budget is None:
            object.__setattr__(self, "budget", self.minimum)
        check(type(self.budget) is int and self.budget <= k * n, "invalid check budget")
        check(self.budget >= self.minimum, f"need at least {self.minimum} paired checks")

    @cached_property
    def minimum(self):
        """Smallest feasible check budget, including among adaptive strategies."""
        n, k, m = self.size, self.checks, self.misses

        def inadequate(b):
            return _tail(n, k, b, 0, m, 0) > self.risk

        return 1 + _last(k - 1, k * (n - m + 1) - 1, inadequate)

    @cached_property
    def protected(self):
        """Maximum number of top ranks guaranteed complete decisions."""

        def feasible(h):
            return _tail(self.size, self.checks, self.budget, h, self.misses, 0) <= self.risk

        return _last(0, self.budget // self.checks, feasible)

    def lower_tail(self, total, seen):
        check(type(total) is int and 0 <= total <= self.size, "invalid total")
        check(
            type(seen) is int and 0 <= seen <= self.budget // self.checks, "invalid observed count"
        )
        return _tail(self.size, self.checks, self.budget, self.protected, total, seen)

    def upper(self, seen):
        """Upper confidence bound on the original number of qualifying candidates."""
        self.lower_tail(self.size, seen)
        return _last(seen, self.size, lambda k: self.lower_tail(k, seen) > self.risk)

    def describe(self):
        return dict(
            size=self.size,
            checks=self.checks,
            misses=self.misses,
            risk=str(self.risk),
            budget=self.budget,
            minimum_checks=self.minimum,
            protected=self.protected,
            worst_case_miss=str(self.lower_tail(self.misses, 0)),
            upper_if_none=self.upper(0),
        )

    def _draw(self, below):
        def shuffle(values):
            a = list(values)
            for j in range(len(a) - 1, 0, -1):
                r = below(j + 1)
                check(type(r) is int and 0 <= r <= j, "invalid shuffle")
                a[j], a[r] = a[r], a[j]
            return a

        h = self.protected
        order = [*range(h), *shuffle(range(h, self.size))]
        return order, [shuffle(range(self.checks)) for _ in order]

    def _run(self, draw, passes):
        order, tests = draw
        used = 0
        wins, failed = [], []
        for i in order:
            if self.budget - used < self.checks:
                break
            for j in tests[i]:
                ok = passes(i, j)
                check(type(ok) is bool, "a missing comparison is not a failed test")
                used += 1
                if not ok:
                    failed.append(i)
                    break
            else:
                wins.append(i)
        left = self.size - len(wins) - len(failed)
        return dict(
            qualified=wins,
            failed=failed,
            unresolved=left,
            used=used,
            budget=self.budget,
            remaining_upper=min(left, max(0, self.upper(len(wins)) - len(wins))),
        )

    def run(self, passes):
        """Call passes(rank, check) for only the authorized pairs, both zero-based."""
        return self._run(self._draw(randbelow), passes)
