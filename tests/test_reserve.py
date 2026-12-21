"""Exercise optimal prefix length without relying on the trial scorer."""

from itertools import product

import pytest

from arx.confirmation import confirmation_queue
from arx.reserve import reserve_tests


def test_protection_and_maximality_at_every_boundary():
    # Failure at one of three unequal prices or success.
    prices = (2, 3, 1)
    for states in product(range(4), repeat=4):
        for budget in range(45):
            observed = []

            def test(i, j):
                observed.append((i, j))
                return states[i] != j

            proof = reserve_tests(range(4), budget, prices, 5, test)
            costs = [sum(prices[: f + 1]) + 5 * (f == 3) for f in states]
            count = sum(sum(costs[:m]) + 11 <= budget for m in range(4))
            assert len(proof["depths"]) == count
            assert proof["selected"] == [i for i in range(count) if states[i] == 3]
            assert proof["reserved"] == 5 * len(proof["selected"])
            assert proof["unspent"] == budget - sum(costs[:count])
            assert proof["spent"] == sum(prices[j] for i, j in observed)
            assert all(i < count and j <= states[i] for i, j in observed)


def test_ordinary_reserve_is_a_protected_prefix():
    strict = False
    for pattern in product(range(3), repeat=6):

        def win(i, j):
            return pattern[i] != j

        static = confirmation_queue(range(6), 3, range(2), win)
        dynamic = reserve_tests(range(6), 12, (1, 1), 2, win)
        assert set(static["survivors"]) <= set(dynamic["selected"])
        strict |= len(dynamic["selected"]) > len(static["survivors"])
    assert strict


def test_final_measurements_are_unavailable_and_bad_prices_stop_before_dispatch():
    calls = []

    def ask(i, j):
        calls.append((i, j))
        return True

    for prices in [(), (True,), (0,), (2, -1)]:
        with pytest.raises(ValueError):
            reserve_tests(range(3), 10, prices, 2, ask)
    assert calls == []
    result = reserve_tests(range(3), 4, (1, 1), 2, ask)
    assert calls == [(0, 0), (0, 1)] and result["selected"] == [0]
    with pytest.raises(ValueError, match="Boolean"):
        reserve_tests(range(3), 4, (1, 1), 2, lambda *_: 1)


def test_changing_the_scientific_goal_changes_which_failure_is_safe():
    pytest.importorskip("numpy")
    from study.reservations import compare

    # The ordered list starts with 11 immediate losers. The twelfth candidate
    # passes both stages. Trial zero also passes the long-only criterion.
    def observation(gain):
        return {"reference": gain}

    short = {
        "fits": {f"{i}/{j}": observation(int(i == 11)) for i in range(-1, 48) for j in range(10)},
        "passed": [11],
    }
    long = {
        "fits": {str(i): [observation(int(i in (0, 11)))] * 3 for i in range(-1, 48)},
        "long_pass": [0, 11],
    }
    arm = {"selected": [0, 1, 2], "order": list(range(48)), "ledger": {"search": 807}}
    row, _ = compare(arm, short, long, {"confirmed": [11]})
    assert row["conditional"] == row["fixed_reserve"] == row["reversed"] == 1
    assert row["direct"] == 2 and row["failed_early"] == 1
    assert row["conditional_units"] <= 5558 and row["direct_units"] <= 5558
    # Delay a genuine winner until the first-stage static reserve is depleted.
    arm["order"].remove(11)
    arm["order"].insert(24, 11)
    row, _ = compare(arm, short, long, {"confirmed": []})
    assert row["conditional"] == 1 and row["fixed_reserve"] == 0
