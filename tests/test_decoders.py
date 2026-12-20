"""Test the full decoder funding and receipt path without opening a final dataset."""

import copy

import pytest

pytest.importorskip("numpy")
from study import decoders as d  # noqa: E402


def receipt(self, group, job, info, initial):
    # A deterministic mock worker. One candidate loses only on its final transfer seed.
    i = info["trial"]
    score = (2 if i == -1 else i / 100) + 1.0 / job["end"]
    if i == 0 and job["split"] == "transfer" and job["seed"] == d.seed(self.task, self.phase, 4):
        score += 3
    curve = [
        [t, score] for t in range(job["start"] + job["quantum"], job["end"] + 1, job["quantum"])
    ]
    row = dict(
        **info,
        **job,
        phase=self.phase,
        curve=curve,
        score=score,
        details={"targets": 10},
        checkpoint=d.digest(job),
        cost=dict(calls=0, usd=0, wall_s=1, authorized_s=3000),
    )
    if self.phase == "confirm":
        row["reference"] = {"loss": score, "targets": 10}
    return row


def test_separate_controls_freeze_and_replay(monkeypatch):
    spec = {"tasks": {"rtl": d.design("rtl")}, "source": d.sources()}
    monkeypatch.setattr(d, "TASKS", ("rtl",))
    monkeypatch.setattr(d.Runner, "execute", receipt)
    seal = d.exercise(spec, "search")
    assert {x["split"] for x in seal["jobs"]} == {"dev"}
    assert all(a["ledger"]["search"] + a["ledger"]["reserve"] == 1527 for a in seal["rtl"].values())
    assert all(j["start"] == 0 or j["initial"] for j in seal["jobs"])
    results = d.exercise(spec, "confirm", seal)
    assert len(results["jobs"]) == 10 * (1 + len(results["rtl"]))
    assert {x["seed"] for x in results["jobs"]}.isdisjoint(x["seed"] for x in seal["jobs"])
    assert all(x["start"] == 0 and x["end"] == 144 for x in results["jobs"])
    assert results["rtl"]["0"]["verdict"] == "retain"
    assert results["rtl"]["1"]["verdict"] == "promote"
    monkeypatch.delattr(d.Runner, "execute")
    d.exercise(spec, "search", recorded=seal)
    d.exercise(spec, "confirm", seal, results)
    bad = copy.deepcopy(seal)
    bad["rtl"]["exchange"]["selected"][0] += 1
    with pytest.raises(ValueError, match="shortlist"):
        d.exercise(spec, "search", recorded=bad)
    results["jobs"][-1]["reference"]["loss"] += 0.2
    with pytest.raises(ValueError, match="independent score"):
        d.exercise(spec, "confirm", seal, results)


def test_decoder_cases_share_no_terminal_seeds():
    starts = [
        d.seed(t, p, i)
        for t in d.TASKS
        for p, count in (("search", 2), ("confirm", 5))
        for i in range(count)
    ]
    assert len(set(starts)) == 14
    for task in d.TASKS:
        case = d.design(task)
        assert len({d.digest(r) for r in case["recipes"] + [case["baseline"]]}) == 49
