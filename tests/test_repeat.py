"""Reject changed decisions, validation measurements and logged prices."""

from copy import deepcopy

import pytest

pytest.importorskip("numpy")
from study.repeat import fingerprint, reconcile  # noqa: E402


def test_normalize_host_meters_but_never_prices_seeds_or_outcomes():
    measurement = {
        "measured": {"wall_ns": 55},
        "events": [{"measured": 24.3}],
        "seed": 309,
        "selected": [2, 8],
        "reference": 1.45,
        "state": "abc",
        "ledger": {"levels": [0, 5], "logged_search": 35.0, "prepaid": [3, 6], "cpu_ns": 190},
        "cost": {"usd": 0, "wall_s": 1.5, "calls": 0, "attempts": 1},
    }

    def pack(row):
        return {"study": fingerprint({"first": row})}

    left = pack(measurement)
    other = deepcopy(measurement)
    other["measured"]["wall_ns"] += 1
    other["ledger"]["cpu_ns"] += 3
    other["cost"]["wall_s"] += 0.5
    assert reconcile(left, pack(other))["study"]["rows"] == 1
    for field, sub, value in [
        ("selected", 0, 8),
        ("seed", None, 308),
        ("events", 0, {"measured": 24.4}),
        ("reference", None, 1.451),
        ("state", None, "abd"),
        ("ledger", "logged_search", 35.1),
        ("ledger", "levels", [1, 4]),
        ("ledger", "prepaid", [4, 5]),
        ("cost", "usd", 1),
        ("cost", "attempts", 2),
        ("cost", "calls", 1),
    ]:
        row = deepcopy(other)
        if sub is None:
            row[field] = value
        else:
            row[field][sub] = value
        with pytest.raises(ValueError, match="mismatch in study"):
            reconcile(left, pack(row))
    with pytest.raises(ValueError, match="incomplete"):
        reconcile(left, {"study": {}})
