from pathlib import Path

import pytest
from test_protocol import project  # noqa: F401

from arx import ablate, run
from arx.ablation import counts, decision, switch
from arx.common import atomic, digest, read, seed_of
from arx.ledger import Ledger
from arx.study import prior_rows


def test_switches_frozen_before_and_identical_after_scoring(project):  # noqa: F811
    plan, repo, folder = project
    plan["budget"].update(seconds=300, reserve_seconds=240)
    policies = ["schedule", "fixed"]
    run(plan, repo, folder, policies=policies, freeze_only=True)
    before = ablate(folder, details=True)
    assert not (folder / "decisions.json").exists()
    for name, d in before["controls"].items():
        assert d["totals"]["positions"] == d["totals"]["identified_moves"] == 5
        assert d["totals"]["changed_moves_bounds"][0] == d["totals"]["changed_moves_bounds"][1]
        if name == "fixed":
            assert d["totals"]["changed_stops"] == 0
    run(plan, repo, folder, policies=policies)
    assert ablate(folder, details=True) == before
    summary = ablate(folder)
    assert summary["controls"]["fixed"]["totals"] == before["controls"]["fixed"]["totals"]
    assert "slots" not in summary["controls"]["fixed"]
    seal = read(folder / "freeze.json")
    seal["campaigns"]["r000-fixed"]["candidate"] = "unexpected"
    atomic(folder / "freeze.json", seal)
    with pytest.raises(ValueError):
        ablate(folder)


def test_missing_model_response_is_not_imputed():
    folder = Path(__file__).resolve().parents[1] / "evidence/simulator"
    h = read(folder / "study.json")
    history = prior_rows(Ledger(folder, "history", digest(h)))
    control = Ledger(folder, "r000-schedule", digest(h))
    rows = [r for r in control.rows if r["phase"] == "search"]
    seed = seed_of(h["seed"], "search", 0)
    cases = []
    for i, r in enumerate(rows[2:]):
        # Simulate a prompt-sensitive model to exercise identification logic,
        # using the actual search path as fixed data.
        alternate = switch(
            {**h, "runtime": {"ranker": "local"}}, rows[: i + 2], history, "schedule", seed, i, r
        )
        assert alternate["observed"] == decision(r)
        if alternate["prompt_changed"] and alternate["retrieval"]["action"] not in (
            "extend",
            "replicate",
        ):
            assert alternate["ranking"] == "unobserved_ranking"
            assert alternate["move_changed"] is None and alternate["alternate"] is None
            cases.append(alternate)
    assert cases and counts(cases)["changed_moves_bounds"] == [0, len(cases)]
