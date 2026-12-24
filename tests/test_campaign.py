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


def test_failed_prefixes_release_attempts_but_never_release_a_patch(tmp_path):
    from arx.bridges import exports

    plan, model = tiny()
    plan["objective"]["margin"] = 1e6
    folder = tmp_path / "queue"
    kwargs = dict(model=model, reclaim=True)
    waiting = run_exchange(plan, ROOT, folder, freeze_only=True, **kwargs)
    freeze = read(folder / "freeze.json")
    original = waiting["selected"]
    assert freeze["priority"][:2] == original and sorted(freeze["priority"]) == list(range(6))
    assert not any((folder / "traces").glob("confirm-*.json"))
    with pytest.raises(ValueError, match="inputs changed"):
        run_exchange(plan, ROOT, folder, model=model)
    verdict = run_exchange(plan, ROOT, folder, **kwargs)
    assert verdict["units"] == 118 and verdict["verdict"] == "retain"
    assert verdict["queue"]["started"] == freeze["priority"]
    assert verdict["queue"]["diagnostics"] == 14
    assert verdict["comparisons"] == 20 and verdict["promoted"] == []
    trial = freeze["priority"][-1]
    decision = verdict["outcomes"][str(trial)]
    assert decision["pairs"] == 1 and decision["failure"]["gain"] <= 1e6
    from arx.terminal import explain

    report = explain(folder, trial)
    assert "Baseline mean" in report and "disqualified" in report
    assert "Trial outcome" not in report and "Missing pairs are unscored" in report
    assert "diagnostic" in explain(folder, original[0])
    assert not list((folder / "patches").glob("*.patch"))
    assert replay_exchange(folder) == verdict
    assert summary(folder, verified=True)["campaigns"][0]["original"] == original
    with pytest.raises(ValueError, match="partial confirmations"):
        exports(folder, str(trial), tmp_path / "certificate")
    bad = read(folder / "freeze.json")
    bad["priority"][-2:] = reversed(bad["priority"][-2:])
    (folder / "freeze.json").write_text(json.dumps(bad))
    with pytest.raises(ValueError, match="changed record"):
        replay_exchange(folder)


def test_resume_a_supplied_slate_and_read_its_terminal_proof(tmp_path):
    from arx.campaign import proposals
    from arx.cli import execute, parser
    from arx.contract import snapshot
    from arx.progress import present
    from arx.storage import remaining_space
    from arx.terminal import explain

    plan, model = tiny()
    options = {"data": "work/data"}
    choices = proposals(plan, snapshot(plan, ROOT)["recipe"], 6, 17, None)
    slate = [{"hypothesis": c["hypothesis"], "changes": c["recipe"]} for c in choices]
    seal = run_exchange(
        plan,
        ROOT,
        tmp_path,
        reclaim=True,
        model=model,
        slate=slate,
        options=options,
        freeze_only=True,
    )
    panel = summary(tmp_path)
    assert "Confirmation 0/30 jobs" in present(panel)
    panel["plan"]["evaluator"] = "nanochat"
    assert remaining_space(panel, tmp_path)["states"] == 90
    args = parser().parse_args(["resume", str(tmp_path), "--repo", str(ROOT)])
    verdict = execute(args)
    assert verdict["freeze"] == seal["freeze"]
    live = summary(tmp_path, verified=True)
    assert "Confirmation 30/30 jobs" in present(live)
    assert "Work 118/118 units" in present(live)
    assert "50/20" not in present(live)
    trial = verdict["queue"]["started"][0]
    assert f"--trace {trial}" in explain(tmp_path, trial)
    assert "arx explain" in present(live, str(trial))
    assert execute(args) == verdict


def test_exchange_inspection_matches_the_released_allocation():
    from arx.cli import execute, parser

    summary = execute(
        parser().parse_args(["inspect", "examples/packing/exchange.json", "--exchange"])
    )
    assert summary["proposals"] == 48
    assert summary["max_search_units"] == 1622
    assert summary["min_confirmation_jobs"] == 40
    assert summary["max_confirmation_jobs"] == 70
    assert summary["total_units"] == read(ROOT / "study/results/packing/verdict.json")["units"]
    with pytest.raises(ValueError, match="matching"):
        execute(parser().parse_args(["inspect", "examples/nanochat/plan.json", "--exchange"]))


@pytest.mark.parametrize("name,updates", [("nanochat", 4), ("rtl", 3)])
def test_decoder_search_shares_the_released_horizon(name, updates):
    from arx.cli import execute, parser

    path = ROOT / "examples" / name
    study, campaign = (read(path / f) for f in ("plan.json", "exchange.json"))
    for field in ("objective", "hardware", "scope", "evaluator"):
        assert study[field] == campaign[field]
    p = study["protocol"]
    assert p["long"] * p["quantum"] == 48 * updates
    invoice = execute(parser().parse_args(["inspect", str(path / "exchange.json"), "--exchange"]))
    assert invoice["steps"] == 3542 * updates
    assert invoice["checkpoint_storage"]["states"] == invoice["total_units"] == 3542


def test_resume_seeded_search_uses_original_fields_and_checks_inputs(tmp_path, monkeypatch):
    from arx import resume_exchange
    from arx.campaign import proposals
    from arx.cli import execute, parser

    plan, model = tiny()
    seal = run_exchange(plan, ROOT, tmp_path, model=model, freeze_only=True)
    record = read(tmp_path / "exchange.json")
    assert list(plan["scope"]["fields"]) != list(record["plan"]["scope"]["fields"])
    assert record["proposals"] != proposals(record["plan"], record["base"]["recipe"], 6, 17, None)

    def redraw(*args, **kwargs):
        raise AssertionError("a resume cannot redraw the roster")

    monkeypatch.setattr("arx.campaign.proposals", redraw)
    with pytest.raises(ValueError, match="inputs changed"):
        resume_exchange(tmp_path, ROOT, options={"fresh_worker": True})
    with pytest.raises(ValueError, match="original proposals"):
        resume_exchange(tmp_path, ROOT, options={"agent": "different"})
    assert not list((tmp_path / "traces").glob("confirm-*.json"))
    args = parser().parse_args(["resume", str(tmp_path), "--repo", str(ROOT)])
    verdict = execute(args)
    assert verdict["freeze"] == seal["freeze"]
    assert read(tmp_path / "exchange.json") == record
    assert replay_exchange(tmp_path) == resume_exchange(tmp_path, ROOT) == verdict
