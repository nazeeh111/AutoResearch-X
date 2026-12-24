"""Reject changed decisions, validation measurements and logged prices."""

from copy import deepcopy

import pytest

pytest.importorskip("numpy")
from study.repeat import fingerprint, reconcile  # noqa: E402


def test_normalize_host_meters_but_never_prices_seeds_or_outcomes():
    measurement = {
        "measured": {"wall_ns": 55},
        "events": [{"measured": 24.3}],
        "seed": 309,
        "selected": [2, 8],
        "reference": 1.45,
        "state": "abc",
        "ledger": {"levels": [0, 5], "logged_search": 35.0, "prepaid": [3, 6], "cpu_ns": 190},
        "cost": {"usd": 0, "wall_s": 1.5, "calls": 0, "attempts": 1},
    }

    def pack(row):
        return {"study": fingerprint({"first": row})}

    left = pack(measurement)
    other = deepcopy(measurement)
    other["measured"]["wall_ns"] += 1
    other["ledger"]["cpu_ns"] += 3
    other["cost"]["wall_s"] += 0.5
    assert reconcile(left, pack(other))["study"]["rows"] == 1
    for field, sub, value in [
        ("selected", 0, 8),
        ("seed", None, 308),
        ("events", 0, {"measured": 24.4}),
        ("reference", None, 1.451),
        ("state", None, "abd"),
        ("ledger", "logged_search", 35.1),
        ("ledger", "levels", [1, 4]),
        ("ledger", "prepaid", [4, 5]),
        ("cost", "usd", 1),
        ("cost", "attempts", 2),
        ("cost", "calls", 1),
    ]:
        row = deepcopy(other)
        if sub is None:
            row[field] = value
        else:
            row[field][sub] = value
        with pytest.raises(ValueError, match="mismatch in study"):
            reconcile(left, pack(row))
    with pytest.raises(ValueError, match="incomplete"):
        reconcile(left, {"study": {}})


def test_complete_repeat_requires_fresh_timed_panel_and_refuses_edited_summary(tmp_path):
    from pathlib import Path

    from study.repeat import main, verify_result

    local = tmp_path / "separate run"
    result = tmp_path / "verdict.json"
    args = ["--complete", "--work", str(local), "--out", str(result)]
    with pytest.raises(SystemExit) as missing:
        main(args)
    assert missing.value.code == 2 and not local.exists()

    for file in (
        "run/freeze.json",
        "refill/seal.json",
        "decoders/confirm.json.gz",
        "decoders/search.json.gz",
        "boundary/opponents.json.gz",
        "boundary/screen.json",
        "boundary/history.json",
    ):
        path = local / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"distinct")
    published = Path(__file__).resolve().parents[1] / "study/results/boundary"
    (local / "boundary/exam.json").write_bytes((published / "exam.json").read_bytes())
    with pytest.raises(ValueError, match="same timed receipts"):
        main(args)
    assert not result.exists()
    (local / "results.json").write_bytes(b'{"wins":1}')
    with pytest.raises(ValueError, match="changed derived result"):
        verify_result(local, "results.json", b'{"wins":0}')
    assert (local / "results.json").read_bytes() == b'{"wins":1}'
