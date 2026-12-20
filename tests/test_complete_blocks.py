from pathlib import Path

import pytest

from arx.common import read
from scripts.complete_blocks import balanced

E = Path(__file__).resolve().parents[1] / "evidence"


def test_whole_blocks_drop_all_peers_without_fill_or_reweighting():
    h = read(E / "packing/study.json")
    data = read(E / "analysis/packing.json")
    observed = balanced(data, h)
    assert observed["blocks"] == list(range(6))
    for m, r in data["methods"].items():
        assert r["quality"] == observed["methods"][m]["quality"]
    for k, effect in data["effects"].items():
        assert effect["gain"] == observed["effects"][k]["gain"]

    # The only successful packing change is in block 2. Leave it in the
    # scheduled analysis while losing another observation in that block.
    lost = next(r for r in data["campaigns"] if r["campaign"] == "r002-tpe")
    lost.pop("quality")
    filtered = balanced(data, h)
    assert filtered["blocks"] == [0, 1, 3, 4, 5]
    assert filtered["incomplete_campaigns"] == ["r002-tpe"]
    assert filtered["methods"]["schedule"]["promotions"] == 0
    assert data["methods"]["schedule"]["promotions"] == 1
    assert all(v["gain"]["n"] == 5 for v in filtered["effects"].values())
    assert all(v["gain"]["mean"] == 0 for v in filtered["effects"].values())

    data["campaigns"].append(lost)
    with pytest.raises(ValueError, match="duplicate"):
        balanced(data, h)


def test_factorial_effects_use_the_same_paired_observations():
    h = read(E / "simulator/study.json")
    # Small independent slice for a hand-computed factorial effect.
    h["repeats"] = 2
    data = read(E / "analysis/simulator.json")
    data["campaigns"] = [r for r in data["campaigns"] if r["block"] < 2]
    for r in data["campaigns"]:
        r["gain"] = {"arx": 9, "memory": 3, "schedule": 4, "fixed": 2}.get(r["method"], 0)
        r["time_to_target_s"] = 10 if r["block"] else None
    a = balanced(data, h)
    assert a["effects"]["recall"]["gain"]["mean"] == 3
    assert a["effects"]["schedule"]["gain"]["mean"] == 4
    assert a["effects"]["interaction"]["gain"]["mean"] == 4
    for r in a["methods"].values():
        assert r["target_time_if_hit"]["mean"] == 10
        assert r["capped_wait_s"]["mean"] == (10 + a["deadline_s"]) / 2


def test_factorial_uses_its_four_arms_and_charges_misses():
    header = read(E / "packing/study.json")
    data = read(E / "analysis/packing.json")
    header["repeats"] = 3
    data["campaigns"] = [r for r in data["campaigns"] if r["block"] < 3]
    cap = header["plan"]["budget"]["seconds"]
    for row in data["campaigns"]:
        m = row["method"]
        row["gain"] = row["raw_gain"] = {"arx": 8, "memory": 4, "schedule": 2, "fixed": 2}.get(m, 0)
        row["cost"]["wall_s"] = 1
        row["time_to_target_s"] = 1 if m == "arx" else None
        if row["campaign"] in ("r000-tpe", "r001-arx"):
            row.pop("quality")
            # Residual values on incomplete records must never enter scheduled gains.
            row["gain"] = row["raw_gain"] = 500
    result = balanced(data, header)
    assert result["blocks"] == [2]
    available = result["factorial"]["four_complete"]
    scheduled = result["factorial"]["scheduled"]
    assert available["blocks"] == [0, 2]
    assert available["effects"]["recall"]["gain"]["mean"] == 4
    assert scheduled["blocks"] == [0, 1, 2]
    missing = scheduled["effects"]["recall"]["blocks"]["1"]
    assert missing == {"gain": 0, "target_hit": 0, "capped_wait_s": 0}
    effect = scheduled["effects"]["recall"]
    assert effect["gain"]["mean"] == pytest.approx(8 / 3)
    assert effect["target_hit"]["mean"] == pytest.approx(1 / 3)
    assert effect["capped_wait_s"]["mean"] == pytest.approx((1 - cap) / 3)
    assert "raw_gain" not in effect
    assert available["effects"]["interaction"]["gain"]["mean"] == 4


def test_four_way_sensitivity_keeps_all_published_missing_rows():
    h = read(E / "bytes/study.json")
    d = read(E / "analysis/bytes.json")
    all_groups = balanced(d, h)
    assert all_groups["blocks"] == [3, 4]
    panel = all_groups["factorial"]
    assert panel["four_complete"]["blocks"] == [0, 2, 3, 4, 5]
    assert len(panel["scheduled"]["blocks"]) == 6

    def mean(m):
        return sum(r.get("gain", 0) for r in d["campaigns"] if r["method"] == m) / 6

    expected = (mean("arx") - mean("schedule") + mean("memory") - mean("fixed")) / 2
    assert panel["scheduled"]["effects"]["recall"]["gain"]["mean"] == pytest.approx(expected)
