"""Direct execution over every ordering on small slates, independent of the DP."""

from itertools import permutations, product
from statistics import fmean

import pytest

from study.sequential_metrics import expected


def test_averaging_random_checks_and_rows():
    rows = [[True] * 3, [True, False, True], [True, True, True], [False, True, False]]
    for h in (0, 1, 2, 4):
        for shuffle in (False, True):
            mixes = [list(permutations(r)) if shuffle and not all(r) else [r] for r in rows]
            for cap in (3, 5, 6, 7, 9, 11):
                reports = []
                for tail in permutations(range(h, 4)):
                    for costs in product(*mixes):
                        used = hits = 0
                        first = cap
                        for i in (*range(h), *tail):
                            if cap - used < 3:
                                break
                            for ok in costs[i]:
                                used += 1
                                if not ok:
                                    break
                            else:
                                hits += 1
                                first = min(first, used)
                        reports.append((hits, bool(hits), first))
                truth = [fmean(v) for v in zip(*reports, strict=True)]
                assert list(expected(rows, cap, h, shuffle).values()) == pytest.approx(truth)


def test_reversing_a_bad_priority_can_change_discovery_time():
    rows = [[False, True, True]] * 2 + [[True] * 3]
    assert expected(rows, 4, 3, True)["hits"] == 0
    assert expected(rows[::-1], 4, 3, True) == {"first": 3, "any": 1, "hits": 1}
    assert expected(rows, 4, 0, True) == pytest.approx(expected(rows[::-1], 4, 0, True))
