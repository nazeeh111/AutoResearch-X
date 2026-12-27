"""Check expected utilization and per-cell costs by explicit permutation replay."""

from itertools import permutations, product
from statistics import fmean

import pytest

from study.rare_metrics import CAP, ENTRY, H, P, paid


def test_uniform_row_and_column_prices():
    assert (CAP, P, ENTRY + CAP * H) == (73, 1, 15376)
    rows = [[False, True], [True, False], [True, True], [False, False]]
    price = [[1, 5], [2, 6], [4, 13], [9, 3]]
    for h, shuffle in product(range(5), (False, True)):
        pairs = [(0, 1), (1, 0)] if shuffle else [(0, 1)]
        for budget in range(2, 9):
            results = []
            for suffix in permutations(range(h, 4)):
                for cols in product(pairs, repeat=4):
                    used = cpu = 0
                    for i in (*range(h), *suffix):
                        if budget - used < 2:
                            break
                        for j in cols[i]:
                            used += 1
                            cpu += price[i][j]
                            if not rows[i][j]:
                                break
                    results.append((used, cpu))
            truth = [fmean(col) for col in zip(*results, strict=True)]
            assert paid(rows, price, budget, h, shuffle) == pytest.approx(truth)
