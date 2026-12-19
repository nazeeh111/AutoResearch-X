from pathlib import Path

import pytest
from test_protocol import project  # noqa: F401

from arx import run
from arx.common import atomic, digest, read
from scripts import readout


def test_readout_binds_all_roles_and_resumes_after_completed_study(project, tmp_path, monkeypatch):  # noqa: F811
    plan, repo, source = project
    plan["budget"].update(seconds=300, reserve_seconds=220)
    run(plan, repo, source, policies=["fixed", "schedule"], freeze_only=True)
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    monkeypatch.setattr(readout, "PRIMARY", digest(read(source / "study.json")))
    monkeypatch.setattr(readout, "ORIGINAL", digest(read(source / "freeze.json")))
    monkeypatch.setattr(readout, "E", tmp_path)
    study = tmp_path / "readout"
    readout.lock(source, study)
    header, freeze, timing = readout.preflight(source, study, choices=True)
    assert not (study / "decisions.json").exists()
    with pytest.raises(ValueError):
        readout.lock(source, study)
    gate = {"panels": {"bytes": {"freeze": readout.ORIGINAL}}, "readout": readout.commitment(study)}
    atomic(tmp_path / "text-freeze.json", gate)
    readout.train(source, study, tmp_path)
    before = readout.verify_records(study)
    assert "settings" in before["r000-fixed"]
    log, missing, cap = readout.validate(header, study, freeze, timing, "r000-fixed", finished=True)
    assert not missing and len(log.rows) == 20 and log.spent <= cap
    assert all(r["start"] == 0 and r["cost"]["calls"] == 0 for r in log.rows)
    readout.train(source, study, tmp_path)
    assert before == readout.verify_records(study)
    run(plan, repo, source, policies=["fixed", "schedule"])
    readout.preflight(source, study, choices=True)
    with pytest.raises(ValueError, match="test already complete"):
        readout.lock(source, tmp_path / "too-late")
    timing["reranking_s"]["r000-fixed"] += 10
    atomic(study / "timing.json", timing)
    with pytest.raises(ValueError, match="not frozen"):
        readout.verify_records(study)
