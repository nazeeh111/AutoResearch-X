from pathlib import Path

import pytest

from arx.common import read
from arx.pricing import scenario


def test_reservations_do_not_choose_only_cheap_completions():
    b = dict(seconds=60, hourly_usd=0, proposal_usd=0, search=4)
    d = dict(methods={"arx": {}, "schedule": {}}, effects={"arx-schedule": {}})
    d["campaigns"] = [
        dict(
            block=0, method="arx", cost={"wall_s": 10}, quality=1.0, gain=0.5, time_to_target_s=10
        ),
        dict(
            block=1, method="arx", cost={"wall_s": 30}, quality=1.0, gain=0.7, time_to_target_s=30
        ),
        dict(
            block=0,
            method="schedule",
            cost={"wall_s": 10},
            quality=1.2,
            gain=0.1,
            time_to_target_s=None,
        ),
        dict(block=1, method="schedule", cost={"wall_s": 1}),
    ]
    price = scenario({"budget": b}, d, seconds=10, hourly_usd=360, proposal_usd=0.25)
    assert price["reservation_usd"] == 2
    m = price["methods"]["arx"]
    assert m["hits"] == m["verified"] == 1
    assert m["gain_per_reserved_usd"]["mean"] == 0.125
    assert price["effects"]["arx-schedule"]["gain"]["mean"] == pytest.approx(0.2)
    assert price["methods"]["schedule"]["capped_wait_s"]["mean"] == 10
    assert scenario({"budget": b}, d)["methods"]["arx"]["gain_per_reserved_usd"] is None
    for v in (0, 61, float("nan")):
        with pytest.raises(ValueError):
            scenario({"budget": b}, d, seconds=v)


def test_actual_deadline_sensitivity_matches_verified_panel():
    root = Path(__file__).resolve().parents[1] / "evidence"
    if not (root / "analysis/dispatch.json").exists():
        pytest.skip("portable package without study receipts")
    plan = read(root / "dispatch/study.json")["plan"]
    data = read(root / "analysis/dispatch.json")
    for key, original in data["resources"]["by_method"]["arx"]["common_deadlines"].items():
        sim = scenario(plan, data, seconds=original["seconds"])
        case = sim["methods"]["arx"]
        assert case["hits"] == original["target_hits"]
        assert case["deployed_gain"]["mean"] == pytest.approx(original["mean_deployed_gain"])
