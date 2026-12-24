"""Compare the frozen policy against an independent policy tree and all observed paths."""

from itertools import product
from math import prod
from random import Random

import pytest

from arx import follow_plan, proxy_plan


def exhaustive_value(rows, budget, fee, setup):
    if not rows or budget < 2 * fee:
        return 0.0
    joint, *rest = rows

    def after(p, b, s):
        return (
            p[0] * exhaustive_value(rest, b - fee, fee, s)
            + (p[1] + p[2]) * exhaustive_value(rest, b - 2 * fee, fee, s)
            + p[2]
        )

    direct = sum(after(p, budget, setup) for p in joint)
    skipped = exhaustive_value(rest, budget, fee, setup)
    b = budget - setup - 1
    if b < 2 * fee:
        return max(direct, skipped)
    # Enumerate every action on each signal, including ignoring it.
    options = [
        sum(
            after(p, b, 0) if take else sum(p) * exhaustive_value(rest, b, fee, 0)
            for take, p in zip(pair, joint)
        )
        for pair in product((True, False), repeat=2)
    ]
    return max(skipped, direct, *options)


def test_exact_for_independent_histories_and_realized_execution():
    rand = Random(5008)
    for b, price, setup in product((0, 5, 9, 11, 15), (2, 4), (0, 1)):
        rows = []
        for _ in range(3):
            x = [rand.randrange(9) for _ in range(6)]
            rows.append([[i / sum(x) for i in x[:3]], [i / sum(x) for i in x[3:]]])
        p = proxy_plan(range(3), rows, b, price=price, setup=setup)
        assert p["forecast"] == pytest.approx(exhaustive_value(rows, b, price, setup))
        total = 0
        for states in product(range(6), repeat=3):
            prob = prod(row[s // 3][s % 3] for row, s in zip(rows, states))
            result = follow_plan(p, lambda i: states[i] >= 3, lambda i, j: states[i] % 3 > j)
            cost = len(result["jobs"]) * price + sum(j[-1] for j in result["queries"])
            assert cost <= b and cost + result["unspent"] == b
            assert all(states[i] % 3 == 2 for i in result["confirmed"])
            total += prob * len(result["confirmed"])
        assert total == pytest.approx(p["forecast"])


def test_negative_proxy_can_trigger_a_test_and_price_can_reverse_it():
    # One comparison per candidate, good trial iff proxy is negative.
    full = [[[0.0, 0.50], [0.50, 0.0]], [[0.25, 0.25], [0.25, 0.25]]]
    cheap = proxy_plan([0, 1], full, 6, price=4, setup=1)
    assert cheap["forecast"] == 0.75
    assert cheap["actions"][0][0][-1] == "-"
    assert proxy_plan([0, 1], full, 6, price=4, setup=2)["forecast"] == 0.5
    assert proxy_plan([0, 1], full, 6, price=4, allow_proxy=False)["forecast"] == 0.5
    assert follow_plan(cheap, lambda i: False, lambda *_: True)["confirmed"] == [0]
    assert follow_plan(cheap, lambda i: True, lambda *_: True)["confirmed"] == [1]


def test_no_unbilled_or_partial_jobs():
    def dispatched(*_):
        pytest.fail("an unaffordable job was dispatched")

    p = proxy_plan([0], [[[0.0, 0.0], [0.0, 1.0]]], 4, price=4)
    p["actions"][0][0] = "+"
    with pytest.raises(ValueError, match="cannot fund"):
        follow_plan(p, dispatched, dispatched)
    with pytest.raises(ValueError, match="joint probability"):
        proxy_plan([0], [[[0.1, 0.3], [0.6, float("nan")]]], 4, price=4)
