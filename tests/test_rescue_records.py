"""Independently reconstruct lower-is-better task counts and the archived examples."""

import csv
import shutil

import pytest

from arx.common import read
from study.rescue_report import ROOT, table
from study.rescue_trace import replay


def test_direction_and_interval_families():
    raw = read(ROOT / "analysis.json")["report"]
    path = ROOT / "comparisons.csv"
    assert table() == path.read_bytes()
    with path.open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 40 and sum(int(r["primary"]) for r in rows) == 1
    historical = []
    for r in rows:
        field, control = r["endpoint"], r["control"]
        stats = raw["comparisons"][field][control]
        assert [float(r[k]) for k in ("simultaneous_low", "simultaneous_high")] == stats[
            "simultaneous"
        ]
        distances = [(t["ranked"][field], t[control][field]) for t in raw["by_task"].values()]
        tolerance = 1e-12
        won = sum(
            (x < y - tolerance if field == "target_units" else x > y + tolerance)
            for x, y in distances
        )
        lost = sum(
            (x > y + tolerance if field == "target_units" else x < y - tolerance)
            for x, y in distances
        )
        assert [int(r[k]) for k in ("better_tasks", "worse_tasks", "ties")] == [
            won,
            lost,
            17 - won - lost,
        ]
        if field == "target_units" and control in ("fixed", "uniform"):
            historical.append((control, won, lost))
    assert sorted(historical) == [("fixed", 0, 9), ("uniform", 6, 8)]
    primary = next(r for r in rows if int(r["primary"]))
    assert float(primary["percentile_low"]) > 0 > float(primary["simultaneous_low"])


def test_positive_and_negative_trace():
    hit = replay("mux6/7")
    assert hit["ranking"][-1] == 5 == hit["census_order"][2]
    assert hit["decision"]["trial_ids"] == [5]
    assert len({p["seed"] for p in hit["pairs"] if p["trial"] == 5 and p["passed"]}) == 6
    loss = replay("appendicitis/1")
    assert loss["ranking"][0] == 19 == loss["census_order"][-1]
    assert loss["decision"]["trial_ids"] == []


def test_trace_rejects_changed_archive(tmp_path):
    for file in ("analysis.json", "screen.json"):
        shutil.copyfile(ROOT / file, tmp_path / file)
    (tmp_path / "screen.jsonl.gz").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="archive digest"):
        replay("mux6/7", tmp_path)
