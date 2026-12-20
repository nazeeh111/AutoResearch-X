"""Invariants of the exchange scheduler, independent of any benchmark outcome."""

import copy
import json
import math

import pytest

from arx.calibration import History, fit
from arx.exchange import Budget, Observation, descriptors, options, race, ranks


def toy(challenge=True):
    # Two slots at t=2, or one after measuring three arms to t=4.
    b = {"size": 6, "warm": 4, "checkpoints": [2, 4], "horizon": 6, "slots": 2, "restarts": 0}
    row = [1.0, 1.0, 1.0, 0] if challenge else [1, 0, 0, 0]
    return {
        "budget": b,
        "price": 0.0,
        "dimensions": 0,
        "weights": {"1": [0.0] * 3, "2": [-1, 2] + [0] * 8, "4": [0, 2] + [0] * 8},
        "retention": [[[row, row]], []],
    }


def curves(i, start, t):
    return Observation(tuple((6 - i) if u < 3 or i != 2 else 10 for u in range(t)), float(t))


def test_conserves_reserve_and_records_actual_reversal():
    result = race(toy(), curves)
    assert result["selected"] == [2]
    assert result["events"][1]["challengers"] == [2]
    assert result["events"][2]["reversals"] == 2
    assert all(e["reserve"] + e["paid"] == 18 for e in result["events"][1:])
    assert race(toy(False), curves)["selected"] == [0, 1]
    assert json.loads(json.dumps(result))["seal"] == race(toy(), curves)["seal"]


def test_paid_prefix_is_the_only_observation_and_bad_work_is_refused():
    levels = [0] * 6

    def observe(i, start, t):
        assert start == levels[i] and t <= 4
        levels[i] = t
        return curves(i, start, t)

    decision = race(toy(), observe)
    assert levels == [4, 4, 4, 2, 1, 1]
    assert sum(levels) + decision["events"][-1]["reserve"] == 18
    for bad in (
        lambda i, s, t: Observation((0.0,) * (t + 1), t),
        lambda i, s, t: Observation((math.nan,) * t, t),
        lambda i, s, t: Observation((float(t),) * t, t),
        lambda i, s, t: Observation((0.0,) * t, 1 / t),
    ):
        with pytest.raises(ValueError, match="prefix"):
            race(toy(), bad)


def test_exchange_ceiling_prevents_more_hits_than_remaining_slots():
    bet = options(toy(), 0, [0.95, 0.94, 0.93, 0.9], 0.1)[1]
    assert bet["recover"] > 0 and bet["net"] < 0
    assert options(toy(False), 0, [0.5, 0.3, 0.2, 0], 0)[1]["net"] == pytest.approx(-0.3)
    broken = copy.deepcopy(toy())
    broken["retention"][0][0][0][0] = -9
    with pytest.raises(ValueError):
        options(broken, 0, [0.2] * 4, 0)


def test_equal_prices_and_ties_do_not_encode_trial_identity():
    assert ranks([1, 3, 1, 2]) == [0.25, 0.875, 0.25, 0.625]
    assert descriptors([(), ()]) == [(), ()]
    assert race(toy(), curves, freeze_at=0)["stage"] == 0
    for arg in (-1, 2, False):
        with pytest.raises(ValueError):
            race(toy(), curves, freeze_at=arg)
    for bad in ({"warm": 10}, {"horizon": 49}, {"slots": 2}, {"checkpoints": (2, 2, 3)}):
        with pytest.raises(ValueError):
            Budget(**bad)


def test_calibration_is_separate_and_learns_from_prior_slates():
    pytest.importorskip("numpy")
    b = Budget(**toy()["budget"])

    def example(tag):
        return History(
            tuple(f"{tag}:{i}" for i in range(6)),
            tuple(curves(i, 0, 6).curve for i in range(6)),
            (False, False, True, False, False, False),
        )

    with pytest.raises(ValueError, match="disjoint"):
        fit(b, [example("a")], [example("a")])
    model = fit(b, [example("a")], [example("b")])
    assert len(model["retention"][0][0]) == 2
    assert race(model, curves, freeze_at=1)["selected"] == [2]
