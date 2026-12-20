from pathlib import Path

import pytest

from arx.common import read
from scripts.accounting import aggregate, campaign, line

RECORDS = Path(__file__).resolve().parents[1] / "evidence"


def test_shared_pilot_counted_once_and_downtime_retained_separately():
    trial = read(RECORDS / "analysis/followup.json")
    m = campaign("supplement", "followup", "followup", expected=trial["including_prior_s"])
    assert m["of_which_partial_tokens"] == 81920
    assert m["estimated_active_s"] == pytest.approx(trial["observed_active_s"])
    assert m["ledger_s"] - m["estimated_active_s"] == pytest.approx(
        trial["recovered_job_overhead_s"]
    )
    standalone = sum(v["cost"]["wall_s"] for v in trial["campaigns"])
    assert standalone - m["ledger_s"] == pytest.approx(6 * trial["calibration"]["wall_s"])
    with pytest.raises(ValueError, match="repeated or missing"):
        campaign("supplement", "followup", "followup", expected=standalone)


def test_totals_do_not_add_high_water_marks_or_attribute_unknown_activities():
    unknown = campaign("scheduled", "dispatch", "dispatch")
    assert aggregate([unknown])["max_recorded_worker_peak_bytes"] is None
    a = campaign("scheduled", "rtl", "rtl")
    b = campaign("supplement", "followup", "followup")
    c = line("analysis", "extra", "trace.json", seconds=7.3)
    t = aggregate([a, b, c])
    assert t["max_recorded_worker_peak_bytes"] == max(v["worker_peak_bytes"] for v in (a, b))
    assert t["unsplit_s"] == 7.3
    assert c["training_s"] is None and c["inference_s"] is None
    assert t["ledger_s"] == pytest.approx(a["ledger_s"] + b["ledger_s"] + 7.3)
