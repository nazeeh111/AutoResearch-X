"""Exploratory paired replay. Every dispatch order must buy exactly the serial cells."""

import argparse
from collections import defaultdict
from heapq import heappop, heappush
from random import Random
from statistics import fmean

from arx.common import digest, read
from arx.funded import _Window
from arx.sequential import SequentialAudit
from study.check import require
from study.records import encode, load, write
from study.rescue_study import PUBLIC, outcomes

DRAWS = 256
SEED = 712047
K = 6


def schedule(order, lengths, wins, cap, workers, *, barrier=False):
    """Ideal unit-duration checks. Rank is the row ID. Refill only on completion."""
    window = _Window(order, K, cap)
    running = []
    completed = set()
    first = cap
    time = 0
    while window.ready or running:
        limit = workers if not barrier or not running else 0
        while window.ready and len(running) < limit:
            i = window.take()
            heappush(running, (time + lengths[i], i))
        time = running[0][0]
        while running and running[0][0] == time:
            _, i = heappop(running)
            completed.add(i)
            if i in wins:
                first = min(time, first)
            window.refund(K - lengths[i])
    return completed, first, time


def group(plan, truth, design, rng, draws=DRAWS):
    history = plan["orders"]["history"]
    # Preserve one history-based admission draw even for another dispatch ranker.
    priorities = {
        k: [v.index(i) for i in history]
        for k, v in {
            "history": history,
            "validation": plan["orders"]["current"],
            "slope": plan["orders"]["slope"],
            "reverse": history[::-1],
        }.items()
    }
    win = {j for j, i in enumerate(history) if all(truth[i])}
    y = [truth[i] for i in history]
    cap = design.budget
    fields = defaultdict(list)
    for _ in range(draws):
        order, cols = design._draw(rng.randrange)
        lengths = [
            next((a for a, j in enumerate(c, 1) if not r[j]), K)
            for c, r in zip(cols, y, strict=True)
        ]
        # The original serial procedure in the exact order on its tape.
        paid, used, first = set(), 0, cap
        for i in order:
            if used + K > cap:
                break
            used += lengths[i]
            paid.add(i)
            if i in win:
                first = min(first, used)
        fields["used"].append(used)
        fields["hits"].append(len(paid & win))
        fields["draw"].append(first)
        for name, rank in priorities.items():
            costs = [0] * len(order)
            for i, r in enumerate(rank):
                costs[r] = lengths[i]
            priority = [rank[i] for i in order]
            expected = {rank[i] for i in paid}
            # All methods preserve the entire ordered sequence of checks WITHIN each
            # row. Identical rows therefore imply identical cells and identical spend.
            seen, early, elapsed = schedule(priority, costs, {rank[i] for i in win}, cap, 1)
            require(seen == expected and elapsed == used, "serial purchases changed")
            fields[name].append(early)
        for barrier, label in ((True, "barrier_4"), (False, "async_4")):
            seen, _, elapsed = schedule(order, lengths, win, cap, 4, barrier=barrier)
            require(seen == paid, "worker purchases changed")
            fields[label].append(elapsed)
    return {k: fmean(v) for k, v in fields.items()}


def summary(groups):
    rows = list(groups.values())

    def contrast(a, b):
        values = [x[a] - x[b] for x in rows]
        draws = Random(SEED)
        boot = sorted(fmean(draws.choices(values, k=len(rows))) for _ in range(20000))
        return dict(
            delta=fmean(values),
            interval=[boot[499], boot[19499]],
            lower=sum(v < 0 for v in values),
            higher=sum(v > 0 for v in values),
        )

    return dict(
        overall={k: fmean(row[k] for row in rows) for k in rows[0]},
        history_vs_draw=contrast("history", "draw"),
        async_vs_barrier=contrast("async_4", "barrier_4"),
        by_task=groups,
    )


def replay(folder, misses):
    def stage(name):
        m = read(folder / (name + ".json"))
        return dict(load(folder, name, m["archive"], m["context"]))

    short = stage("screen")
    long = stage("exam")
    require(short.keys() == long.keys(), "panel changed")
    design = SequentialAudit(20, K, misses)
    by_task = defaultdict(list)
    for key in sorted(short):
        rng = Random(digest([SEED, misses, key]))
        row = group(short[key]["plan"], outcomes(long[key]["exam"]), design, rng)
        by_task[key.split("/")[0]].append(row)
    per_task = {}
    for task, rows in by_task.items():
        require(len(rows) == 8, "missing slates")
        per_task[task] = {k: fmean(r[k] for r in rows) for k in rows[0]}
    return dict(**summary(per_task), design=design.describe(), slates=len(short))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    output = PUBLIC / "funded.json"
    results = dict(draws_per_slate=DRAWS, seed=SEED)
    for name, folder, m in (("first", PUBLIC, 5), ("second", PUBLIC / "rare", 1)):
        r = results[name] = replay(folder, m)
        print(name, r["overall"], r["history_vs_draw"], r["async_vs_barrier"], flush=True)
    if args.save:
        write(output, encode(results))
    require(results == read(output), "dispatch replay changed")


if __name__ == "__main__":
    main()
