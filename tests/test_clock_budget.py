"""An unfinished confirmation cannot earn credit, even if a later one would fit."""

import pytest


def test_deadline_is_a_serial_completion_prefix():
    pytest.importorskip("numpy")
    from study.clock_budget import by_deadline, finish_times

    arm = {"selected": [0, 2, 1], "ledger": {"logged_search": 10, "prepaid": [3, 4, 2]}}
    sequence = finish_times(arm, [14, 3, 26])
    assert sequence == [(0, 21), (2, 43), (1, 44)]
    assert by_deadline(sequence, {0}, 20)["hits"] == 0
    assert by_deadline(sequence, {0}, 21)["hits"] == 1
    assert by_deadline(sequence, {1}, 42)["hits"] == 0
    assert by_deadline(sequence, {1}, 42)["restricted_s"] == 42
    assert by_deadline(sequence, {1}, 44)["complete"] == 1
    assert by_deadline(sequence, {0, 1}, 45)["restricted_s"] == 21
    with pytest.raises(ValueError, match="remaining"):
        finish_times(arm, [14, 1, 26])
