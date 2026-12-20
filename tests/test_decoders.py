"""Test the full decoder funding and receipt path without opening a final dataset."""

import copy

import pytest

pytest.importorskip("numpy")
from study import decoders as d  # noqa: E402


def receipt(self, group, job, info, initial):
    # A deterministic mock worker. One candidate loses only on its final transfer seed.
    i = info["trial"]

    def state(t):
        return d.digest([job["seed"], job["split"], job["recipe"], t])

    assert initial == (state(job["start"]) if job["start"] else None)
    base = 2 if i == -1 else i / 100
    score = base + 1.0 / job["end"]
    if i == 0 and job["split"] == "transfer" and job["seed"] == d.seed(self.task, self.phase, 4):
        score += 3
    curve = [
        [t, base + 1.0 / t]
        for t in range(job["start"] + job["quantum"], job["end"] + 1, job["quantum"])
    ]
    row = dict(
        **info,
        **job,
        phase=self.phase,
        curve=curve,
        score=score,
        details={"targets": 10},
        checkpoint=state(job["end"]),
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


def test_decoder_replay_ignores_order_and_matches_each_paid_prefix(monkeypatch):
    from study.decoder_check import replay

    monkeypatch.setattr(d, "TASKS", ("nanochat",))
    monkeypatch.setattr(d.Runner, "execute", receipt)
    spec = {"tasks": {"nanochat": d.design("nanochat")}, "source": d.sources()}
    frozen = {**d.exercise(spec, "search"), "spec": spec}

    def full(task, i, job):
        q = job["quantum"]
        steps = list(range(q, job["end"] + 1, q))
        base = 2 if i == -1 else i / 100
        return {
            "states": {
                str(t): d.digest([job["seed"], job["split"], job["recipe"], t]) for t in steps
            },
            "curve": [[t, base + 1.0 / t] for t in steps],
        }

    assert frozen["nanochat"]["point-5"]["selected"] == list(range(5))
    assert replay("nanochat", frozen, full)["schedules"] == 8
    frozen["jobs"][7]["curve"][0][1] += 1
    with pytest.raises(ValueError, match="segmentation"):
        replay("nanochat", frozen, full)


def test_analytic_code_length_and_equal_size_target_swaps(monkeypatch):
    import numpy as np

    torch = pytest.importorskip("torch")
    state = pytest.importorskip("safetensors.numpy")
    from arx.training import score
    from scripts import reference_forward as rf
    from study.decoder_check import compare

    torch.set_num_threads(1)
    for task, n, count, step in [("nanochat", 32, 64, 192), ("rtl", 8, 40, 144)]:
        x = np.zeros((count, n + 2), dtype=np.uint8)
        truth = np.full((count, n), 49, dtype=np.uint8)
        with pytest.raises(ValueError, match="target bytes"):
            compare(truth, np.full_like(truth, 48))
        raw = state.save({"at": np.array(step)})
        monkeypatch.setattr(rf, "examples", lambda *_: (x, truth))
        for expected in (1.0, 8.0):
            logits = np.zeros((*x.shape, 256))
            if expected == 1.0:
                # P(49) = 255 / (255 + 255). Every known token costs exactly one bit.
                logits[:, -n:, 49] = np.log(255.0)
            monkeypatch.setattr(rf, "logits", lambda *_: logits)
            ref = rf.evaluate(raw, task, 0, "final", "relu2", None)
            val, info = score(lambda _: torch.from_numpy(logits), None, torch.tensor(truth).long())
            assert ref["loss"] == pytest.approx(expected, abs=1e-12)
            assert val == pytest.approx(expected, abs=1e-6)
            assert info["targets"] == ref["targets"] == n * count
