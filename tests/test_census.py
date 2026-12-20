"""Discriminating pre-assessment checks for the additional experiments."""

import json
import math

import pytest

from arx.challenge import audit_weights, missed_fraction

pytest.importorskip("numpy")
from study import census, gate, misses  # noqa: E402


def test_identical_scores_have_equal_softmax_probability():
    tied = census.entropy([0.7] * 43)
    assert tied == (1 / 43,) * 43
    assert math.sumprod(tied, [1] + [0] * 42) == 1 / 43
    assert sum(1 / x for x in tied[1:]) <= 2 * 42 * 42
    p = audit_weights(1e-100, [0, 5e-101], inflation=1e300)
    assert all(x > 0 for x in p) and math.isfinite(missed_fraction(p, 1, True))


@pytest.mark.parametrize(
    "marker",
    [
        "costs/124-confirm.start",
        "costs/124-confirm.json",
        "parts/confirm/a.json.gz",
        "attempts/fit/x.start",
        "parts/fit/x.json.gz",
        "../final/b.bin",
        "outcomes.jsonl.gz",
    ],
)
def test_partial_assessment_prevents_freeze(tmp_path, marker, monkeypatch):
    root = tmp_path / "run"
    root.mkdir()
    monkeypatch.setattr(gate, "bundle_id", lambda _: {"a": "b"})
    gate.unopened(root)
    path = root / marker
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(b"")
    with pytest.raises(ValueError, match="assessment already started"):
        gate.barrier(root, create=True)
    assert not (root / "barrier.json").exists()


def test_earlier_dispatch_and_changed_freeze_fail_closed(tmp_path, monkeypatch):
    root = tmp_path / "run"
    root.mkdir()
    monkeypatch.setattr(gate, "bundle_id", lambda _: {"a": "b"})
    expected = gate.barrier(root, create=True)
    path = root / "costs"
    path.mkdir()
    t = json.loads((root / "barrier.json").read_text())["sealed_ns"]
    (path / f"{t + 1}-confirm.start").touch()
    assert gate.barrier(root) == expected
    (path / f"{t - 1}-confirm.start").touch()
    with pytest.raises(ValueError, match="earlier assessment"):
        gate.barrier(root)
    monkeypatch.setattr(gate, "bundle_id", lambda _: {"a": "c"})
    with pytest.raises(ValueError, match="changed post-freeze"):
        gate.barrier(root)


def test_joint_miss_and_transfer_accounting():
    def model(ids):
        return {
            "selected": ids,
            "events": [{"at": 1, "ranked": list(range(48))}],
            "ledger": {"levels": [2 if j in ids else 1 for j in range(48)]},
        }

    arms = {"exchange": model([0, 1, 2]), "other": model([1, 2, 3])}
    case = {"profile": "fresh", "live": {"quality": [[-i] for i in range(48)]}, "arms": arms}
    fits = {str(i): [{"reference": -1.1} for _ in range(5)] for i in range(48)}
    fits["-1"] = [{"reference": -1.0} for _ in range(5)]
    for i in (0, 3, 5):
        fits[str(i)] = [{"reference": -0.9} for _ in range(5)]
    fits["1"] = [{"reference": -0.9}] * 3 + [{"reference": -1.0}, {"reference": -1.2}]
    fits["2"] = [{"reference": -1.1}] * 3 + [{"reference": -0.9}] * 2
    totals, each = misses.count(case, {"fits": fits})
    assert totals["eligible"] == 3 and totals["unseen_by_all"] == 1
    assert totals["original_sweep"] == 4
    assert totals["lost_transfer"] == totals["strict_loss"] == totals["gained_transfer"] == 1
    assert each["exchange"]["missed"] == each["other"]["missed"] == 2
    assert totals["pairs"] == 1128 and totals["discordant_hits"] == 5
    assert totals["reversed"] > 0 and totals["tied"] > 0


def test_assessment_output_without_dispatched_intent_is_invalid(tmp_path, monkeypatch):
    root = tmp_path / "run"
    root.mkdir()
    monkeypatch.setattr(gate, "bundle_id", lambda _: {"a": "b"})
    gate.barrier(root, create=True)
    (root / "complete.json").touch()
    with pytest.raises(ValueError, match="missing assessment intent"):
        gate.barrier(root)
