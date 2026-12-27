"""Worker count and completion order cannot change a single purchased cell."""

from itertools import permutations, product
from random import Random
from threading import Barrier, Lock

import pytest

from arx import SequentialAudit, run_funded
from arx.cli import execute, parser
from arx.common import atomic, read
from arx.funded import _dispatch


def collect(truth, call):
    paid = []
    lock = Lock()

    def check(i, j):
        with lock:
            assert (i, j) not in paid
            paid.append((i, j))
        return truth[i][j]

    verdict = call(check)
    assert verdict["used"] == len(paid) <= verdict["budget"]
    return verdict, sorted(paid)


def test_all_two_check_worlds_preserve_exact_cells():
    for budget in range(2, 7):
        design = SequentialAudit(3, 2, 1, budget, "3/4")
        for tail in permutations(range(design.protected, 3)):
            order = [*range(design.protected), *tail]
            for cols in product(((0, 1), (1, 0)), repeat=3):
                for bits in product((False, True), repeat=6):
                    truth = [bits[:2], bits[2:4], bits[4:]]
                    draw = order, cols
                    ref = collect(truth, lambda check: design._run(draw, check))
                    out = collect(truth, lambda check: _dispatch(design, draw, check))
                    assert ref == out


def test_workers_overlap_and_replay_every_purchase(monkeypatch):
    design = SequentialAudit(20, 6, 1)
    rng = Random(267)
    draw = design._draw(rng.randrange)
    monkeypatch.setattr(SequentialAudit, "_draw", lambda self, below: draw)
    truth = [[rng.random() < 0.85 for _ in range(6)] for _ in range(20)]
    ref = collect(truth, lambda cb: design.run(cb))
    first = set(sorted(draw[0][:12])[:4])
    gate = Barrier(4)
    seen = set()
    lock = Lock()

    def run(cb):
        def wait_for_peers(i, j):
            with lock:
                synchronize = i in first and i not in seen
                seen.add(i)
            if synchronize:
                gate.wait(timeout=90)
            return cb(i, j)

        return run_funded(design, wait_for_peers, workers=4, prioritize=True)

    assert collect(truth, run) == ref
    for workers in (1, 2, 7):
        assert collect(truth, lambda cb: run_funded(design, cb, workers=workers)) == ref


def test_missing_result_cannot_certify():
    design = SequentialAudit(20, 6, 5)
    for workers in (1, 3):
        with pytest.raises(ValueError, match="missing"):
            run_funded(design, lambda *_: None, workers=workers)
    with pytest.raises(ValueError):
        run_funded(design, lambda *_: True, workers=0)


def test_priority_ticket_journal_preserves_seal_and_refunds(tmp_path, monkeypatch):
    def cli(*args):
        return execute(parser().parse_args(["rescue", *map(str, args)]))

    src, rule, path = (tmp_path / s for s in ["ids", "rule", "run"])
    atomic(src, [str(i) for i in range(20)])
    atomic(
        rule,
        dict(test="frozen", direction="min", relative=0.0, checks=["a", "b", "c", "d", "e", "f"]),
    )
    opts = ["plan", src, "--misses", 5, "--prioritize-funded"]
    with pytest.raises(ValueError, match="sequential"):
        cli(*opts, "--slots", 10)
    # This draw starts with 7, 6, 15, 14, 5. Rank 5 should execute first.
    rng = Random(17)
    monkeypatch.setattr("arx.rescue_cli.secrets.randbelow", rng.randrange)
    start = cli(*opts, "--rule", rule, "--out", path)
    order = list(map(int, start["admission_order"]))
    assert start["next"]["trial"] == str(min(order[:5]))
    assert order[0] != min(order[:5])
    response = tmp_path / "response"
    report = start
    history = []
    while report["state"] == "waiting":
        assert report == cli("status", path, "--expect", report["head"])
        job = report["next"]
        history.append((job["trial"], job["check"]))
        atomic(
            response,
            dict(
                ticket=job["ticket"], baseline=100, candidate=80 if int(job["trial"]) < 4 else 100
            ),
        )
        report = cli("record", path, response)
    assert report["state"] == "complete" and report["used"] == len(set(history))
    assert report["seal"] == start["seal"]
    journal = read(path / "audit.json")
    assert journal["plan"]["dispatch"] == "priority"
    journal["plan"].pop("dispatch")
    atomic(path / "audit.json", journal)
    with pytest.raises(ValueError, match="ticket"):
        cli("status", path)
