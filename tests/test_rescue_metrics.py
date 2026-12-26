"""Independently enumerate every committee and every first-failure position."""

from itertools import combinations, product
from statistics import fmean

import pytest

from arx.rescue import RescueDesign, _assess
from study.rescue_metrics import fixed_prefix


def test_exact_cost_dp_matches_the_controller_in_every_five_trial_world():
    k, t, n = 3, 3, 5
    design = RescueDesign(n, t, 3)
    for h in range(t + 1):
        for world in product(range(k + 1), repeat=n):
            # A value j < k means the first necessary failure is pair j.
            win = [j == k for j in world]
            cost = [min(j + 1, k) for j in world]
            rows = []
            for tail in combinations(range(h, n), t - h):
                jobs = []

                def compare(i, j):
                    jobs.append((i, j))
                    return world[i] > j

                sample = [*range(h), *tail]
                audit = _assess(design, sample, k, compare)
                passed = audit["qualified"]
                assert len(jobs) == audit["used"] <= t * k
                assert set(i for i in sample if win[i]).issubset(passed)
                assert all(win[i] for i in passed)
                rows.append(
                    {
                        "sample": audit["sample_hits"],
                        "hits": len(passed),
                        "any": bool(passed),
                        "restricted_checks": jobs.index((passed[0], k - 1)) + 1
                        if passed
                        else t * k,
                    }
                )
            expected = {name: fmean(r[name] for r in rows) for name in rows[0]}
            assert fixed_prefix(cost, win, t, k, h) == pytest.approx(expected)


def test_no_charging_failures_for_missing_comparisons():
    design = RescueDesign(6, 4, 3)
    with pytest.raises(ValueError, match="missing comparison"):
        _assess(design, [0, 1, 4, 5], 3, lambda *_: None)
    with pytest.raises(ValueError, match="invalid audit sample"):
        _assess(design, [0, 0, 3, 5], 3, lambda *_: True)
    capped = _assess(design, [0, 1, 4, 5], 3, lambda i, j: i == 3)
    assert capped["qualified"] == [3]
    assert capped["unresolved"] == capped["remaining_upper"] == 0
    full = _assess(design, [0, 1, 4, 5], 3, lambda i, j: i == 3, reclaim=False)
    assert full["qualified"] == [] and full["used"] == 12
