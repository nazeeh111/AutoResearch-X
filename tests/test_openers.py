"""Verify native implementations, independent prices and unobserved-score isolation."""

import copy

import pytest

pytest.importorskip("sklearn")
from arx.policy import tpe_score  # noqa: E402
from study import openers as op  # noqa: E402
from study.boundary_jobs import inputs  # noqa: E402


def test_binned_parzen_matches_the_core_density_ratio():
    recipes, _ = inputs("fixture/0")
    d = op.descriptors([*recipes, op.BASE])
    scores = {i: -abs(i - 4.0) for i in (-1, 0, 1, 2, 3, 5)}
    candidates = [i for i in range(24) if i not in scores]
    for spec in op.GRID:
        bins, frac, prior = spec
        categorical = [dict(zip("abcdef", row)) for row in op.groups(d, bins)]
        pairs = [(categorical[i], v) for i, v in scores.items()]
        want = max(candidates, key=lambda i: tpe_score(categorical[i], pairs, frac, prior))
        assert op.parzen(candidates, scores, d, spec) == want


@pytest.mark.parametrize("method", op.METHODS)
def test_real_selector_reads_only_paid_prefixes(method):
    if method == "openevolve":
        pytest.importorskip("dacite")
        if not op.LIB.exists():
            pytest.skip("prepare the pinned archive first")
        op.verify_population(op.LIB)
    recipes, _ = inputs("fixture/0")
    curves = [[-i * 0.01 - 1.0 + 0.003 * j for j in range(8)] for i in range(24)]
    record = {"screen": {"curves": curves, "base": [-1.1] * 8}, "recipes": recipes}

    class Forest:
        classes_ = list(range(14))

        def predict_proba(self, x):
            assert len(x) == 12
            return op.np.array([[0.01] * 13 + [0.87] for _ in x])

    def run(r):
        return op.select("fixture/0", r, method, op.GRID[0], Forest())

    decision = run(record)
    assert decision["visited"][:4] == [0, 1, 2, 3]
    assert len(set(decision["visited"])) == 12
    mask = copy.deepcopy(record)
    for j in set(range(24)) - set(decision["visited"]):
        mask["screen"]["curves"][j] = None
    assert run(mask) == decision
    for k in op.CLOSE:
        assert sorted(decision[k]) == list(range(24))
        truth = [[i % 2 == 0] * 6 for i in range(24)]
        verdict = op.apply(decision[k], truth)
        assert verdict["unspent"] + 4 * len(verdict["jobs"]) == 80
        assert all(i % 2 == 0 for i in verdict["confirmed"])


def test_restart_verifies_original_times_and_never_opens_assessment(tmp_path, monkeypatch):
    from study.opponents import resume

    path = tmp_path / "choices.json.gz"
    choices = dict(proposals={"x": [0, 3]})
    seal = op.persist(path, dict(source="pinned", **choices), {"elapsed": 1}, True)

    def only_development(root, stage):
        assert root == tmp_path and stage == "screen"
        return {"hidden": False}, None

    monkeypatch.setattr(op, "chain", only_development)
    monkeypatch.setattr(op, "binding", lambda _: "pinned")
    monkeypatch.setattr(op, "search", lambda _: (choices, {"elapsed": 2}))
    resume(tmp_path, "freeze")
    assert op.sha(path.read_bytes()) == seal
    choices["proposals"]["x"].reverse()
    with pytest.raises(ValueError, match="changed population evidence"):
        resume(tmp_path, "freeze")
    assert op.sha(path.read_bytes()) == seal


def test_restart_reuses_existing_scores_under_lock(tmp_path, monkeypatch):
    from study.opponents import resume

    actions = []
    monkeypatch.setattr(op, "run", lambda root, action: actions.append((root, action)))
    resume(tmp_path, "score")
    (tmp_path / "opponents.json.gz").touch()
    resume(tmp_path, "score")
    assert actions == [(tmp_path, "score"), (tmp_path, "verify")]
