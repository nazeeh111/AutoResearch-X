"""Use the deployed parser and serialized operator interface all the way through."""

import json
from pathlib import Path

import pytest

from arx import RescueDesign, audit_rejects
from arx.cli import execute, parser
from arx.common import atomic, read
from arx.upstream import HEADER, rejects
from examples.results_tsv_audit import SAMPLE_LOG, audit


def run(*args):
    return execute(parser().parse_args(["rescue", *map(str, args)]))


def begin(root, ids=("x", "y", "z", "w"), *, slots=3, direction="min"):
    src = root / "trial.json"
    test = root / "test.json"
    folder = root / "audit"
    atomic(src, list(ids))
    atomic(
        test,
        {
            "direction": direction,
            "relative": 0.01,
            "test": "frozen evaluator v1",
            "checks": ["seed-1", "seed-2"],
        },
    )
    args = ["plan", src, "--slots", slots, "--misses", 2, "--rule", test, "--out", folder]
    before = run(*args)
    snapshot = (folder / "audit.json").read_bytes()
    with pytest.raises(FileExistsError):
        run(*args)
    assert snapshot == (folder / "audit.json").read_bytes()
    return folder, before


def answer(folder, report, **fields):
    path = folder.parent / "answer.json"
    atomic(path, {"ticket": report["next"]["ticket"], **fields})
    return run("record", folder, path)


def test_upstream_input_without_private_text(tmp_path, capsys):
    src = tmp_path / "results.tsv"
    src.write_text(SAMPLE_LOG)
    assert rejects(src.read_bytes()) == ["9d0a7e5", "f04d8c3", "c90f3a6", "8b07d4e"]
    report = run("plan", src, "--misses", 1)
    assert report["state"] == "quote" and report["design"]["minimum_slots"] == 4
    assert "17e8b2d" not in json.dumps(report) and "drop" not in json.dumps(report)
    src.write_text(
        HEADER + "\nbaseline\t1.1\t1\tkeep\tprivate\nabcdef0\t1.2\t1\tdiscard\tprivate\n"
    )
    assert audit(src) == 0
    console = capsys.readouterr().out
    assert "unknown" in console and "private" not in console
    for key in ["abcdef0", "abcdef000"]:
        with pytest.raises(ValueError, match="ambiguous"):
            rejects(src.read_bytes() + f"{key}\t1.0\t1\tkeep\tprivate\n".encode())


def test_resume_refill_and_exact_strict_threshold(tmp_path):
    folder, first = begin(tmp_path)
    report = first
    assert "remaining_upper" not in first
    # Two failures refund exactly enough to test the remaining trial.
    for result in (99, 101, 95, 98, 90, 90):
        assert run("status", folder, "--expect", report["head"]) == report
        report = answer(folder, report, baseline=100, candidate=result)
    assert report["state"] == "complete"
    assert report["failed"] == first["sample"][:2]
    assert report["sample_hits"] == 1 and len(report["qualified"]) == 2
    assert report["used"] == report["budget"] == 6
    assert report["remaining_upper"] == report["unresolved"] == 0
    assert run("status", folder) == report
    with pytest.raises(ValueError, match="audit stopped"):
        answer(folder, first, baseline=100, candidate=90)
    with pytest.raises(ValueError, match="journal head"):
        run("status", folder, "--expect", first["head"])


def test_stale_ticket_and_invalid_response_cannot_advance(tmp_path):
    folder, first = begin(tmp_path, direction="max")
    latest = answer(folder, first, baseline=-1, candidate=-0.99)
    for old, obj in [
        (first, {"baseline": -1, "candidate": 1}),
        (latest, {"baseline": -2, "candidate": 1}),
        (latest, {"baseline": -1, "candidate": True}),
        (latest, {"failed": False}),
        (latest, {"failed": True, "new_slots": 10}),
    ]:
        with pytest.raises(ValueError):
            answer(folder, old, **obj)
        assert run("status", folder) == latest
    stopped = answer(folder, latest, failed=True)
    assert stopped["state"] == "incomplete" and stopped["used"] == 2
    assert "remaining_upper" not in stopped
    assert run("status", folder) == stopped


def test_modified_draw_and_missing_receipt_rejected(tmp_path):
    folder, first = begin(tmp_path, ids=list("abcdefg"), slots=5)
    answer(folder, first, baseline=1, candidate=1.2)
    path = folder / "audit.json"
    journal = read(path)
    atomic(path, {**journal, "receipts": []})
    with pytest.raises(ValueError, match="head changed"):
        run("status", folder)
    journal["plan"]["sample"].reverse()
    atomic(path, journal)
    with pytest.raises(ValueError, match="draw changed"):
        run("status", folder)


def test_api_uses_a_fresh_committee_and_requires_boolean():
    design = RescueDesign(12, 8, 4)
    result = audit_rejects(design, 3, lambda i, j: True)
    assert result["sample"] == result["qualified"]
    assert len(result["qualified"]) == 8 and result["remaining_upper"] == 4
    with pytest.raises(ValueError):
        audit_rejects(design, 1, lambda *_: 1)


@pytest.mark.parametrize("ids", [[], ["a", "a"], [1, 2], ["a\n", "b"], [{}], "ok"])
def test_bad_input_never_draws(tmp_path, ids):
    src = Path(tmp_path / "input.json")
    atomic(src, ids)
    with pytest.raises(ValueError, match="printable IDs"):
        run("plan", src, "--misses", 1)


def test_sequential_journal_replays_both_permutations(tmp_path):
    root = tmp_path / "sequential"
    src = tmp_path / "priority.json"
    spec = tmp_path / "locked.json"
    names = [str(i) for i in range(20)]
    labels = [str(j) for j in range(6)]
    atomic(src, names)
    atomic(spec, {"direction": "min", "relative": 0.01, "test": "six restarts", "checks": labels})
    args = ["plan", src, "--misses", 5]
    quote = run(*args, "--checks", 6)
    assert quote["design"]["budget"] == 33
    current = run(*args, "--rule", spec, "--out", root, "--budget", 60)
    assert current["order"][:10] == names[:10]
    assert set(current["order"]) == set(names)
    observed = set()
    while current["state"] == "waiting":
        row = current["next"]
        trial, check = row["trial"], row["check"]
        assert check in labels and (trial, check) not in observed
        observed.add((trial, check))
        current = answer(root, current, baseline=100, candidate=90 if int(trial) % 3 == 0 else 110)
    assert current == run("status", root)
    assert current["state"] == "complete"
    assert {"0", "3", "6", "9"} <= set(current["qualified"])
    assert current["used"] == len(observed) <= 60
    for trial in current["qualified"]:
        assert all((trial, check) in observed for check in labels)
    assert current["unresolved"] == current["remaining_upper"] == 0
