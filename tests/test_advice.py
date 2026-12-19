import pytest

from arx.diagnostics import reliability


def test_pairs_leave_matching_recipes_out():
    plan = {"objective": {"direction": "min"}}
    bank = [dict(split="dev", id=str(i), recipe={"i": i}, short=i, score=10 - i) for i in range(8)]
    result = reliability(plan, bank + [bank[0]])
    assert result["observations"] == 9 and result["distinct_recipes"] == 8
    assert result["pairs"] == result["order_reversals"] == 28
    assert result["short_accuracy"] == 0
    assert result["suggested_policy"] == "schedule"
    bank[-1]["split"] = "transfer"
    with pytest.raises(ValueError, match="test labels"):
        reliability(plan, bank)


def test_unknown_advice_abstains():
    assert reliability({"objective": {"direction": "max"}}, [])["suggested_policy"] == "schedule"
