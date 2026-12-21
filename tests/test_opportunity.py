"""Bound each source of foregone discoveries without optimizing on future data."""

import pytest

pytest.importorskip("numpy")
from study.tables import opportunity  # noqa: E402


def test_path_and_capacity_upper_bounds_telescope():
    key = "lc/x/000"
    # Four hits, three affordable, the best fixed path retains two and the policy one.
    data = {
        key: {
            "profile": "counts",
            "arms": {
                "fixed-3": {"selected": [1, 8, 9]},
                "fixed-2": {"selected": [1, 2]},
                "exchange": {"selected": [1, 8, 9]},
            },
        }
    }
    target = {key: {"endpoint": [-1] + [1] * 4 + [-1] * 5, "target": 0}}
    row = opportunity(data, target, {})[0]
    assert row["available"] == 4
    assert row["found"] == row["ranking_gap"] == row["timing_gap"] == row["above_capacity"] == 1
    data[key]["arms"]["exchange"]["selected"] = [1, 2, 3]
    with pytest.raises(ValueError, match="impossible depth"):
        opportunity(data, target, {})
