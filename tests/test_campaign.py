"""Exercise the public runner with real workers and a small funded slate."""

import json
from pathlib import Path

import pytest

from arx import replay_exchange, run_exchange
from arx.common import read
from arx.dashboard import summary
from arx.tickets import default_model

ROOT = Path(__file__).resolve().parents[1]


def tiny():
    plan = read(ROOT / "examples/simulator/plan.json")
    plan["protocol"].update(quantum=1, history=0, long=3)
    plan["budget"]["search"] = 28
    model = default_model()
    model["budget"].update(size=6, warm=4, checkpoints=[2], slots=2, horizon=3)
    model["retention"] = [[]]
    return plan, model


def test_end_to_end_replay(tmp_path, monkeypatch):
    from arx.worker import Runtime

    plan, model = tiny()
    options = dict(model=model, audit=True)
    seal = run_exchange(plan, ROOT, tmp_path, freeze_only=True, **options)
    assert not any((tmp_path / "traces").glob("confirm-*.json"))
    assert replay_exchange(tmp_path) == seal
    assert len(summary(tmp_path)["campaigns"][0]["nominees"]) == 2
    execute = Runtime.execute

    def terminal_only(self, job, *args):
        assert self.phase == "confirm" and job["start"] == 0 and job["end"] == 3
        assert job["split"] in ("final", "transfer")
        return execute(self, job, *args)

    monkeypatch.setattr(Runtime, "execute", terminal_only)
    verdict = run_exchange(plan, ROOT, tmp_path, **options)
    assert verdict["freeze"] == seal["freeze"]
    assert verdict["units"] == 118
    assert verdict["audit_estimate"] is not None
    assert replay_exchange(tmp_path) == verdict
    state = summary(tmp_path, verified=True)
    assert state["verified"] and len(state["campaigns"][0]["outcomes"]) == 2
    assert len(list((tmp_path / "patches").glob("*.patch"))) == len(verdict["promoted"])
    assert run_exchange(plan, ROOT, tmp_path, **options) == verdict
    with pytest.raises(ValueError, match="inputs changed"):
        run_exchange(plan, ROOT, tmp_path, seed=9, **options)
    bad = read(tmp_path / "freeze.json")
    bad["selected"].reverse()
    (tmp_path / "freeze.json").write_text(json.dumps(bad))
    with pytest.raises(ValueError, match="changed record"):
        replay_exchange(tmp_path)


def test_frozen_search_cannot_repeat_lost_effect(tmp_path):
    plan, model = tiny()
    run_exchange(plan, ROOT, tmp_path, model=model, freeze_only=True)
    (tmp_path / "traces/search-0.json").rename(tmp_path / "missing.json")
    with pytest.raises(ValueError, match="missing paid"):
        run_exchange(plan, ROOT, tmp_path, model=model)
    assert not (tmp_path / "verdict.json").exists()


def test_out_of_scope_or_unfunded_proposals_never_start(tmp_path):
    plan, model = tiny()
    plan["budget"]["search"] = 27
    with pytest.raises(ValueError, match="28 search units"):
        run_exchange(plan, ROOT, tmp_path, model=model)
    plan["budget"]["search"] = 28
    with pytest.raises(ValueError, match="unknown change"):
        run_exchange(
            plan,
            ROOT,
            tmp_path,
            model=model,
            slate=[{"changes": {"split": "final"}, "hypothesis": "no"}] * 6,
        )
    assert not (tmp_path / "traces").exists()
