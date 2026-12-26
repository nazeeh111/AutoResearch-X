"""Compare exact coverage with every outcome assignment, independent of the implementation."""

from collections import Counter
from fractions import Fraction
from itertools import combinations, product
from math import comb

import pytest

from arx.rescue import RescueDesign


def subsets(n, t, mixture):
    for h, p in mixture:
        for tail in combinations(range(h, n), t - h):
            yield (*range(h), *tail), p / comb(n - h, t - h)


def test_distribution_and_upper_bound_against_every_placement():
    for n in range(2, 8):
        for t in range(1, n + 1):
            for m in range(1, n + 1):
                for alpha in (Fraction(1, 20), Fraction(1, 3)):
                    if comb(n - t, m) > alpha * comb(n, m):
                        with pytest.raises(ValueError, match="need at least"):
                            RescueDesign(n, t, m, alpha)
                        continue
                    d = RescueDesign(n, t, m, alpha)
                    assert d.minimum <= t and d.upper(0) < m
                    cases = list(subsets(n, t, d.mixture))
                    assert sum(p for _, p in cases) == 1
                    bounds = [d.upper(y) for y in range(t + 1)]
                    assert bounds == sorted(bounds)
                    for k in range(n + 1):
                        maxima = [Fraction(0)] * (t + 1)
                        for hits in combinations(range(n), k):
                            pmf = Counter()
                            for sample, p in cases:
                                pmf[len(set(hits).intersection(sample))] += p
                            assert sum(p for y, p in pmf.items() if bounds[y] < k) <= alpha
                            cdf = 0
                            for y in range(t + 1):
                                cdf += pmf[y]
                                maxima[y] = max(cdf, maxima[y])
                        assert maxima == [d.lower_tail(k, y) for y in range(t + 1)]


def test_draw_including_boundary_randomization_is_exact():
    d = RescueDesign(6, 3, 2, Fraction(2, 5))
    expected, actual = Counter(), Counter()
    for subset, p in subsets(6, 3, d.mixture):
        expected[subset] += p

    def visit(prefix, prob):
        stream = iter(prefix)

        def below(n):
            try:
                return next(stream)
            except StopIteration as e:
                raise IndexError(n) from e

        try:
            draw = d.draw(below)
        except IndexError as e:
            n = e.args[0]
            for i in range(n):
                visit([*prefix, i], prob / n)
        else:
            actual[tuple(draw)] += prob

    visit([], Fraction(1))
    assert actual == expected and len(d.mixture) == 2


def test_frontier_beats_every_other_feasible_two_prefix_mix_for_every_rank_cut():
    n, t, m = 20, 10, 5
    d = RescueDesign(n, t, m)
    assert d.mixture == ((3, Fraction(34, 75)), (4, Fraction(41, 75)))

    def reward(h, cut):
        return min(h, cut) + Fraction((t - h) * max(0, cut - h), n - h)

    def miss(h):
        return Fraction(comb(n - t, m), comb(n - h, m))

    for cut in range(1, n + 1):
        best = sum(p * reward(h, cut) for h, p in d.mixture)
        for a, b in product(range(t + 1), repeat=2):
            if miss(a) <= d.risk < miss(b):
                p = (d.risk - miss(a)) / (miss(b) - miss(a))
                assert (1 - p) * reward(a, cut) + p * reward(b, cut) <= best


def test_edges_and_unfunded_assurance():
    with pytest.raises(ValueError, match="at least 97"):
        RescueDesign(102, 96, 1)
    d = RescueDesign(102, 97, 1)
    assert d.minimum == 97
    assert d.upper(0) == 0
    for params in [(True, 1, 1), (5, 0, 1), (4, 5, 2), (4, 3, 0), (5, 4, 3, 1)]:
        with pytest.raises(ValueError):
            RescueDesign(*params)
    assert RescueDesign(8, 8, 1).upper(3) == 3
    with pytest.raises(ValueError, match="lottery"):
        RescueDesign(8, 5, 3, Fraction(1, 4)).draw(lambda n: n)
