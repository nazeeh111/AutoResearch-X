"""Exhaustive design checks and a small finite-grid search independent of the solver."""

import itertools
import math
import random

import pytest

from arx import audit_weights, missed_fraction


def test_unbiased_and_worst_case_for_every_binary_labeling():
    rng = random.Random(1717)
    for n in range(1, 9):
        for incumbent in (0.0, 0.5, 1.0):
            scores = [rng.random() for _ in range(n)]
            w = audit_weights(incumbent, scores)
            worst = 0
            for y in itertools.product((False, True), repeat=n + 1):
                target = sum(y[1:]) / n
                outcomes = [(v, missed_fraction(w, j, y[j])) for j, v in enumerate(w) if v]
                assert math.fsum(v * x for v, x in outcomes) == pytest.approx(target, abs=1e-12)
                variance = math.fsum(v * (x - target) ** 2 for v, x in outcomes)
                worst = max(worst, variance)
            risk = math.fsum(1 / v for v in w[1:]) / (4 * n * n)
            assert worst == pytest.approx(risk - (n % 2) / (4 * n * n))
            assert risk <= 0.5 + 1e-11


def test_solver_beats_every_feasible_grid_point():
    grid = [(1 - (a + b) / 100, a / 100, b / 100) for a in range(1, 100) for b in range(1, 101 - a)]
    for factor in (1, 1.125, 2, 3):
        feasible = [p for p in grid if sum(1 / x for x in p[1:]) <= 4 * factor]
        for scores in itertools.product((0.0, 0.3, 1.0), repeat=3):
            w = audit_weights(scores[0], scores[1:], inflation=factor)
            assert math.fsum(w) == pytest.approx(1)
            assert min(w) >= 0 and min(w[1:]) > 0
            assert sum(1 / x for x in w[1:]) <= 4 * factor + 1e-10
            best = max(math.sumprod(scores, g) for g in feasible)
            assert math.sumprod(scores, w) >= best - 1e-12


def test_no_unsupported_audit_draws():
    for kwargs in (
        dict(rejected=[]),
        dict(rejected=[0.2, float("nan")]),
        dict(rejected=[0.2], inflation=0.99),
    ):
        with pytest.raises(ValueError):
            audit_weights(0.1, **kwargs)
    with pytest.raises(ValueError):
        missed_fraction([1, 0], 0, True)
    with pytest.raises(ValueError):
        missed_fraction([0, 1], 0, False)
    with pytest.raises(ValueError):
        missed_fraction([0, 1], 1, 1)


def test_matched_controls_protect_core_and_retain_support():
    pytest.importorskip("numpy")
    from study.census import payoffs, plan

    rng = random.Random(79)
    for k in range(50):
        scores = [round(rng.random(), 2) for _ in range(48)]
        ranked = sorted(range(48), key=lambda i: -scores[i])
        event = {"ranked": ranked, "p": [scores[i] for i in ranked]}
        # At later stages previous probabilities survive for discarded trials.
        second = {"ranked": ranked[:18], "p": [(18 - i) / 20 for i in range(18)]}
        arm = {"selected": ranked[:4], "events": [event, second]}
        d = plan(str(k), arm)
        assert d["core"] == ranked[:3]
        assert sorted(d["core"] + d["order"]) == list(range(48))
        values = payoffs(d, set(range(10)))
        for label in ("uniform", "entropy", "constrained"):
            assert values[label]["forecast_last"] <= values["constrained"]["forecast_last"] + 1e-11
            assert (
                abs(
                    values[label]["expected"]
                    - values["keep"]["expected"]
                    - values[label]["rescued"]
                    + values[label]["displaced"]
                )
                < 1e-12
            )
            assert values[label]["variance"] <= 0.5 + 1e-12
