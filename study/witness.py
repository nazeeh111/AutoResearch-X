"""Exact six-candidate instance, unrelated to measured experiment outcomes."""

import itertools
from fractions import Fraction

from arx.exchange import Budget, options

BUDGET = Budget(size=6, warm=6, checkpoints=(2, 3, 4), horizon=6, slots=4, restarts=1)


def verify():
    """At 3 learn the regime. At 4 a perfect development signal identifies the hits."""
    spread = list(itertools.combinations(range(6), 2))
    states = [(0, (0, 1, 2))] * len(spread) + [(1, w) for w in spread]
    p = [Fraction(sum(i in w for _, w in states), len(states)) for i in range(6)]

    def terminal(rule, z, w):
        return (tuple(range(4)), tuple(range(3)), w[:2], tuple(range(3)) if not z else w[:2])[rule]

    def score(rule):
        return Fraction(
            sum(len(set(terminal(rule, z, w)) & set(w)) for z, w in states), len(states)
        )

    def conditional(rule):
        q = [
            Fraction(
                sum(i in w and i in terminal(rule, z, w) for z, w in states),
                sum(i in w for _, w in states),
            )
            for i in range(6)
        ]
        assert sum(x * y for x, y in zip(p, q, strict=True)) == score(rule)
        return [list(map(float, q))] * 2

    def decision(rules):
        model = {"budget": {"slots": 4}, "retention": [[conditional(t) for t in rules]]}
        return max(options(model, 0, list(map(float, p)), 0), key=lambda a: a["net"])["stage"]

    assert BUDGET.total == 36 and BUDGET.widths() == (6, 6, 6, 6)
    assert decision([1, 2]) == 0 and decision([3]) == 1
    scores = list(map(score, range(4)))
    assert scores == [Fraction(13, 6), 2, 2, Fraction(5, 2)]
    return scores


if __name__ == "__main__":
    for label, value in zip(
        ("now", "first fixed", "second fixed", "adaptive"), verify(), strict=True
    ):
        print(label, value)
