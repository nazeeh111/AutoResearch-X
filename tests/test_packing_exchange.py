"""The adapter uses the Git blob and reuses each verified receipt on resume."""

import json

import pytest

from examples.packing import second_look


def test_packing_resume_and_broken_receipt(tmp_path, monkeypatch):
    first = second_look.experiment(tmp_path)
    assert all((tmp_path / f).is_file() for f in ("slate.json", "freeze.json", "verdict.json"))
    assert first["search"] + first["confirmation"] == 1527
    assert first["baseline"] == 244
    assert (tmp_path / "confirmed.patch").exists() == bool(first["passed"])

    def no_call(_):
        raise AssertionError("tried to repeat committed work")

    monkeypatch.setattr(second_look, "measure", no_call)
    assert second_look.experiment(tmp_path) == first
    receipt = next(tmp_path.glob("*-final-*.json"))
    row = json.loads(receipt.read_text())
    row["payload"][0] = 999
    receipt.write_text(json.dumps(row))
    with pytest.raises(ValueError, match="altered receipt"):
        second_look.experiment(tmp_path)
