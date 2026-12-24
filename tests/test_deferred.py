"""Exhaust all binary qualification matrices up to their first decisive failure."""

import itertools
import math

import pytest

from arx import deferred_audit


def exercise(outcomes, k, r, ps, variant, extra):
    order = tuple(range(len(outcomes)))
    actual = [j for j, n in enumerate(outcomes) if n == k]
    target = sum(i >= r for i in actual) / (len(order) - r)
    spent = 0
    same = []
    # n = number of wins before the first loss. n = k is a hit.
    for i, n in enumerate(outcomes):
        if r * k + extra - spent < k:
            break
        spent += min(k, n + 1)
        if n == k:
            same.append(i)

    def call(u):
        asked = []

        def oracle(i, j):
            assert len(asked) < r * k + extra
            assert j == sum(t == i for t, _ in asked)
            assert 0 <= j < k and j <= outcomes[i]
            asked.append((i, j))
            return j < outcomes[i]

        a = deferred_audit(order, r, ps, u, oracle, extra=extra, variant=variant)
        assert len(a["jobs"]) == len(asked) == r * k + extra - a["unspent"]
        certified = [i for i, j, win in a["jobs"] if j == k - 1 and win]
        assert a["confirmed"] == certified
        assert len(certified) == len(set(certified))
        assert len(set(same) - set(certified)) <= 1
        assert len(set(certified) - set(same)) <= 1
        assert {i for i in actual if i < r - 1} <= set(certified) <= set(actual)
        if sum(min(k, x + 1) for x in outcomes[:r]) <= k * (r - 1) + extra:
            assert {i for i in actual if i < r} <= set(certified)
        return a

    first = call(0.0)
    lottery = first["lottery"]
    if not lottery:
        assert first["estimate"] == target
        return
    idx, paid = lottery["head"], lottery["paid"]
    assert idx >= r - 1 and paid <= outcomes[idx]
    weights = lottery["weights"]
    assert math.fsum(weights) == pytest.approx(1)
    assert sum(1 / w for w in weights[1:]) <= 2 * len(weights[1:]) ** 2 + 1e-8
    mean = var = 0
    for a, w in enumerate(weights):
        if w == 0:
            continue
        test = call(math.fsum(weights[:a]) + w * 0.5)
        assert test["lottery"]["choice"] == a
        assert test["lottery"]["weights"] == weights
        mean += w * test["estimate"]
        var += w * (test["estimate"] - target) ** 2
        who = lottery["remaining"][a - 1] if a else idx
        outcome = who in actual or (idx in actual and outcomes[who] < paid)
        assert len(test["confirmed"]) == sum(i < idx for i in actual) + outcome
    assert mean == pytest.approx(target)
    assert var <= 0.5 * (len(weights[1:]) / (len(order) - r)) ** 2 + 1e-9


@pytest.mark.parametrize("variant", ["deferred", "unpriced", "uniform"])
def test_every_rejection_depth_and_all_random_branches(variant):
    # Enumerating the k+1 identifiable prefixes is equivalent to
    # testing all possible outcome matrices. Later bits are never read.
    for k, n in ((1, 4), (2, 5), (3, 4)):
        ps = [[(i + 1) / (n + 1) * (k - j) / k for j in range(k)] for i in range(n)]
        for outcomes in itertools.product(range(k + 1), repeat=n):
            for r in range(1, n):
                for extra in range(k):
                    exercise(outcomes, k, r, ps, variant, extra)


def test_a_fast_failed_audit_preserves_the_last_nominee():
    # Two nominees, each with three required pairs. The first fails
    # immediately. The other passes the two affordable preview pairs.
    ps = [[0.5, 0.3, 0.2], [0.6, 0.5, 0.4], [0.4, 0.3, 0.2], [0.8, 0.4, 0.2]]
    seen = []

    def test(i, j):
        seen.append((i, j))
        return i == 1

    a = deferred_audit(range(4), 2, ps, 0.99, test)
    assert a["confirmed"] == [1] and a["lottery"]["paid"] == 2
    assert seen == [(0, 0), (1, 0), (1, 1), (3, 0), (1, 2)]
    assert a["unspent"] == 1
    # A less expensive rejection buys a higher weight despite a tied
    # marginal chance of success.
    assert a["lottery"]["weights"][1] > a["lottery"]["weights"][2]
    assert a["seal"] == deferred_audit(range(4), 2, ps, 0.99, lambda *_: True)["seal"]


def test_no_outcomes_needed_to_validate_the_prior():
    def sent(*args):
        pytest.fail("invalid design dispatched")

    for ps, u in [
        ([[1], [1.1]], 0.5),
        ([[1], [1, 1]], 0),
        ([[1], [1]], 1),
        ([[0.2, 0.4], [1, 0]], 0),
    ]:
        with pytest.raises(ValueError):
            deferred_audit([0, 1], 1, ps, u, sent)
    with pytest.raises(ValueError, match="Boolean"):
        deferred_audit([0, 1], 1, [[0.9], [0.4]], 0, lambda *_: 1)
