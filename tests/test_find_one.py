"""A first-hit run buys exactly a prefix of a full serial audit, including paid failures."""

from itertools import permutations, product
from pathlib import Path

import pytest

from arx import SequentialAudit, find_one
from arx.cli import execute, parser
from arx.common import atomic, read


def cli(*args):
    return execute(parser().parse_args(["rescue", *map(str, args)]))


def test_hit_or_exhaust_for_every_small_matrix_and_order(monkeypatch):
    for budget in (4, 5, 6):
        design = SequentialAudit(3, 2, 1, budget, "1/2")
        h = design.protected
        for suffix in permutations(range(h, 3)):
            order = (*range(h), *suffix)
            for tests in product(((0, 1), (1, 0)), repeat=3):
                draw = (order, tests)
                monkeypatch.setattr(SequentialAudit, "_draw", lambda self, below, d=draw: d)
                for bits in product((False, True), repeat=6):
                    log = []

                    def check(i, j):
                        log.append((i, j))
                        return bits[i * 2 + j]

                    full = design.run(check)
                    calls, log = log, []
                    first = find_one(design, check)
                    assert first["qualified"] == full["qualified"][:1]
                    if not first["qualified"]:
                        assert first == full and log == calls
                    else:
                        (winner,) = first["qualified"]
                        end = calls.index((winner, tests[winner][-1])) + 1
                        assert log == calls[:end] and first["used"] == end
                        assert first["failed"] == list(order[: order.index(winner)])
                        assert first["unresolved"] == 2 - len(first["failed"])
                        assert "remaining_upper" not in first


def test_stopping_rule_is_sealed_and_replays_the_packing_draw(tmp_path, monkeypatch):
    folder = Path(__file__).resolve().parents[1] / "study/results/rescue/packing"
    published = read(folder / "audit/audit.json")
    tape = iter(published["plan"]["tape"])
    monkeypatch.setattr("arx.rescue_cli.secrets.randbelow", lambda n: next(tape))
    out, response = tmp_path / "journal", tmp_path / "response"
    args = ("plan", folder / "priority.json", "--misses", 1, "--stop-on-first")
    with pytest.raises(ValueError, match="sequential"):
        cli(*args, "--slots", 19)
    report = cli(*args, "--out", out, "--rule", folder / "test.json")
    assert report["design"] == published["plan"]["design"]
    assert read(out / "audit.json")["plan"]["sample"] == published["plan"]["sample"]
    for receipt in published["receipts"][:21]:
        assert report == cli("status", out, "--expect", report["head"])
        assert report["state"] == "waiting" and report["stop_on_first"]
        atomic(response, {**receipt, "ticket": report["next"]["ticket"]})
        report = cli("record", out, response)
    assert report["state"] == "target_met" and "next" not in report
    assert report["used"] == 21 and report["qualified"] == ["12"]
    assert len(report["failed"]) == 13 and report["unresolved"] == 6
    assert "remaining_upper" not in report
    assert report == cli("status", out, "--expect", report["head"])
    with pytest.raises(ValueError, match="audit stopped"):
        cli("record", out, response)
    journal = read(out / "audit.json")
    del journal["plan"]["stop_on_first"]
    atomic(out / "audit.json", journal)
    with pytest.raises(ValueError, match="ticket"):
        cli("status", out)


def test_no_hit_and_interrupted_measurement(tmp_path):
    pool, rule, answer = [tmp_path / s for s in ("pool", "rule", "answer")]
    atomic(pool, ["a"])
    atomic(rule, dict(test="fixed", direction="max", relative=0, checks=["x"]))
    for state, fields in [
        ("complete", dict(baseline=1, candidate=1)),
        ("incomplete", dict(failed=True)),
    ]:
        folder = tmp_path / state
        report = cli(
            "plan", pool, "--misses", 1, "--rule", rule, "--out", folder, "--stop-on-first"
        )
        atomic(answer, dict(ticket=report["next"]["ticket"], **fields))
        final = cli("record", folder, answer)
        assert final["state"] == state and final["used"] == 1
        assert cli("status", folder) == final
        assert final.get("remaining_upper") == (0 if state == "complete" else None)
    with pytest.raises(ValueError, match="missing"):
        find_one(SequentialAudit(1, 1, 1), lambda i, j: None)


def test_first_hit_replays_all_189_recorded_draws(monkeypatch):
    """Counterfactual serial calls on the original draws. No further training."""
    import gzip
    from random import Random

    from arx.common import decode, digest

    src = Path(__file__).resolve().parents[1] / "study/results/rescue/worker-repeat.json.gz"
    recorded = decode(gzip.decompress(src.read_bytes()))
    assert len(recorded["rows"]) == 189
    successful = calls = units = 0
    for entry in recorded["rows"]:
        spec = entry["spec"]
        full = entry["arms"]["fifo"]
        design = SequentialAudit(20, 6, {33: 5, 73: 1}[spec["cap"]])
        seed = digest([27032, spec["key"]])
        assert digest(design._draw(Random(seed).randrange)) == spec["draw"]
        monkeypatch.setattr("arx.funded.randbelow", Random(seed).randrange)
        queried = set()

        def passes(i, j):
            assert (i, j) not in queried
            queried.add((i, j))
            cell = full["cells"][f"{i}/{j}"]
            assert cell[0] == entry["base"][j][0]
            return cell[-1] > 0.99 * entry["base"][j][-1]

        result = find_one(design, passes)
        assert result["used"] == len(queried) <= len(full["cells"])
        assert result["qualified"] == full["verdict"]["qualified"][:1]
        if not result["qualified"]:
            assert result == full["verdict"]
        successful += bool(result["qualified"])
        calls += result["used"]
        units += spec["horizon"] * result["used"]
    assert (successful, calls, units) == (82, 3451, 431808)
    summary = recorded["summary"]
    assert (summary["successful"], summary["hits"]) == (82, 509)
    assert (summary["candidate_checks_per_arm"], summary["candidate_units_per_arm"]) == (
        6542,
        952128,
    )


def test_uniform_order_is_sealed_and_independent_of_the_cap(tmp_path, monkeypatch):
    from random import Random

    from arx import UniformAudit

    pool, rule = tmp_path / "pool", tmp_path / "rule"
    ids = [str(i) for i in range(20)]
    atomic(pool, ids)
    atomic(rule, dict(test="fixed", direction="min", relative=0.01, checks=list("abcdef")))
    args = ["plan", pool, "--uniform", "--misses", 1]
    for conflict in [[], ["--slots", 20], ["--checks", 6, "--prioritize-funded"]]:
        with pytest.raises(ValueError, match="uniform"):
            cli(*args, *conflict)

    ranked = SequentialAudit(20, 6, 1)
    uniform = UniformAudit(20, 6, 1)
    assert uniform.minimum == ranked.minimum == 73
    assert uniform.lower_tail(1, 0) < ranked.lower_tail(1, 0)
    assert uniform.protected == 0 and ranked.protected == 1
    order, tests = uniform._draw(Random(6).randrange)
    assert order[0] != 0
    for cap in [73, 120]:
        folder = tmp_path / str(cap)
        monkeypatch.setattr("arx.rescue_cli.secrets.randbelow", Random(6).randrange)
        report = cli(*args, "--budget", cap, "--rule", rule, "--out", folder, "--stop-on-first")
        assert report["uniform"] and report["order"] == [ids[i] for i in order]
        for j in tests[order[0]]:
            assert report["next"]["check"] == "abcdef"[j]
            response = tmp_path / "answer"
            atomic(response, dict(ticket=report["next"]["ticket"], baseline=1, candidate=0.95))
            report = cli("record", folder, response)
        assert report == cli("status", folder, "--expect", report["head"])
        assert report["qualified"] == [ids[order[0]]] and report["state"] == "target_met"
        journal = read(folder / "audit.json")
        journal["plan"].pop("uniform")
        atomic(folder / "audit.json", journal)
        with pytest.raises(ValueError, match="inconsistent risk calculation"):
            cli("status", folder)
