"""Threats that require more than a successful end-to-end smoke run."""

import copy
import subprocess

import pytest
from test_protocol import project  # noqa: F401

from arx import replay, run
from arx.common import atomic, digest, read
from arx.contract import decode_recipe, patch
from arx.ledger import Ledger
from arx.provenance import checkpoint_check, engine


def test_previous_bank_no_test_access(project, tmp_path):  # noqa: F811
    plan, repo, out = project
    plan["protocol"]["history"] = 2
    run(plan, repo, out, seed=5, freeze_only=True)
    prior = tmp_path / "development"
    # No decision, freeze or confirmation records are provided.
    for path in ("study.json", "traces/history.json"):
        atomic(prior / path, (out / path).read_bytes())
    next_root = tmp_path / "second"
    done = run(plan, repo, next_root, seed=6, options={"prior": prior})
    assert done == replay(next_root)
    assert read(next_root / "study.json")["reuse"]["seed"] == 5
    assert (
        read(next_root / "traces/history.json")["rows"]
        == read(prior / "traces/history.json")["rows"]
    )
    assert done == run(plan, repo, next_root, seed=6)
    bad = copy.deepcopy(plan)
    bad["objective"]["target"] = 0.99
    with pytest.raises(ValueError, match="incompatible prior objective"):
        run(bad, repo, tmp_path / "bad", options={"prior": prior})
    forged = read(prior / "traces/history.json")
    forged["rows"][-1]["split"] = "transfer"
    atomic(prior / "traces/history.json", forged)
    with pytest.raises(ValueError, match="changed campaign"):
        run(plan, repo, tmp_path / "changed", options={"prior": prior})


def test_divergent_baseline_gets_retain_receipt(project):  # noqa: F811
    plan, repo, out = project
    plan["evaluator"] = "external"
    plan["protocol"]["history"] = 0
    evaluator = out.parent / "unstable.py"
    evaluator.write_text(
        'import sys,json\nfor i,line in enumerate(sys.stdin):print(json.dumps({"score":i}),flush=True)\n'
    )
    result = run(plan, repo, out, options={"evaluator": evaluator})
    assert result["r000-arx"]["verdict"] == "retain"
    rows = read(out / "traces/r000-arx.json")["rows"]
    assert len(rows) == 2 and rows[-1]["error_type"] == "BaselineMismatch"
    assert replay(out) == result


def test_agent_cannot_edit_controller_or_override_limit(project):  # noqa: F811
    plan, repo, out = project
    plan["protocol"]["history"] = 0
    driver = out.parent / "driver.py"
    driver.write_text(
        'import sys\nfor line in sys.stdin:print(\'{"candidate":{"speed":1.0,"price":0,"budget":999},"tokens":1}\',flush=True)\n'
    )
    result = run(plan, repo, out, options={"agent": driver})
    rows = read(out / "traces/r000-arx.json")["rows"]
    assert len(rows) == 3 and "outside" in rows[-1]["error"]
    assert rows[-1]["cost"]["calls"] == 1
    assert result["r000-arx"]["verdict"] == "retain"
    assert replay(out) == result


def test_python_literals_are_scoped_and_patch_applies(tmp_path):
    plan = {
        "scope": {"file": "module.py", "fields": {"RATE": [0.5, 1.5], "K": [1, 2]}},
        "evaluator": "external",
    }
    raw = '"""μ"""\nRATE: float = 0.5  # keep me\nK = 1\nraise RuntimeError("do not import")\n'
    base = decode_recipe(plan, raw)
    assert base == {"RATE": 0.5, "K": 1}
    f = tmp_path / "module.py"
    f.write_text(raw)
    diff = patch(plan, dict(recipe=base, raw=raw), {"RATE": 1.5, "K": 1})
    subprocess.run(["git", "apply", "--check", "-"], input=diff.encode(), cwd=tmp_path, check=True)
    subprocess.run(["git", "apply", "-"], input=diff.encode(), cwd=tmp_path, check=True)
    assert f.read_text() == raw.replace("0.5", "1.5")
    with pytest.raises(ValueError):
        decode_recipe(plan, raw.replace("0.5", "float('0.5')"))
    with pytest.raises(ValueError):
        decode_recipe(plan, raw + "K = 2\n")


def test_disturbed_version_and_missing_weights(project):  # noqa: F811
    plan, repo, out = project
    from arx.study import setup

    header = setup(plan, repo, "HEAD", {}, 10, ["arx"], 1)
    header["source"] = "1" * 64
    with pytest.raises(ValueError, match="wrong controller"):
        engine(header)
    header["plan"]["evaluator"] = "nanochat"
    led = Ledger(out, "r000-arx", digest(header))
    key = led.store(b"not executed")
    row = {"id": "example", "checkpoint": key}
    led.commit({"parent": led.head, "id": row["id"], "result": row})
    assert checkpoint_check(out, header, "r000-arx")["verified"] == 1
    f = led.folder / (key + ".safetensors")
    f.write_bytes(b"changed")
    with pytest.raises(ValueError, match="checkpoint mismatch"):
        checkpoint_check(out, header, "r000-arx")
    f.rename(led.folder / "moved")
    with pytest.raises(FileNotFoundError):
        checkpoint_check(out, header, "r000-arx")


def test_offer_replay_with_archive_recipes(project, monkeypatch):  # noqa: F811
    from arx.policy import proposal

    plan, repo, out = project
    base = read(repo / "recipe.json")
    rows = [
        dict(id="s000", action="baseline", recipe=base, split="dev", score=1.0),
        dict(id="s001", action="branch", recipe={**base, "speed": 0.5}, split="dev", score=0.9),
    ]
    offer = proposal(plan, base, rows, [], "openevolve", 42, 0, archive=("s001", ["s000"]))
    assert offer["inspirations"] == [base]
    saved = [next(row["id"] for row in rows if row["recipe"] == r) for r in offer["inspirations"]]
    assert (
        proposal(plan, base, rows, [], "openevolve", 42, 0, archive=(offer["parent"], saved))
        == offer
    )


def test_aggregate_money_authorization(project):  # noqa: F811
    p, repo, out = project
    p["budget"].update(proposal_usd=0.1, max_usd=0.5)
    with pytest.raises(ValueError, match="total study"):
        run(p, repo, out, policies=["fixed", "memory"])
    assert not (out / "study.json").exists()
