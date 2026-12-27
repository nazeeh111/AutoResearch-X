"""Time real four-worker audits on the same draw. See study/dispatch.md."""

import argparse
import gzip
from collections import Counter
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
REPEAT = (*METHODS, "sync-fifo")


def archive(folder, phase):
    seal = read(folder / (phase + ".json"))
    return {k: r for k, r in load(folder, phase, seal["archive"], seal["context"])}


def roster(repeat=False):
    panels = [(PUBLIC, 96, 5), (PUBLIC / "rare", 192, 1)]
    tasks = [
        (k, h, m, r)
        for d, h, m in panels
        for k, r in archive(d, "screen").items()
        if k.endswith("/0") != repeat
    ]
    counts = Counter(k.split("/")[0] for k, *_ in tasks)
    require(
        len(counts) == 27 and set(counts.values()) == {7 if repeat else 1},
        "missing or repeated table",
    )
    rng = Random(SEED + repeat)
    rng.shuffle(tasks)
    orders = list(permutations(REPEAT if repeat else METHODS))
    rng.shuffle(orders)
    for j, (key, h, m, row) in enumerate(tasks):
        design = SequentialAudit(20, 6, m)
        draw = design._draw(Random(digest([SEED + repeat, key])).randrange)
        spec = dict(
            key=key,
            horizon=h,
            order=list(orders[j % len(orders)]),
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
                design,
                draw,
                check,
                4,
                prioritize=name in ("barrier", "priority"),
                barrier=name in ("barrier", "sync-fifo"),
            )

        begin = 0
        verdict, timer = meter(execute)
        arms[name] = dict(cells=cells, spans=spans, verdict=verdict, timer=timer)
    return dict(spec=spec, setup=setup, reference=reference, base=base, arms=arms)


def acquire(folder, repeat):
    fetch("penn")
    native()
    system = env()
    rows = []
    for spec, row, design, draw in roster(repeat):
        path = folder / (spec["key"] + ".json")
        intent = path.with_suffix(".start")
        binding = dict(
            spec=spec,
            env=system,
            maximum_units=spec["horizon"] * (6 + len(spec["order"]) * design.budget),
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


def verify(report, repeat=False):
    # Access the archived long outcomes only here, after all fits have returned.
    scores = {**archive(PUBLIC, "exam"), **archive(PUBLIC / "rare", "exam")}
    methods = REPEAT if repeat else METHODS
    wall = {n: Counter() for n in methods}
    cpu = {n: Counter() for n in methods}
    arrival = Counter()
    hits = successful = 0
    summary = dict(
        candidate_units_per_arm=0, reference_units=0, candidate_checks_per_arm=0, reference_checks=0
    )
    for (spec, row, design, draw), r in zip(roster(repeat), report["rows"], strict=True):
        require(spec == r["spec"] and set(r["arms"]) == set(methods), "changed draw or method")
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
        hits += len(verdict["qualified"])
        successful += int(bool(verdict["qualified"]))
        table = spec["key"].split("/")[0]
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
            require(t["cpu_ns"] > 0, "missing process clock")
            wall[arm][table] += t["wall_ns"]
            cpu[arm][table] += t["cpu_ns"]
            if verdict["qualified"]:
                arrival[arm] += min(last[str(i)] for i in verdict["qualified"])
        summary["candidate_units_per_arm"] += spec["horizon"] * len(paid)
        summary["reference_units"] += 6 * spec["horizon"]
        summary["candidate_checks_per_arm"] += len(paid)
        summary["reference_checks"] += 6

    def compare(first, second, values=wall):
        ratios = [a / values[second][task] for task, a in values[first].items()]
        rng = Random(SEED + repeat)
        boot = sorted(median(rng.choices(ratios, k=len(ratios))) for _ in range(20000))
        return dict(
            median=median(ratios),
            faster=sum(x < 1 for x in ratios),
            interval=[boot[499], boot[19499]],
        )

    if repeat:
        summary.update(
            primary=compare("fifo", "sync-fifo"),
            cpu_ratio=compare("fifo", "sync-fifo", cpu),
            barrier_vs_sync_fifo=compare("barrier", "sync-fifo"),
            successful=successful,
            hits=hits,
            mean_first_s={k: v / 1e9 / successful for k, v in arrival.items()},
        )
    return dict(
        **summary,
        wall_s={k: sum(v.values()) / 1e9 for k, v in wall.items()},
        cpu_s={k: sum(v.values()) / 1e9 for k, v in cpu.items()},
        priority_vs_barrier=compare("priority", "barrier"),
        fifo_vs_barrier=compare("fifo", "barrier"),
        priority_vs_fifo=compare("priority", "fifo"),
    )


def run(train, repeat):
    public = PUBLIC / "worker-repeat.json.gz" if repeat else RESULT
    folder = LAB.with_name("worker-repeat") if repeat else LAB
    if train:
        with exclusive(folder):
            result, cost = meter(lambda: acquire(folder, repeat))
            summary = verify(result, repeat)
            out = folder / public.name
            if out.exists():
                old = decode(gzip.decompress(out.read_bytes()))
                require(
                    old == dict(**result, summary=summary, cost=old["cost"]), "timing run changed"
                )
            else:
                raw = encode(dict(**result, summary=summary, cost=cost))
                write(out, gzip.compress(raw, mtime=0))
    else:
        result = decode(gzip.decompress(public.read_bytes()))
        summary = verify(result, repeat)
        require(summary == result["summary"], "worker summary changed")
    print(summary, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--train", action="store_true")
    cli.add_argument("--panel", choices=["pilot", "repeat", "both"], default="both")
    args = cli.parse_args()
    if args.panel != "repeat":
        run(args.train, False)
    if args.panel != "pilot":
        run(args.train, True)
