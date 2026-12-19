from __future__ import annotations

import copy
import subprocess
from pathlib import Path

import pytest

from arx import recompute, replay, run, trace
from arx.common import atomic, decode, digest, read
from arx.contract import decision, enforce, snapshot, validate
from arx.ledger import Ledger
from arx.study import assignment
from arx.tasks import corpus, evaluate
from arx.worker import Runtime, runtime_identity

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def project(tmp_path):
    repo = tmp_path / "target"
    repo.mkdir()
    plan = read(ROOT / "examples/simulator/plan.json")
    plan["scope"]["file"] = "recipe.json"
    plan["budget"]["search"] = 5
    plan["protocol"]["history"] = 3
    (repo / "recipe.json").write_bytes((ROOT / "examples/simulator/recipe.json").read_bytes())
    (repo / "trap.py").write_text("raise AssertionError('candidate imported')")

    def git(*args):
        subprocess.check_call(["git", "-C", repo, *args])

    git("init", "-q")
    git("add", "recipe.json", "trap.py")
    git("-c", "user.name=Local", "-c", "user.email=none@example.org", "commit", "-qm", "input")
    return plan, repo, tmp_path / "out"


def test_resume_and_independent_replay(project):
    plan, repo, out = project
    frozen = run(plan, repo, out, freeze_only=True)
    assert not (out / "decisions.json").exists()
    logs = read(out / "traces/r000-arx.json")["rows"]
    assert all(r["split"] == "dev" for r in logs)
    assert frozen["campaigns"]["r000-arx"]["count"] == 7
    (repo / "recipe.json").write_text("not a committed input")
    result = run(plan, repo, out)
    assert result == replay(out)
    t = trace(out, "r000-arx")
    assert len(t["confirmation"]) == 20
    assert all(x["start"] == 0 and x["end"] > t["search_steps"] for x in t["confirmation"])
    assert recompute(out, "r000-arx", out.parent / "cold")["max_error"] == 0
    before = (out / "traces/r000-arx.json").read_bytes()
    assert run(plan, repo, out) == result
    assert (out / "traces/r000-arx.json").read_bytes() == before
    for path in (
        "decisions.json",
        "freeze.json",
        "traces/r000-arx.json",
        "calibration.json",
        "study.json",
    ):
        f = out / path
        saved = f.read_bytes()
        obj = read(f)
        if path == "decisions.json":
            obj["r000-arx"]["verdict"] = "counterfeit"
        elif path == "freeze.json":
            obj["campaigns"]["r000-arx"]["recipe"]["speed"] = 0.4
        elif path.startswith("traces"):
            obj["rows"][-1]["score"] -= 0.01
        elif path == "calibration.json":
            obj["seconds"] += 0.5
        else:
            obj["plan"]["objective"]["margin"] += 0.25
        atomic(f, obj)
        with pytest.raises(ValueError):
            replay(out)
        atomic(f, saved)
    assert replay(out) == result


def test_nonpositive_transfer_retains_baseline(project):
    plan, _, _ = project
    good = [{"seed": i, "baseline": 1.2, "candidate": 0.98} for i in range(5)]
    transfer = copy.deepcopy(good)
    pairs = {"final": good, "transfer": transfer}
    assert decision(plan, pairs)["verdict"] == "promote"
    transfer[4]["candidate"] = 1.2
    assert decision(plan, pairs)["verdict"] == "retain"
    plan["objective"]["direction"] = "max"
    for r in good + transfer:
        r.update(candidate=2)
    assert decision(plan, pairs)["verdict"] == "promote"
    transfer[0]["seed"] = 1
    with pytest.raises(ValueError):
        decision(plan, pairs)


def test_invalid_scopes_and_limits(project):
    plan, repo, _ = project
    base = read(repo / "recipe.json")
    validate(plan, base)
    for candidate in (
        {**base, "budget": 10},
        {**base, "speed": True},
        {**base, "speed": 50},
        {**base, "script": "print(1)"},
        {**base, "speed": float("inf")},
        {},
    ):
        with pytest.raises(ValueError):
            enforce(plan, base, candidate)
    for path in (
        "../test.json",
        "/etc/test.json",
        "a/../../b.json",
        ".git/config.json",
        "recipe.py",
        "trap.py",
    ):
        bad = copy.deepcopy(plan)
        bad["scope"]["file"] = path
        with pytest.raises(ValueError):
            snapshot(bad, repo)
    for k, v in [
        ("seconds", 0),
        ("reserve_seconds", 400),
        ("search", True),
        ("hourly_usd", 1),
        ("max_usd", -1),
    ]:
        bad = copy.deepcopy(plan)
        bad["budget"][k] = v
        with pytest.raises(ValueError):
            validate(bad, base)
    for text in ('{"q":1,"q":2}', '{"q":NaN}', '{"q":1e999}'):
        with pytest.raises(ValueError):
            decode(text)
    with pytest.raises(ValueError):
        runtime_identity({"ssh": "-o ProxyCommand=true"})


def test_worker_cannot_open_test_in_search(project):
    plan, repo, _ = project
    rt = Runtime("search", {})
    job = assignment(
        {"plan": plan, "base": snapshot(plan, repo)}, read(repo / "recipe.json"), 45, 3, "final"
    )
    try:
        with pytest.raises(ValueError, match="split boundary"):
            rt.execute(job, None, 30, None)
    finally:
        rt.close()


def test_fail_closed_timeout_and_reserve(project):
    plan, repo, out = project
    plan["protocol"]["history"] = 0
    plan["budget"].update(seconds=10, reserve_seconds=9)
    plan["evaluator"] = "external"
    slow = out.parent / "slow.py"
    slow.write_text("import time\ntime.sleep(60)\n")
    result = run(plan, repo, out, options={"evaluator": slow})
    assert result["r000-arx"]["verdict"] == "retain"
    rows = read(out / "traces/r000-arx.json")["rows"]
    assert len(rows) == 1 and rows[0]["error_type"] == "TimeoutError"
    assert result == replay(out)


def test_last_effect_checked(project):
    plan, repo, out = project
    run(plan, repo, out, freeze_only=True)
    ledger = Ledger(out, "r000-arx", digest(read(out / "study.json")))
    assert ledger.recover("any-new") is None
    prior = read(ledger.pending)
    prior["state"]["result"]["score"] = 42
    prior["hash"] = digest(prior["state"])
    atomic(ledger.pending, prior)
    with pytest.raises(ValueError, match="stale effect"):
        ledger.recover("any-new")


def test_incremental_equals_whole():
    for name in ("routing", "simulator"):
        p = read(ROOT / f"examples/{name}/plan.json")
        base = read(ROOT / f"examples/{name}/recipe.json")
        h = {"plan": p, "base": {"recipe": base}}
        score = evaluate(assignment(h, base, 123), ".")[0]["score"]
        ext = assignment(h, base, 123, 2, start=1)
        ext["previous_score"] = score
        full = assignment(h, base, 123, 2)
        assert evaluate(ext, ".")[0]["score"] == pytest.approx(evaluate(full, ".")[0]["score"])


def test_split_digest(tmp_path):
    (tmp_path / "dev").write_text("replacement")
    with pytest.raises(ValueError, match="protected dev"):
        corpus(tmp_path, "dev")
