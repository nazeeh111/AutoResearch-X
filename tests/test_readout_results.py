from pathlib import Path

import pytest

from arx.common import read
from scripts.readout_results import compare

ROOT = Path(__file__).resolve().parents[1] / "evidence"


def test_contrast_matches_an_independent_role_repetition():
    panel = ROOT / "rtl"
    name = "r000-arx"
    h = read(panel / "study.json")
    old = [r for r in read(panel / f"traces/{name}.json")["rows"] if r["phase"] == "confirm"]
    cold = read(ROOT / f"rechecks/rtl/{name}/traces/{name}.json")["rows"]
    y = read(panel / "decisions.json")[name]
    same = compare(h, old, cold, y, y, True)
    assert same["raw_gain_change"] == same["retained_gain_change"] == 0
    assert same["repeated_roles"] == same["exact_scores"] == same["matching_checkpoints"] == 20
    cold[0]["seed"] += 1
    with pytest.raises(ValueError, match="wrong comparison"):
        compare(h, old, cold, y, y, True)
    cold[0]["seed"] -= 1
    cold[1]["score"] += 0.001
    with pytest.raises(ValueError, match="disagree"):
        compare(h, old, cold, y, y, True)
