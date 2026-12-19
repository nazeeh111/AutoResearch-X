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
