from fractions import Fraction

import pytest

from arx import Budget, History, Observation, fit_exchange, race
from arx.stopping import backward
from study.witness import verify


def test_horizon_comparison_misses_the_option_to_decide_later():
    now, first, second, adaptive = verify()
    assert adaptive - now == Fraction(1, 3)
    assert first == second < now < adaptive


def test_last_decision_is_the_same_problem_and_earlier_tables_are_smaller():
    pytest.importorskip("numpy")
    b = Budget(size=6, warm=6, checkpoints=(2, 3, 4), horizon=6, slots=4, restarts=1)

    def example(offset):
        return History(
            tuple(f"case-{offset}-{i}" for i in range(6)),
            tuple(tuple((i * t + offset) % 7 for t in range(1, 7)) for i in range(6)),
            tuple((i + offset) % 3 == 0 for i in range(6)),
        )

    bank = [example(k) for k in range(10)]
    model = fit_exchange(b, bank[:5], bank[5:])
    new = backward(model, bank[5:])
    assert new["weights"] == model["weights"]
    assert new["retention"][-2:] == model["retention"][-2:]
    assert list(map(len, model["retention"])) == [2, 1, 0]
    assert list(map(len, new["retention"])) == [1, 1, 0]
    unseen = example(52)

    def observe(i, paid, until):
        assert until < 6
        return Observation(unseen.curves[i][:until], until)

    path = race(new, observe)
    ref = race(model, observe, freeze_at=path["stage"])
    assert path["selected"] == ref["selected"]
    with pytest.raises(ValueError):
        backward(model, [])
