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


def test_longer_panel_direction_and_family():
    path = ROOT / "rare/comparisons.csv"
    assert table(rare=True) == path.read_bytes()
    with path.open() as stream:
        rows = list(csv.DictReader(stream))
    raw = read(ROOT / "rare/results.json")["report"]
    assert len(rows) == 10 and sum(int(x["primary"]) for x in rows) == 1
    for row in rows:
        control = row["control"]
        assert row["better"] == "lower" and row["endpoint"] == "target_units"
        deltas = [
            t["sequential"]["target_units"] - t[control]["target_units"]
            for t in raw["by_task"].values()
        ]
        assert int(row["better_tasks"]) == sum(v < -1e-12 for v in deltas)
        assert int(row["worse_tasks"]) == sum(v > 1e-12 for v in deltas)
        assert int(row["ties"]) == sum(abs(v) <= 1e-12 for v in deltas)
        assert float(row["delta"]) == pytest.approx(sum(deltas) / len(deltas))
        assert [float(row["simultaneous_" + k]) for k in ("low", "high")] == raw["comparisons"][
            control
        ]["simultaneous"]
        assert (row["primary"] == "1") == (control == "uniform")
    p = next(x for x in rows if x["primary"] == "1")
    assert [int(p[k]) for k in ("better_tasks", "worse_tasks", "ties")] == [2, 6, 2]
    assert float(p["percentile_low"]) < 0 < float(p["delta"]) < float(p["percentile_high"])


def test_repeat_is_new_work_and_uses_the_same_outcomes():
    import copy

    from study.rescue_costs import compare

    data = read(ROOT / "repeat.json")
    for panel, units in (("rescue", 2_065_024), ("rare", 2_320_640)):
        a, b = (data[panel][k] for k in ("original", "repeat"))
        assert a["units"] == units
        compare(a, b)
        with pytest.raises(ValueError, match="timed archive"):
            compare(a, a)
        bad = copy.deepcopy(b)
        bad["stages"]["exam"]["fingerprint"] = "changed"
        with pytest.raises(ValueError, match="fingerprint"):
            compare(a, bad)


def test_charge_each_interrupted_attempt_once_and_require_the_original_journal(tmp_path):
    from arx.common import atomic
    from study.rescue_costs import _charges

    rows = {"glass2/3": {"attempt": "300"}, "glass2/4": {"attempt": "400"}}
    price = 25 * 6 * 192
    attempts = {str(i): ["seal", "glass2/3", price] for i in [100, 200, 300]}
    attempts["400"] = ["seal", "glass2/4", price]
    meta = dict(attempts=attempts, context="seal")
    for token, charge in attempts.items():
        atomic(tmp_path / token, charge)
    assert _charges(meta, rows, price, tmp_path) == 57_600
    assert _charges(meta, rows, price, tmp_path) == 57_600
    with pytest.raises(ValueError, match="extra charges"):
        _charges(meta, rows, price, None)
    with pytest.raises(ValueError, match="missing charge journal"):
        _charges(meta, rows, price, tmp_path / "absent")
    with pytest.raises(ValueError, match="incorrect unit charge"):
        _charges(meta, {**rows, "glass2/4": {"attempt": "300"}}, price, tmp_path)
    for wrong in [
        ["foreign", "glass2/3", price],
        ["seal", "unknown", price],
        ["seal", "glass2/3", 0],
    ]:
        atomic(tmp_path / "200", wrong)
        with pytest.raises(ValueError, match="changed charge journal"):
            _charges(meta, rows, price, tmp_path)
        forged = dict(meta, attempts={**attempts, "200": wrong})
        with pytest.raises(ValueError, match="invalid interrupted charge"):
            _charges(forged, rows, price, tmp_path)


def test_standalone_and_combined_training_each_report_their_own_bill(tmp_path):
    """Exercise both shell entry points without launching training during unit tests."""
    import os
    import subprocess
    from pathlib import Path

    repo = Path(__file__).resolve().parents[1]
    probe = tmp_path / "list-modules"
    probe.write_text('#!/bin/sh\nif test "$2" = -m; then shift 2; echo "$*"; fi\n')
    probe.chmod(0o700)

    def modules(*args):
        commands = subprocess.check_output(
            [str(repo / "reproduce"), *args], env={**os.environ, "PYTHON": str(probe)}, text=True
        ).splitlines()
        return [line for line in commands if line.startswith("study.rescue_costs")]

    assert modules("rare", "--train") == ["study.rescue_costs --local work/v3 --panel rare"]
    assert modules("rescue", "--train") == ["study.rescue_costs --local work/v3"]
    assert modules("rescue", "--verify") == ["study.rescue_costs"]
