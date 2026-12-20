"""Contract tests for paid prefixes, comparator budgets and fresh confirmations."""

import copy
import json
import shutil

import pytest

np = pytest.importorskip("numpy")
from arx.exchange import Observation, digest, plan_of, race  # noqa: E402
from study import records  # noqa: E402
from study.calibrate import ARCHIVE, CONTEXT, FRESH, SHORT  # noqa: E402
from study.neural import BASE, prepare, proposals  # noqa: E402
from study.policies import controls, cost, measure, schedules  # noqa: E402
from study.workloads import Archive, Search, confirm, gate  # noqa: E402


def test_every_comparator_pays_the_same_training_work():
    for b, total in [(ARCHIVE, 375), (CONTEXT, 375), (SHORT, 195), (FRESH, 1527)]:
        assert b.total == total
        for spec in schedules(b).values():
            assert sum(cost(b, spec)) == total
    assert CONTEXT.audits == 1
    assert CONTEXT.widths() == (48, 32, 18, 14, 12, 10)
    assert FRESH.widths() == (48, 39, 30, 24, 20)


def test_observer_cannot_draw_early_final_or_double_spend():
    class BadRequest(Exception):
        pass

    def no_access(*_):
        raise BadRequest

    with pytest.raises(ValueError):
        measure(lambda ask: ask(0, 0, 22), ARCHIVE, no_access)
    with pytest.raises(ValueError):
        measure(lambda ask: ask(0, 3, 5), ARCHIVE, no_access)
    with pytest.raises(ValueError, match="reserve"):
        measure(
            lambda ask: [ask(i, 0, 20) for i in range(48)],
            ARCHIVE,
            lambda i, t: Observation((0.0,) * t, t),
        )


@pytest.mark.parametrize("profile", ["counts", "curves", "short", "fresh"])
def test_all_paths_on_isolated_checkout(profile):
    path = records.STUDY / "models" / (profile + ".json")
    model = json.loads(path.read_text())
    b = plan_of(model)
    attrs = [(i,) * 7 for i in range(48)] if model["dimensions"] else None
    data = np.random.default_rng(7).normal(size=(48, max(32, b.checkpoints[-1])))
    box = Archive(data)
    suite = {"counts": "lc", "fresh": "fresh"}.get(profile, "nas")
    manifest = json.loads((records.STUDY / "comparisons.json").read_text())["panels"][suite]["arms"]
    policies = controls(profile, attrs, "fixture", forest={})
    assert sorted(policies) == manifest
    for name, policy in controls(profile, attrs, "fixture").items():
        row = measure(policy, b, box)
        levels = row["ledger"]["levels"]
        assert row["ledger"]["search"] + row["ledger"]["reserve"] == b.total
        if name == "fixed-6" and profile == "counts":
            assert levels.count(0) == 15 and levels.count(1) == 15 and levels.count(5) == 18
            (trial,) = row["events"][1]["reopened_if_funded"]
            assert levels[trial] == 5 and trial not in row["events"][0]["ranked"][:32]
        if name == "exchange":
            for i, k in enumerate(levels):
                data[i, k:] = 1e6
            masked = Archive(data)
            assert row["trace"] == digest(
                race(model, lambda i, start, stop: masked(i, stop), attributes=attrs)
            )


def test_checkpoint_recovery_and_alteration(tmp_path, monkeypatch):
    monkeypatch.setattr(records, "RUN", tmp_path)
    row = records.checkpoint("search", "x", "v1", lambda: {"a": 1})
    assert records.checkpoint("search", "x", "v1", None) == row
    with pytest.raises(ValueError):
        records.checkpoint("search", "x", "v2", None)
    key = records.bundle(tmp_path, "search", [row])
    assert dict(records.load(tmp_path, "search", key, "v1")) == {"x": {"a": 1}}
    (tmp_path / "search.jsonl.gz").write_bytes(b"bad")
    with pytest.raises(ValueError):
        list(records.load(tmp_path, "search", key, "v1"))


@pytest.mark.skipif(shutil.which("c++") is None, reason="requires a C++17 compiler")
def test_fresh_training_and_restart_are_independent():
    rng = np.random.default_rng(12)
    x = rng.normal(size=(120, 4))
    y = (x[:, 0] < x[:, 2]).astype("int32")
    part = np.repeat([0, 1, 2], [80, 20, 20])
    data = (x, y, part)
    net = prepare(data, "search")
    cfg = proposals("fixture", 0)[7]
    worker = Search(net, "fixture", 0)
    assert worker(7, 2).curve == worker(7, 10).curve[:2]
    joined = worker(7, 32).curve
    whole = net.advance(cfg, worker.seed, net.initial(), 0, 32)
    assert tuple(whole) == joined and len(worker.losses[7]) == 32
    changed = prepare((x, np.where(part == 2, 1 - y, y), part), "search")
    assert changed.advance(cfg, worker.seed, changed.initial(), 0, 32) == whole
    nets = {s: prepare(data, s) for s in ("same", "more")}
    result = confirm(nets, "fixture", 0, {7})
    assert len(result["fits"]["7"]) == 5
    gate(result["fits"], 7)
    wrong = copy.deepcopy(result["fits"])
    wrong["7"][0]["score"] += 0.1
    with pytest.raises(ValueError):
        gate(wrong, 7)
    result["fits"]["7"] = result["fits"]["-1"]
    assert not gate(result["fits"], 7)
    assert BASE != cfg
