import copy

import pytest
from test_protocol import project  # noqa: F401

from arx import replay, run
from arx.artifacts import bundle, promotion
from arx.audit import verify_search
from arx.common import read
from arx.ledger import Ledger
from arx.worker import Runtime


def test_prior_failure_stops_before_final(project):  # noqa: F811
    plan, repo, out = project
    plan["evaluator"] = "external"
    err = repo.parent / "failure.py"
    err.write_text("import sys\nfor line in sys.stdin: print('{\"score\":true}',flush=True)\n")
    actual = run(plan, repo, out, options={"evaluator": err})
    assert actual["r000-arx"]["verdict"] == "retain"
    assert read(out / "traces/r000-arx.json")["rows"] == []
    assert len(read(out / "traces/history.json")["rows"]) == 1
    assert replay(out) == actual
    with pytest.raises(ValueError, match="did not pass"):
        promotion(out, "r000-arx", repo.parent / "bad.patch")


def test_scheduler_link_is_verified(project):  # noqa: F811
    plan, repo, out = project
    plan["protocol"]["history"] = 0
    freeze = run(plan, repo, out, freeze_only=True)
    h = read(out / "study.json")
    rows = read(out / "traces/r000-arx.json")["rows"]
    seal = freeze["campaigns"]["r000-arx"]
    assert any(row["cost"]["calls"] == 0 for row in rows[2:])
    verify_search(h, rows, 0, "arx", [], None, seal)
    for change in ("stopped", "parent", "logits"):
        tampered = copy.deepcopy(rows)
        r = tampered[3]
        if change == "stopped":
            r.pop("stopped")
        elif change == "parent":
            r["parent"] = "s002" if r["parent"] != "s002" else "s001"
        else:
            r["agent"]["logits"][0] += 1
        with pytest.raises(ValueError):
            verify_search(h, tampered, 0, "arx", [], None, seal)


def test_ambiguous_proposal_not_reissued(project):  # noqa: F811
    plan, repo, out = project
    lgr = Ledger(out, "r000-arx", "example")
    rt = Runtime("search", {})

    class Interrupted:
        def infer(self, *a):
            raise KeyboardInterrupt()

        def close(self):
            pass

    def make(infer):
        infer({}, 7)
        raise AssertionError("duplicate inference")

    with pytest.raises(KeyboardInterrupt):
        lgr.run("s002", make, Interrupted(), 30, plan, "search")
    row = lgr.run("s002", make, rt, 30, plan, "search")
    assert row["cost"]["calls"] == 1 and row["cost"]["attempts"] == 2
    assert "no resubmission" in row["error"]


def test_staged_result_is_adopted_without_running(project):  # noqa: F811
    _, repo, out = project
    log = Ledger(out, "r000-arx", "original")
    row = {"id": "s000", "example": 17}
    log.save_intent({"stage": "done", "id": "s000", "result": row, "parent": log.head})
    adopted = log.run("s000", None, None, 0, None, "search")
    assert adopted == row and Ledger(out, "r000-arx", "original").rows == [row]


def test_public_archive_has_no_pending_files(project):  # noqa: F811
    plan, repo, out = project
    plan["protocol"]["history"] = 0
    expected = run(plan, repo, out)
    dst = out.parent / "export"
    bundle(out, dst)
    assert not (dst / "private").exists() and not (dst / ".lock").exists()
    assert replay(dst) == expected


def test_expired_attempt_with_a_returned_ranking_is_never_billed_twice(project, monkeypatch):  # noqa: F811
    """Regression for a host error after inference but before the last job committed."""
    import time

    from arx.audit import cost_check

    plan, _, out = project
    calls = []

    class Interrupted:
        def infer(self, offer, seed):
            calls.append(seed)
            return {"tokens": 384, "logits": [0.0] * 8}

        def execute(self, *args):
            raise TimeoutError("time limit")

        def close(self):
            raise PermissionError("process interrupted")

    def build(infer):
        return {"split": "dev"}, {"agent": infer({}, 13)}, None

    log = Ledger(out, "r000-tpe", "source")
    with pytest.raises(PermissionError):
        log.run("s013", build, Interrupted(), 12, plan, "search")
    saved = log.recover("s013")
    assert not log.rows and saved["stage"] == "running"
    assert saved["calls"] == 1 and saved["info"]["agent"]["tokens"] == 384
    now = time.time() + 3600
    monkeypatch.setattr(time, "time", lambda: now)
    reopened = Ledger(out, "r000-tpe", "source")
    row = reopened.run("s013", build, Runtime("search", {}), 12, plan, "search")
    cost_check(row, plan)
    assert calls == [13] and row["cost"]["calls"] == 1 and row["cost"]["attempts"] == 2
    assert row["agent"] == saved["info"]["agent"] and row["error_type"] == "TimeoutError"
    assert row["cost"]["authorized_s"] == 12
    assert row["cost"]["wall_s"] - row["cost"]["overrun_s"] == pytest.approx(12)
    assert reopened.failed and reopened.recover("closed") is None
