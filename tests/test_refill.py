"""Counterfactual checks and a real regression training fixture outside the follow-up."""

import copy
import itertools

import pytest

from arx.confirmation import confirmation_queue


def test_every_failure_pattern_preserves_the_original_winners():
    # Failure on the first, second or third comparison, or a complete sweep.
    for fail in itertools.product((0, 1, 2, 3), repeat=5):
        path = confirmation_queue(range(5), 3, range(3), lambda i, j: fail[i] != j)
        assert len(path["jobs"]) == len(set(x[:2] for x in path["jobs"])) == 9
        assert path["started"][:3] == [0, 1, 2]
        assert all(i in path["survivors"] for i in range(3) if fail[i] == 3)
        assert all(fail[i] == 3 for i in path["survivors"])
        for trial in path["survivors"]:
            at = path["jobs"].index((trial, 2, True)) + 1
            assert at <= 3 * (trial + 1)
            assert at == sum(min(k + 1, 3) for k in fail[: trial + 1])


def test_charge_diagnostics_without_extra_tests_or_feedback():
    calls = []

    def paid(i, j):
        calls.append((i, j))
        return i != 0

    path = confirmation_queue(range(8), 2, range(5), paid)
    assert calls == [(0, 0)] + [(1, j) for j in range(5)] + [(0, j) for j in range(1, 5)]
    assert path["diagnostics"] == 4
    with pytest.raises(ValueError, match="Boolean"):
        confirmation_queue(range(4), 2, range(3), lambda i, j: 0.8)
    with pytest.raises(ValueError, match="queue"):
        confirmation_queue([0, 1, 0], 1, range(3), paid)


def test_real_training_and_blind_replay():
    np = pytest.importorskip("numpy")
    from study.refill import assess, check_search, search
    from study.regression import Regressor

    gen = np.random.default_rng(195)
    x = gen.normal(size=(560, 4))
    y = x[:, 0] + x[:, 1] ** 2 - 0.7 * x[:, 2] + gen.normal(0, 0.1, len(x))
    split = np.arange(len(y)) % 4
    src = (x, y, split, [140] * 4)
    dev = Regressor(src, "dev")
    case = search(dev, "fixture", 0)
    check_search("fixture/0", case)
    test = [Regressor(src, setting) for setting in ("original", "expanded")]
    outcomes = assess(case, networks=test)
    assert len(outcomes["fits"]) == 490
    assert all(
        len(q["reclaim"]["used"]) == len(q["complete"]["used"])
        for q in outcomes["policies"].values()
    )
    assert assess(case, recorded=outcomes) == outcomes
    bad = copy.deepcopy(case)
    bad["arms"]["exchange"]["order"].reverse()
    with pytest.raises(ValueError, match="order"):
        check_search("fixture/0", bad)
    outcomes["fits"]["2/1"]["reference"] += 0.01
    with pytest.raises(ValueError, match="unverified"):
        assess(case, recorded=outcomes)


def test_queue_uses_every_affordable_success_and_only_safe_cuts():
    np = pytest.importorskip("numpy")
    from study.refill import PAIRS, prefix_winners, ratio

    gen = np.random.default_rng(874)
    for _ in range(200):
        slots = int(gen.integers(3, 7))
        wins = (gen.random((48, 10)) < 0.9).tolist()
        passed = [i for i, row in enumerate(wins) if all(row) and gen.random() > 0.3]
        order = gen.permutation(48).tolist()
        for minimum in (1, 2, 10):
            path = confirmation_queue(order, slots, PAIRS, lambda i, j: wins[i][j], minimum=minimum)
            actual = [i for i in path["survivors"] if i in passed]
            assert actual == prefix_winners(order, slots, wins, passed, minimum)
    empty = confirmation_queue(range(48), 6, PAIRS, lambda *_: False)
    assert len(empty["started"]) == 48 and empty["diagnostics"] == 12
    full = confirmation_queue(range(48), 3, PAIRS, lambda i, j: i != 0)
    assert full["started"] == [0, 1, 2] and full["diagnostics"] == 9
    assert confirmation_queue(range(48), 3, PAIRS, lambda i, j: i >= 2)["survivors"] == [2, 3]
    base = [dict(score=-1.0, reference=-1.0)]
    for x in [0.98, 0.99, 0.99001]:
        assert ratio([dict(score=-x, reference=-x)], base) == x
    with pytest.raises(ValueError, match="aggregate"):
        ratio([dict(score=-0.9900000001, reference=-0.9899999999)], base)
    with pytest.raises(ValueError, match="zero baseline"):
        ratio(base, [dict(score=0.0, reference=0.0)])


def test_withheld_label_changes_cannot_affect_search(monkeypatch):
    import gzip
    import hashlib

    np = pytest.importorskip("numpy")
    from study.refill import search
    from study.regression import ROSTER, Regressor, partition

    values = np.random.default_rng(141).normal(size=(300, 4))

    def run(modify):
        rows = ["a\tb\tc\ttarget"]
        for x, y, z, t in values:
            word = np.array([x, y, z], dtype="<f8").tobytes()
            group = int(hashlib.sha256(b"sealed-regression/1/" + word).hexdigest()[:12], 16) % 100
            target = "sealed" if modify and group >= 70 else t
            rows.append(f"{x}\t{y}\t{z}\t{target}")
        raw = gzip.compress(("\n".join(rows) + "\n").encode(), mtime=0)
        spec = dict(
            n=len(values),
            header=rows[0],
            columns=3,
            sha256=hashlib.sha256(raw).hexdigest(),
            bytes=len(raw),
        )
        monkeypatch.setitem(ROSTER, "fixture", spec)
        src = partition(raw, "fixture")
        if modify:
            with pytest.raises(ValueError):
                partition(raw, "fixture", through=3)
        return search(Regressor(src, "dev"), "fixture", 1)

    def stable(x):
        if isinstance(x, dict):
            return {k: stable(v) for k, v in x.items() if not k.endswith("_ns")}
        if isinstance(x, list):
            return list(map(stable, x))
        return x

    assert stable(run(True)) == stable(run(False))


def test_all_three_barriers_and_retries(monkeypatch, tmp_path):
    import json

    np = pytest.importorskip("numpy")
    from study import refill_runs as runs
    from study.records import encode

    rng = np.random.default_rng(947)
    x = rng.normal(size=(410, 4))
    target = x[:, 0] * x[:, 3] + x[:, 1]
    group = np.arange(len(x)) % 5

    def demo(name, *, through):
        assert name == "fixture"
        valid = group <= through
        return x[valid], target[valid], group[valid], [82] * 5

    monkeypatch.setattr(runs, "data", demo)
    monkeypatch.setattr(runs, "CASES", ("fixture/0", "fixture/1"))
    monkeypatch.setattr(runs, "prepare", lambda: None)
    monkeypatch.setattr(runs, "env", lambda: {"cpu": "fixture"})
    with pytest.raises(FileNotFoundError):
        runs.stage("long", tmp_path)
    assert not (tmp_path / "long.start").exists()
    for phase, operation in zip(
        ("search", "confirm", "long"), ("search", "assess", "long_runs"), strict=True
    ):
        filename, _, allowance, _ = runs.STAGES[phase]
        target_path = tmp_path / (filename + ".json")

        def stop(*args, **kw):
            if (
                "recorded" not in kw
                and (tmp_path / "parts" / phase / "fixture/0.json.gz").is_file()
            ):
                raise InterruptedError
            return original(*args, **kw)

        original = getattr(runs, operation)
        with monkeypatch.context() as m:
            m.setattr(runs, operation, stop)
            with pytest.raises(InterruptedError):
                runs.stage(phase, tmp_path)
        assert not target_path.exists()
        runs.stage(phase, tmp_path)
        first = target_path.read_bytes()
        runs.stage(phase, tmp_path)
        assert first == target_path.read_bytes()
        _, stages, records = runs.readback(tmp_path, phase)
        assert records[phase]["bill"]["retry_units"] == allowance
        assert len(records[phase]["intents"]) == 3
        recovered = runs.recovered_cost(records[phase], stages[phase])
        assert recovered["earlier_rows"] == 1 and recovered["earlier_intervals_unknown"]
        for k in ["wall_ns", "cpu_ns", "subprocess_cpu_ns"]:
            assert (
                recovered["measured"][k]
                == recovered["last_invocation"][k] + stages[phase]["fixture/0"]["meter"][k]
            )
        damaged = json.loads(first)
        damaged["bill"]["retry_units"] = 0
        del damaged["checksum"]
        damaged["checksum"] = runs.digest(damaged)
        target_path.write_bytes(encode(damaged))
        with pytest.raises(ValueError, match="physical bill"):
            runs.readback(tmp_path, phase)
        target_path.write_bytes(first)
        token = stages[phase]["fixture/0"]["attempt"]
        marker = tmp_path / "attempts" / phase / (token + ".start")
        before = marker.read_bytes()
        marker.write_bytes(b"{}")
        with pytest.raises(ValueError, match="intent journal"):
            runs.readback(tmp_path, phase)
        marker.write_bytes(before)
        removed = json.loads(first)
        del removed["intents"][token], removed["checksum"]
        removed["checksum"] = runs.digest(removed)
        target_path.write_bytes(encode(removed))
        with pytest.raises(ValueError, match="authorization"):
            runs.readback(tmp_path, phase)
        target_path.write_bytes(first)
    assert runs.sampled(stages)["fixture/0"]["pairs"] == 13
    long = stages["long"]["fixture/0"]
    assert len(long["fits"]) == 49
    for variants in long["strategies"].values():
        for variant in variants.values():
            assert len(variant["tested"]) == 6
            assert set(variant["confirmed"]).union(variant["missed"]) == set(long["replicated"])
            assert variant["through_first"] <= runs.BILL


def test_long_run_catches_disagreement_even_when_trial_already_lost():
    pytest.importorskip("numpy")
    from study.refill import long_runs

    def item(seed, score):
        return dict(seed=seed, score=score, reference=score, state="a" * 64)

    seeds = [3, 5, 7]
    case = {"extra": seeds}
    fits = {str(i): [item(s, -1.0) for s in seeds] for i in range(-1, 48)}
    fits["0"][1].update(score=-1.0000000001, reference=-0.9999999999)
    with pytest.raises(ValueError, match="pair sign"):
        long_runs(case, {}, recorded={"fits": fits})
    fits["-1"] = [item(s, 0.0) for s in seeds]
    with pytest.raises(ValueError, match="zero baseline"):
        long_runs(case, {}, recorded={"fits": fits})
