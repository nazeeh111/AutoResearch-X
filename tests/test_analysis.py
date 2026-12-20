"""Launch gates for the registered comparison. No historical test label is read."""

import json

import pytest

np = pytest.importorskip("numpy")
from study import records, workloads  # noqa: E402
from study.calibrate import verify_development  # noqa: E402
from study.check import assess, check_case  # noqa: E402
from study.experiment import archive_run, nominees, run_policies  # noqa: E402
from study.neural import prepare  # noqa: E402
from study.statistics import metrics, paired  # noqa: E402


def test_contrast_handles_paired_repeats():
    y = np.array([[1.0, 0.0], [1.0, 0.0]])
    rows = paired(y, np.array([[0, 0], [0, 1], [1, 1]]), 0.975)
    assert rows[0]["simultaneous"] == [1.0, 1.0]
    assert rows[1]["delta"] == 0


def test_configuration_and_endpoint_isolation(tmp_path, monkeypatch):
    name = workloads.NAS[0]
    (tmp_path / "tasks.json").write_text(
        json.dumps({"architecture_rows_and_columns": {name: [1, 20]}})
    )
    monkeypatch.setattr(workloads, "STUDY", tmp_path)

    def dataset(n=20, terminal=220, reverse=False):
        fields = [f"ep_{i}" for i in range(n + 1)]
        if reverse:
            fields.reverse()
        raw = ",".join(fields) + "\n" + ",".join(map(str, [0] * n + [terminal])) + "\n"
        monkeypatch.setattr(workloads, "verified", lambda *args: raw.encode())

    dataset()
    first = workloads.architecture(name)
    dataset(terminal=-111)
    assert np.array_equal(first[0], workloads.architecture(name)[0])
    assert workloads.architecture(name, terminal=True)[0][0, 0] == -111
    for args in ({"n": 19}, {"reverse": True}):
        dataset(**args)
        with pytest.raises(ValueError):
            workloads.architecture(name)
    (tmp_path / "index.json").write_text("changed")
    with pytest.raises(ValueError):
        verify_development(tmp_path)


def test_charge_failed_confirmation_only_once_on_recovery(tmp_path, monkeypatch):
    monkeypatch.setattr(records, "RUN", tmp_path)

    class Training:
        w = (0,)
        calls = 0

        def confirm(self, recipe, key):
            self.calls += 1
            if self.calls == 4:
                raise InterruptedError("deliberate stop")
            v = -0.8 if recipe != workloads.BASE else -1.0
            return {"seed": key, "score": v, "reference": v}, None

    net = Training()
    args = ({"same": net, "more": net}, "example", 1, [1])
    with pytest.raises(InterruptedError):
        workloads.confirm(*args, sealed="receipt")
    assert net.calls == 4
    result = workloads.confirm(*args, sealed="receipt")
    assert net.calls == 11 and result["passed"] == [1]
    assert workloads.confirm(*args, sealed="receipt") == result and net.calls == 11
    assert sum(x["units"] for x in records.interruptions()) == 48
    with pytest.raises(ValueError):
        workloads.confirm(*args, sealed="stale")


def test_boundary_and_bad_pair():
    def rows(score):
        return [
            {"score": score, "reference": score, "seed": i, "setting": "same" if i < 3 else "more"}
            for i in range(5)
        ]

    fits = {"-1": rows(-1.0), "2": rows(-0.99)}
    assert workloads.gate(fits, 2)
    assert assess({"profile": "fresh"}, {"fits": fits}) == {2}
    fits["2"] = rows(-0.99001)
    assert not workloads.gate(fits, 2)
    fits["2"][0]["seed"] = 111
    with pytest.raises(ValueError):
        workloads.gate(fits, 2)
    assert assess({"profile": "short"}, {"target": 1, "endpoint": [1, 2]}) == {1}


def test_end_to_end_replay_and_pricing():
    values = np.random.default_rng(20).uniform(size=(48, 21))
    costs = np.tile(np.arange(1, 22, dtype=float), (48, 1))
    case = archive_run("curves", workloads.Archive(values), "nas/test/000")
    case["quantum"] = 2
    y = {
        "target": 1.0,
        "references": [1.0] * 80,
        "endpoint": ([1.0, 2.0] * 24),
        "nominees": sorted(nominees(case)),
    }
    check_case("example", case, y)
    out = metrics(case, y, case["arms"]["exchange"], assess(case, y))
    assert out["native_steps"] == 750
    del y["nominees"][0]
    with pytest.raises(ValueError):
        check_case("example", case, y)
    alternative = archive_run(
        "counts", workloads.Archive(values, costs), "lc/test/000", [[i] * 7 for i in range(48)]
    )
    y.update(nominees=sorted(nominees(alternative)), seconds=[50.0] * 48)
    check_case("lc/test/000", alternative, y)
    for arm in alternative["arms"].values():
        assert metrics(alternative, y, arm, assess(alternative, y))["logged_s"] == 375


def test_prospective_fixture_covers_every_displaced_nominee():
    rng = np.random.default_rng(8)
    x = rng.normal(size=(120, 3))
    data = x, (x[:, 0] > 0).astype("int32"), np.repeat([0, 1, 2], [80, 20, 20])
    worker = workloads.Search(prepare(data, "search"), "tiny", 0)
    key = "fresh/tiny/000"
    case = {"profile": "fresh", "arms": run_policies("fresh", worker, key), "live": worker.report()}
    ids = nominees(case)
    out = workloads.confirm({k: prepare(data, k) for k in ("same", "more")}, "tiny", 0, ids)
    out["nominees"] = sorted(ids)
    check_case(key, case, out)
    assert len(out["fits"]) == 1 + len(ids)
    assert set(case["arms"]) == set(
        json.loads((records.STUDY / "comparisons.json").read_text())["panels"]["fresh"]["arms"]
    )
    for arm in case["arms"].values():
        m = metrics(case, out, arm, assess(case, out))
        assert m["work"] == 1771 and m["training_s"] > 0 and m["evaluation_s"] > 0
    del out["fits"][str(min(ids))]
    with pytest.raises(ValueError):
        check_case(key, case, out)
