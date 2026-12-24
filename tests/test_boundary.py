"""Run small, independent fixtures through the sealed decision and debit paths."""

import copy
import csv
import gzip
import io
import json
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("sklearn")

from study import boundary_data as bd  # noqa: E402
from study import boundary_jobs as jobs  # noqa: E402
from study import boundary_policy as controls  # noqa: E402
from study import boundary_report as report  # noqa: E402
from study import boundary_runs as runs  # noqa: E402


def fixture(name, terminal):
    x = np.random.default_rng(775).normal(size=(160, 7))
    y = (x[:, 4] - 0.8 * x[:, 2] > 0.0).astype("<i4")
    g = np.repeat([0, 1, 2, 3], [88, 32, 20, 20])
    keep = g <= (3 if terminal else 1)
    return x[keep], y[keep], g[keep]


def test_final_data_are_not_read_by_search(monkeypatch):
    def source(n, split):
        assert split == "train"
        return np.arange(48 * 24).reshape(48, 24), np.arange(48) % 2

    monkeypatch.setattr(bd, "_series", source)
    assert bd.series("ArrowHead", False)[0].shape == (48, 24)
    x = np.arange(96.0).reshape(48, 2)
    g = bd._partition(x, "boundary/dummy", (0.60, 0.75, 0.875))
    buf = io.StringIO()
    files = csv.writer(buf, delimiter="\t")
    header = ["target", "a", "b"]
    files.writerow(header)
    for i, values in enumerate(x):
        files.writerow([i % 2 if g[i] <= 1 else "CLOSED", *values])
    monkeypatch.setitem(bd.TABLES, "dummy", dict(header=header, rows=48, drop=[]))
    blob = gzip.compress(buf.getvalue().encode())
    assert set(bd.table(blob, "dummy", False)[2]) == {0, 1}
    with pytest.raises(ValueError, match="CLOSED"):
        bd.table(blob, "dummy", True)


def test_full_case_and_recovery(tmp_path, monkeypatch):
    case = "fixture/1"
    controls_key = "development/0"
    monkeypatch.setattr(runs, "KEYS", {"history": [controls_key], "screen": [case], "exam": [case]})
    monkeypatch.setattr(runs, "inputs", lambda history: None)
    monkeypatch.setattr(jobs, "data", fixture)
    jobs.nets.cache_clear()
    # First call writes the start before a simulated failure.
    train = runs.generate

    def interrupt(*args):
        raise RuntimeError("worker lost")

    monkeypatch.setattr(runs, "generate", interrupt)
    with pytest.raises(RuntimeError, match="worker lost"):
        runs.chain(tmp_path, "history", train=True)
    monkeypatch.setattr(runs, "generate", train)
    stages, costs = runs.chain(tmp_path, train=True)
    assert costs["history"]["bill"]["retry_units"] == jobs.PANEL + jobs.SCREEN
    assert costs["history"]["meter"]["earlier_intervals_unknown"]
    assert (jobs.BILL, jobs.SCREEN, jobs.PANEL) == (2608, 892, 14400)
    assert stages == runs.chain(tmp_path, train=True)[0]
    a, z = stages["screen"][case], stages["exam"][case]
    model = controls.fit(stages["history"])
    assert sorted(a["plan"]["priority"]) == jobs.IDS
    # Plans must be identical even if the optional probe data are absent.
    unseen = copy.deepcopy(a)
    del unseen["screen"]["cheap"]
    assert controls.freeze(case, unseen, model) == a["plan"]
    for m, r in z["receipts"].items():
        assert m in controls.RULES
        info = report.work(m, a, z)
        assert info["occupied"] + 24 * r["unspent"] == jobs.BILL
        assert info["restricted"] <= jobs.BILL
        result = report.summarize(a["plan"], jobs.proxy_signals(a), jobs.decisions(z), m, r)
        assert 0 <= result["hits"] <= jobs.SLOTS + 1e-9
    assert len(z["receipts"]) == 14
    # Exercise the complete aggregation on artificial inputs only.
    sample = {"screen": {}, "exam": {}}
    monkeypatch.setattr(report, "TASKS", ("series", "table"))
    monkeypatch.setattr(report, "SERIES", {"series"})
    for n in report.TASKS:
        for i in range(6):
            sample["screen"][f"{n}/{i}"] = a
            sample["exam"][f"{n}/{i}"] = z
    summary = report.report(sample, costs)
    assert json.loads(json.dumps(summary))["logical"] == 2608 * 12 * 14
    assert len(summary["primary"]) == 2 and len(summary["secondary"]) == 23
    z["exam"][0][0]["reference"] -= 0.05
    with pytest.raises(ValueError, match="unverified"):
        jobs.decisions(z)
    jobs.nets.cache_clear()
    seal = Path(tmp_path, "screen.json")
    wrong = json.loads(seal.read_bytes())
    wrong["bill"]["completed_units"] = 0
    seal.write_text(json.dumps(wrong))
    with pytest.raises(ValueError, match="changed seal"):
        runs.chain(tmp_path, train=True)
