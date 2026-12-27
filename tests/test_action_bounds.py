"""Checks for the post-study distinction between a move and a stopped branch."""

from pathlib import Path

import pytest

from arx.bounds import identify, possible_moves
from arx.common import digest, read
from scripts.actions import compare, simulated
from scripts.replay_interventions import restore, snapshot
from scripts.summary import reservations

ROOT = Path(__file__).resolve().parents[1]
E = ROOT / "evidence"


def test_duplicate_recipe_can_restore_an_old_move_even_after_parent_changes():
    first = {"x": 0}
    prefix = [{"recipe": first, "id": "s000"}, {"recipe": first, "id": "s001"}]
    offer = {"choices": [first, {"x": 1}], "action": "branch", "parent": "s001"}
    original = {"action": "replicate", "parent": "s000", "recipe": digest(first)}
    allowed = possible_moves(prefix, offer)
    assert allowed[0] == original
    assert identify(original, allowed) is None
    assert identify(original, allowed[:1]) is False
    assert identify(original, allowed[1:]) is True
    assert identify({**original, "parent": "s001"}, allowed) is True
    with pytest.raises(ValueError, match="empty"):
        identify(original, [])


def test_separate_changes_match_all_saved_interventions():
    s = {"action": "branch", "parent": "x", "recipe": {"x": 1}, "stopped": []}
    assert compare(s, s) == "neither"
    assert compare(s, {**s, "stopped": ["old"]}) == "stop_only"
    assert compare(s, {**s, "parent": "y"}) == "move_only"
    assert compare(s, {**s, "parent": "y", "stopped": ["old"]}) == "both"
    data = simulated(E / "interventions")
    assert data == read(E / "analysis/actions.json")["report"]["simulated"]
    total = data["all"]
    assert total["next_move"] == total["move_only"] + total["both"] == 405
    assert total["next_move"] + total["stop_only"] == total["joint_decision"] == 446
    assert data["stop"]["next_move"] == 0 and data["stop"]["stop_only"] == 357


def test_deadline_effects_and_failed_proposal_ordinal():
    data = read(E / "analysis/bytes.json")
    plan = read(E / "bytes/study.json")["plan"]
    curve = reservations(plan, data)
    for pct, expected in zip((25, 50, 75, 100), (0, -0.016200, 0.030470, 0.041814), strict=True):
        result = curve[str(pct)]["factorial_gain"]["recall"]
        assert result["n"] == 6 and result["mean"] == pytest.approx(expected, abs=1e-6)
    rows = read(E / "bytes/traces/r005-tpe.json")["rows"]
    assert [r["action"] for r in rows[:-1]] == ["baseline"] * 2 + ["explore"] * 10
    assert rows[-1]["id"] == "s012" and "agent" not in rows[-1]
    assert sum(r["cost"]["calls"] for r in rows) == 11
    assert sum(r.get("agent", {}).get("tokens", 0) for r in rows) == 3840


def test_simulation_revision_is_both_pinned_and_sealed(tmp_path):
    blobs = snapshot()
    spec = read(E / "interventions/freeze.json")["spec"]
    assert spec["experiment"] == digest(blobs["scripts/interventions.py"])
    files = "common contract policy population ledger study tasks training worker audit provenance literals memory".split()
    measured = {n + ".py": digest(blobs["arx/" + n + ".py"]) for n in files}
    assert digest(measured) == spec["controller"]
    with pytest.raises(ValueError, match="unexpected"):
        restore({"../other.py": b""}, tmp_path)


def test_frozen_controller_works_without_history_and_rejects_changed_code(tmp_path, monkeypatch):
    from zipfile import ZipFile

    from scripts import replay_interventions

    name = Path("evidence/interventions/controller.zip")
    dest = tmp_path / name
    dest.parent.mkdir(parents=True)
    dest.write_bytes((ROOT / name).read_bytes())
    (tmp_path / "LICENSE").write_bytes((ROOT / "LICENSE").read_bytes())
    monkeypatch.setattr(replay_interventions, "ROOT", tmp_path)
    blobs = snapshot()
    assert len(blobs) == 27
    with ZipFile(dest, "w") as z:
        z.comment = replay_interventions.REVISION.encode()
        z.writestr("LICENSE", (ROOT / "LICENSE").read_bytes())
        for path, raw in blobs.items():
            z.writestr(path, raw + b"\n" if path == "arx/policy.py" else raw)
    with pytest.raises(ValueError, match="source digest"):
        snapshot()
