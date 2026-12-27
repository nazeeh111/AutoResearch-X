"""Reconstruct the purchases and synchronized batches from the released timing records."""

import csv
import gzip
from collections import Counter, defaultdict
from random import Random
from statistics import median

import pytest

from arx.common import decode, digest
from study.rescue_report import ROOT


def serial(spec, base, cells, seed):
    rng = Random(digest([seed, spec["key"]]))
    # At the minimum budgets the two designs reserve zero and one priority, respectively.
    cap = spec["cap"]
    h = {33: 0, 73: 1}[cap]
    suffix = list(range(h, 20))
    rng.shuffle(suffix)
    order = list(range(h)) + suffix
    checks = [list(range(6)) for _ in order]
    for row in checks:
        rng.shuffle(row)
    assert digest([order, checks]) == spec["draw"]
    expected = defaultdict(list)
    cost = 0
    for i in order:
        if cost + 6 > cap:
            break
        for j in checks[i]:
            cell = f"{i}/{j}"
            expected[i].append(cell)
            cost += 1
            if cells[cell][-1] <= 0.99 * base[j][-1]:
                break
    assert cost == len(cells)
    return order, expected


def synchronized(spans, order, rows, budget, fifo):
    ready = []
    pending = list(order)
    previous = 0
    while ready or pending:
        while budget >= 6 and pending:
            ready.append(pending.pop(0))
            budget -= 6
        if not ready:
            break
        if not fifo:
            ready.sort()
        batch, ready = ready[:4], ready[4:]
        work = [spans[cell] for trial in batch for cell in rows[trial]]
        assert min(start for start, _ in work) >= previous
        previous = max(stop for _, stop in work)
        budget += len(batch) * 6 - len(work)


@pytest.mark.parametrize("file,count,seed", [("workers", 27, 27031), ("worker-repeat", 189, 27032)])
def test_physical_comparisons(file, count, seed):
    stored = decode(gzip.decompress((ROOT / (file + ".json.gz")).read_bytes()))
    clocks = defaultdict(Counter)
    assert len({r["spec"]["key"] for r in stored["rows"]}) == len(stored["rows"]) == count
    checks = refs = charged = 0
    for record in stored["rows"]:
        spec = record["spec"]
        table, slate = spec["key"].split("/")
        assert (slate == "0") == (seed == 27031)
        cells = record["arms"]["fifo"]["cells"]
        order, rows = serial(spec, record["base"], cells, seed)
        assert set(record["arms"]) == set(spec["order"])
        for name, arm in record["arms"].items():
            assert arm["cells"] == cells
            if name in ("barrier", "sync-fifo"):
                synchronized(arm["spans"], order, rows, spec["cap"], name == "sync-fifo")
            clocks[name][table] += arm["timer"]["wall_ns"]
        checks += len(cells)
        refs += 6 * spec["horizon"]
        charged += len(cells) * spec["horizon"]
    s = stored["summary"]
    assert (checks, refs, charged) == (
        s["candidate_checks_per_arm"],
        s["reference_units"],
        s["candidate_units_per_arm"],
    )
    if seed == 27032:
        ratios = [t / clocks["sync-fifo"][key] for key, t in clocks["fifo"].items()]
        assert len(ratios) == 27 and s["primary"]["median"] == median(ratios)
        assert s["primary"]["faster"] == sum(r < 1 for r in ratios)
    with (ROOT / "commands.csv").open() as f:
        expenses = {r["activity"]: int(r["training_units"]) for r in csv.DictReader(f)}
    assert expenses["worker-pilot" if seed == 27031 else file] == refs + charged * len(clocks)
