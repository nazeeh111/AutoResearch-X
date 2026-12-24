"""Price the actual frozen schedules before reading any confirmation outcome."""

import copy

import pytest

pytest.importorskip("numpy")

from arx.common import digest  # noqa: E402
from study import decoder_artifacts as proof  # noqa: E402


def test_every_decoder_path_is_fully_debited():
    d = proof.d
    frozen, _ = d.run(d.PUBLIC, "search", True)
    for task in d.TASKS:
        jobs = proof.jobs(task, frozen)
        q = jobs[0]["quantum"]
        assert proof.spent(jobs, q)["jobs"] == len(jobs)
        for name, arm in frozen[task].items():
            # Synthetic terminal ledger at one second per start, plus one
            # second per independent reduction. No terminal data in this test.
            bill = [
                {"trial": i, "cost": {"wall_s": 1}, "reference": {"wall_s": 1}}
                for i in [-1, *arm["selected"]]
                for _ in range(10)
            ]
            result = {"adopt": arm["selected"][0], "target": True}
            entry = proof.price(arm, name, task, jobs, bill, q, result)
            assert entry["work"] == 3542
            assert entry["restricted_s"] == entry["target_s"]
            assert entry["worker_and_controller_s"] - entry["target_s"] == pytest.approx(
                20 * (len(arm["selected"]) - 1)
            )
            with pytest.raises(ValueError, match="incomplete"):
                proof.price(arm, name, task, jobs, bill[:-1], q, result)
            changed = copy.deepcopy(arm)
            changed["ledger"]["search"] += 1
            with pytest.raises(ValueError, match="search bill"):
                proof.price(changed, name, task, jobs, bill, q, result)


def test_unrelated_metadata_cannot_ship_inside_weights():
    np = pytest.importorskip("numpy")
    st = pytest.importorskip("safetensors.numpy")
    block = {
        k + ".example": np.zeros(4, dtype="f4") for k in ("step", "w", "exp_avg", "exp_avg_sq")
    }
    block["at"] = np.array(5, dtype="i8")
    raw = st.save(block)
    proof.inspect_state(raw, digest(raw))
    extra = st.save(block, metadata={"note": "unrelated"})
    with pytest.raises(ValueError, match="unexpected"):
        proof.inspect_state(extra, digest(extra))
    with pytest.raises(ValueError, match="trailing"):
        proof.inspect_state(raw + b"x", digest(raw + b"x"))
