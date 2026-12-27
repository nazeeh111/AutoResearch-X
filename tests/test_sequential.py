"""Compare to unrestricted query trees, then to every binary label matrix."""

from collections import Counter
from fractions import Fraction
from functools import cache
from itertools import combinations, permutations, product
from math import prod

import pytest

from arx.sequential import SequentialAudit, _tail


@cache
def worlds(r, m):
    # In the hard population there are m all-pass rows. Each other row has one
    # failure among its r[i] remaining checks. Count compatible matrices.
    return sum(prod(losers) for losers in combinations(r, len(r) - m)) if 0 <= m <= len(r) else 0


@cache
def best(r, m, b, q):
    """Maximum count of matrices on which *any* adaptive policy earns q hits."""
    if q <= 0:
        return worlds(r, m)
    if not r or b == 0 or not 0 < q <= m <= len(r):
        return 0

    # All remaining columns within a row are exchangeable under this prior.
    # No restriction on which row is touched after each answer.
    def probe(i):
        rest = r[:i] + r[i + 1 :]
        failed = best(rest, m, b - 1, q)
        if r[i] == 1:
            return failed + best(rest, m - 1, b - 1, q - 1)
        return failed + best(tuple(sorted((*rest, r[i] - 1))), m, b - 1, q)

    return max(probe(i) for i in range(len(r)))


def test_minimax_against_exhaustive_query_tree_optimization():
    for n, k in product(range(1, 8), range(1, 5)):
        r = (k,) * n
        for m in range(1, n + 1):
            for b, q in product(range(1, n * k + 1), range(1, m + 1)):
                probability = Fraction(best(r, m, b, q), worlds(r, m))
                assert 1 - _tail(n, k, b, 0, m, q - 1) == probability


def test_every_world_even_with_many_failing_columns():
    n, k = 3, 2
    # Choose cases giving unprotected, partially protected and full prefixes.
    designs = [
        SequentialAudit(n, k, m, b, p)
        for m, b, p in ((2, 2, "1/3"), (1, 4, "1/3"), (2, 4, "1/5"), (1, 6, "1/20"))
    ]
    for d in designs:
        h = d.protected
        samples = list(
            product(
                [list(range(h)) + list(tail) for tail in permutations(range(h, n))],
                list(product(list(permutations(range(k))), repeat=n)),
            )
        )
        maxima = {}
        for world in product(list(product([False, True], repeat=k)), repeat=n):
            good = sum(map(all, world))
            outcomes = Counter()
            for sample in samples:
                visited = []

                def passes(i, j):
                    visited.append((i, j))
                    return world[i][j]

                result = d._run(sample, passes)
                hits = result["qualified"]
                assert len(visited) == len(set(visited)) == result["used"] <= d.budget
                assert all(all(world[i]) for i in hits)
                assert all(not all(world[i]) for i in result["failed"])
                assert set(range(h)) <= set(hits + result["failed"])
                outcomes[len(hits)] += 1
            for y in range(1 + d.budget // k):
                p = Fraction(sum(v for z, v in outcomes.items() if z <= y), len(samples))
                maxima[good, y] = max(maxima.get((good, y), 0), p)
            assert sum(v for y, v in outcomes.items() if d.upper(y) < good) <= d.risk * len(samples)
        assert all(d.lower_tail(m, y) == v for (m, y), v in maxima.items())


def test_shuffling_and_calibration():
    d = SequentialAudit(4, 3, 2, 6, Fraction(1, 3))
    assert d._draw(lambda n: n - 1) == (list(range(4)), [list(range(3))] * 4)
    with pytest.raises(ValueError, match="shuffle"):
        d._draw(lambda n: n)
    with pytest.raises(ValueError, match="missing comparison"):
        d.run(lambda *_: None)
    with pytest.raises(ValueError, match="at least 33"):
        SequentialAudit(20, 6, 5, 32)
    assert SequentialAudit(20, 6, 5).minimum == 33
    assert SequentialAudit(20, 6, 5, 60).protected == 10
    assert SequentialAudit(102, 6, 1).minimum == 345
    assert SequentialAudit(102, 1, 1).minimum == 97
    for args in [(False, 1, 1), (2, 0, 1), (2, 2, 0), (1, 1, 2), (2, 2, 1, 9), (3, 1, 2, 3, 0)]:
        with pytest.raises(ValueError):
            SequentialAudit(*args)


def test_worst_expected_checks_from_unrestricted_trees():
    # Integrate the optimal probability of still waiting over every deadline.
    # This oracle allows pausing a partially tested row and interleaving probes.
    for n, k in product(range(1, 8), range(1, 5)):
        r = (k,) * n
        for m in range(1, n + 1):
            for q in range(1, m + 1):
                count = worlds(r, m)
                missing = sum(count - best(r, m, b, q) for b in range(n * k))
                expected = q * k + Fraction(q * (n - m) * (k + 1), 2 * (m + 1))
                assert Fraction(missing, count) == expected
    assert sum(_tail(20, 6, b, 0, 1, 0) for b in range(120)) == Fraction(157, 4)
