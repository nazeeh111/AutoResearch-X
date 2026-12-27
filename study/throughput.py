"""Time real four-worker audits on the same draw. See study/dispatch.md."""

import argparse
import gzip
from copy import copy
from itertools import permutations
from random import Random
from statistics import median
from threading import Lock
from time import perf_counter_ns

from arx.common import decode, digest, read
from arx.funded import _dispatch
from arx.sequential import SequentialAudit
from arx.study import exclusive
from study import rare, rescue_study
from study.check import require
from study.experiment import env, meter
from study.neural import BASE, native
from study.records import encode, load, write
from study.rescue_study import PUBLIC, outcomes, timings
from study.sources import ROOT, fetch

LAB = ROOT / "work/v3/throughput"
RESULT = PUBLIC / "workers.json.gz"
SEED = 27031
METHODS = ("barrier", "fifo", "priority")


def archive(folder, phase):
    seal = read(folder / (phase + ".json"))
    return {
        k: r for k, r in load(folder, phase, seal["archive"], seal["context"]) if k.endswith("/0")
    }


def roster():
    panels = [(PUBLIC, 96, 5), (PUBLIC / "rare", 192, 1)]
    tasks = [(k, h, m, r) for d, h, m in panels for k, r in archive(d, "screen").items()]
    require(len(tasks) == len({k for k, *_ in tasks}) == 27, "missing or repeated table")
    rng = Random(SEED)
    rng.shuffle(tasks)
    orders = list(permutations(METHODS))
    rng.shuffle(orders)
    for j, (key, h, m, row) in enumerate(tasks):
        design = SequentialAudit(20, 6, m)
        draw = design._draw(Random(digest([SEED, key])).randrange)
        spec = dict(
            key=key,
            horizon=h,
            order=list(orders[j % 6]),
            cap=design.budget,
            screen=digest(row),
            draw=digest(draw),
        )
        yield spec, row, design, draw


def science(r):
    return [r[k] for k in ("seed", "state", "score", "reference")]


def time_block(spec, row, design, draw):
    task = spec["key"].split("/")[0]
    prepare = rescue_study.inputs if spec["horizon"] == 96 else rare.data
    (_, nets), setup = meter(lambda: prepare(task, True))
    seeds = row["seeds"][-6:]
    priority = row["plan"]["orders"]["history"]

    def fit(recipe, j):
        # Mutable state and clocks are local. The two data blocks are read only.
        return science(copy(nets[j % 2]).confirm(recipe, seeds[j])[0])

    base, reference = meter(lambda: [fit(BASE, j) for j in range(6)])
    arms = {}
    for name in spec["order"]:
        cells, spans = {}, {}
        lock = Lock()

        def check(i, j):
            start = perf_counter_ns() - begin
            value = fit(row["recipes"][priority[i]], j)
            stop = perf_counter_ns() - begin
            with lock:
                k = f"{i}/{j}"
                require(k not in cells, "duplicate purchase")
                cells[k] = value
                spans[k] = [start, stop]
            return value[-1] > 0.99 * base[j][-1]

        def execute():
            nonlocal begin
            begin = perf_counter_ns()
            return _dispatch(
                design, draw, check, 4, prioritize=name != "fifo", barrier=name == "barrier"
            )

        begin = 0
        verdict, timer = meter(execute)
        arms[name] = dict(cells=cells, spans=spans, verdict=verdict, timer=timer)
    return dict(spec=spec, setup=setup, reference=reference, base=base, arms=arms)


def acquire():
    fetch("penn")
    native()
    system = env()
    rows = []
    for spec, row, design, draw in roster():
        path = LAB / (spec["key"] + ".json")
        intent = path.with_suffix(".start")
        binding = dict(
            spec=spec, env=system, maximum_units=spec["horizon"] * (6 + 3 * design.budget)
        )
        if not path.exists():
            require(not intent.exists(), "unresolved charge at " + spec["key"])
            write(intent, encode(binding))
            result = time_block(spec, row, design, draw)
            write(path, encode(dict(value=result, sha=digest(result))))
        x = read(path)
        require(
            read(intent) == binding
            and digest(x["value"]) == x["sha"]
            and x["value"]["spec"] == spec,
            "changed timing receipt",
        )
        rows.append(x["value"])
        print(len(rows), spec["key"], "complete", flush=True)
    return dict(environment=system, rows=rows)


def verify(report):
    # Access the archived long outcomes only here, after all fits have returned.
    scores = {**archive(PUBLIC, "exam"), **archive(PUBLIC / "rare", "exam")}
    wall = {n: [] for n in METHODS}
    cpu = {n: [] for n in METHODS}
    summary = dict(
        candidate_units_per_arm=0, reference_units=0, candidate_checks_per_arm=0, reference_checks=0
    )
    for (spec, row, design, draw), r in zip(roster(), report["rows"], strict=True):
        require(spec == r["spec"] and set(r["arms"]) == set(METHODS), "changed draw or method")
        matrix = scores[spec["key"]]["exam"]
        timings(r["setup"])
        timings(r["reference"])
        require(r["base"] == [science(pair) for pair in matrix[-1]], "baseline drift")
        paid = {}
        truth = outcomes(matrix)

        def observed(i, j):
            index = row["plan"]["orders"]["history"][i]
            paid[f"{i}/{j}"] = science(matrix[index][j])
            return truth[index][j]

        verdict = design._run(draw, observed)
        for arm, value in r["arms"].items():
            require(value["verdict"] == verdict and value["cells"] == paid, "worker checks changed")
            t = value["timer"]
            timings(t)
            spans = value["spans"]
            require(spans.keys() == paid.keys(), "missing check timing")
            events = []
            last = {}
            for key in paid:
                i = key.split("/")[0]
                start, stop = spans[key]
                require(last.get(i, 0) <= start < stop <= t["wall_ns"], "invalid check order")
                last[i] = stop
                events.extend(((start, 1), (stop, -1)))
            busy = 0
            for _, change in sorted(events):
                busy += change
                require(0 <= busy <= 4, "worker count exceeded")
            wall[arm].append(t["wall_ns"])
            cpu[arm].append(t["cpu_ns"])
        summary["candidate_units_per_arm"] += spec["horizon"] * len(paid)
        summary["reference_units"] += 6 * spec["horizon"]
        summary["candidate_checks_per_arm"] += len(paid)
        summary["reference_checks"] += 6

    def compare(first, second):
        ratios = [a / b for a, b in zip(wall[first], wall[second], strict=True)]
        rng = Random(SEED)
        boot = sorted(median(rng.choices(ratios, k=len(ratios))) for _ in range(20000))
        return dict(
            median=median(ratios),
            faster=sum(x < 1 for x in ratios),
            interval=[boot[499], boot[19499]],
        )

    return dict(
        **summary,
        wall_s={k: sum(v) / 1e9 for k, v in wall.items()},
        cpu_s={k: sum(v) / 1e9 for k, v in cpu.items()},
        priority_vs_barrier=compare("priority", "barrier"),
        fifo_vs_barrier=compare("fifo", "barrier"),
        priority_vs_fifo=compare("priority", "fifo"),
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--train", action="store_true")
    args = cli.parse_args()
    if args.train:
        with exclusive(LAB):
            result, cost = meter(acquire)
            summary = verify(result)
            out = LAB / RESULT.name
            if out.exists():
                old = decode(gzip.decompress(out.read_bytes()))
                require(
                    old == dict(**result, summary=summary, cost=old["cost"]), "timing run changed"
                )
            else:
                raw = encode(dict(**result, summary=summary, cost=cost))
                write(out, gzip.compress(raw, mtime=0))
    else:
        result = decode(gzip.decompress(RESULT.read_bytes()))
        summary = verify(result)
        require(summary == result["summary"], "worker summary changed")
    print(summary, flush=True)


if __name__ == "__main__":
    main()
