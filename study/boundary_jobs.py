"""Metered real training and an independent NumPy decision for each clean restart."""

import math
import random
import re
import time
from functools import lru_cache

import numpy as np

from study.boundary_data import data, network
from study.check import require
from study.neural import BASE, proposals, seed
from study.sources import sha

N, K = 24, 6
IDS = list(range(N))
SLOTS = 3
FULL = 96
SHORT = 24
BUDGET = 19
# All methods reproduce the 8-unit baseline with a checkpoint and without.
COMMON = 16 + 8 * N + K * FULL
BILL = COMMON + BUDGET * FULL
SCREEN = 16 + 8 * N + 6 * 14 + (N + 1) * SHORT
PANEL = (N + 1) * K * FULL


def inputs(key):
    name, b = key.rsplit("/", 1)
    recipes = [list(r) for r in proposals("boundary/" + name, int(b))[:N]]
    seeds = [seed("boundary", key, j) for j in range(2 + K)]
    require(
        len(set(seeds)) == 2 + K and len({tuple(r) for r in recipes} | {BASE}) == N + 1,
        "nonunique input",
    )
    return recipes, seeds


@lru_cache(maxsize=1)
def nets(n, phase):
    terminal = phase != "screen"
    source = data(n, terminal)
    parts = [len(source[1][source[2] == i]) for i in range(4 if terminal else 2)]
    screen = [network(source, 1, h) for h in (FULL, SHORT)] if phase != "exam" else []
    final = [network(source, side, FULL) for side in (2, 3)] if terminal else []
    return parts, screen, final


def ranked(curves, t, options):
    return sorted(options, key=lambda i: (-curves[i][t - 1], i))


def halves(curves):
    top = ranked(curves, 2, IDS)
    middle = ranked(curves, 6, top[:12])
    return middle[:6], middle[6:] + top[12:]


def run_screen(dev, short, recipes, seeds):
    states = [dev.initial() for _ in IDS]
    baseline = dev.initial()
    restart = dev.initial()
    costs = []
    curves = [[] for _ in IDS]

    def train(i, recipe, state, start, end):
        w, c = time.perf_counter_ns(), time.process_time_ns()
        values = dev.advance(recipe, seeds[0], state, start, end)
        costs.append(
            dict(
                i=i,
                start=start,
                end=end,
                wall_ns=time.perf_counter_ns() - w,
                cpu_ns=time.process_time_ns() - c,
                training_ns=dev.fit_ns,
                evaluation_ns=dev.eval_ns,
            )
        )
        return values

    base = train(-1, BASE, baseline, 0, 8)
    again = train(-1, BASE, restart, 0, 4) + train(-1, BASE, restart, 4, 8)
    require(base == again and np.array_equal(baseline, restart), "baseline restart changed")
    # The union pays for the complete halving path and every fixed eight-unit prefix.
    for i in IDS:
        curves[i] = train(i, recipes[i], states[i], 0, 2)
    for i in IDS:
        curves[i] += train(i, recipes[i], states[i], 2, 6)
    selection, _ = halves(curves)
    for i in IDS:
        curves[i] += train(i, recipes[i], states[i], 6, 8)
    for i in selection:
        curves[i] += train(i, recipes[i], states[i], 8, 22)
    states_sha = [sha(s.tobytes()) for s in states]
    cheap = [short.confirm(r, seeds[1])[0] for r in [*recipes, BASE]]
    return dict(
        base=base,
        baseline=sha(baseline.tobytes()),
        curves=curves,
        states=states_sha,
        costs=costs,
        cheap=cheap,
        validation=len(dev.w),
        state_bytes=baseline.nbytes * (N + 2),
    )


def run_exam(final, recipes, seeds):
    fits = [[] for _ in range(N + 1)]
    for j, s in enumerate(seeds[2:]):
        order = list(range(N + 1))
        random.Random(s).shuffle(order)
        for i in order:
            r = recipes[i] if i < N else BASE
            fits[i].append(final[j % 2].confirm(r, s)[0])
    return fits


def generate(key, phase):
    recipes, seeds = inputs(key)
    parts, screen, final = nets(key.rsplit("/", 1)[0], phase)
    row = {"parts": parts, "recipes": recipes, "seeds": seeds}
    if screen:
        row["screen"] = run_screen(*screen, recipes, seeds)
    if final:
        row["exam"] = run_exam(final, recipes, seeds)
    return row


def checked(r, s):
    require(
        r["seed"] == s
        and r["score"] <= 0
        and r["reference"] <= 0
        and abs(r["score"] - r["reference"]) < 1e-9
        and re.fullmatch("[0-9a-f]{64}", r["state"]),
        "unverified measurement",
    )
    require(
        all(type(v) is int and v >= 0 for k, v in r.items() if k.endswith("_ns")), "invalid timing"
    )


def proxy_signals(row):
    cheap = row["screen"]["cheap"]
    require(len(cheap) == N + 1, "missing proxy restart")
    for r in cheap:
        checked(r, row["seeds"][1])
    signals = [[r[f] > cheap[-1][f] for r in cheap[:-1]] for f in ("reference", "score")]
    require(signals[0] == signals[1], "proxy sign changed")
    return signals[0]


def decisions(row):
    fits = row["exam"]
    require(len(fits) == N + 1, "missing final candidate")
    for arm in fits:
        require(len(arm) == K, "missing seeds")
        for r, s in zip(arm, row["seeds"][2:], strict=True):
            checked(r, s)

    def reduce(field):
        base = [r[field] for r in fits[-1]]
        require(max(base) < 0, "degenerate baseline loss")
        responses = []
        for arm in fits[:-1]:
            vals = [r[field] for r in arm]
            wins = [v > w for v, w in zip(vals, base)]
            enough = [math.fsum(vals[a::2]) >= 0.99 * math.fsum(base[a::2]) for a in (0, 1)]
            responses.append((wins, enough))
        return responses

    independent = reduce("reference")
    require(independent == reduce("score"), "promotion threshold disputed")
    return [wins[:-1] + [wins[-1] and all(enough)] for wins, enough in independent]


def validate(key, row, phase):
    require((row["recipes"], row["seeds"]) == inputs(key), "changed seed or proposal")
    require(
        len(row["parts"]) == (2 if phase == "screen" else 4) and min(row["parts"]) > 0,
        "missing partition",
    )
    if phase != "exam":
        a = row["screen"]
        curves = a["curves"]
        require(len(curves) == N and min(map(len, curves)) >= 8, "short prefix")
        require(
            len(a["base"]) == 8
            and len(a["states"]) == N
            and all(re.fullmatch("[0-9a-f]{64}", s) for s in [a["baseline"], *a["states"]]),
            "missing state",
        )
        top, _ = halves(curves)
        require([len(c) for c in curves] == [22 if i in top else 8 for i in IDS], "halving charge")
        pairs = (
            [(-1, 0, 8), (-1, 0, 4), (-1, 4, 8)]
            + [(i, start, h) for start, h in ((0, 2), (2, 6), (6, 8)) for i in IDS]
            + [(i, 8, 22) for i in top]
        )
        require(
            [(z["i"], z["start"], z["end"]) for z in a["costs"]] == pairs
            and sum(h - start for _, start, h in pairs) + SHORT * (N + 1) == SCREEN,
            "missing timing interval",
        )
        proxy_signals(row)
    if phase != "screen":
        decisions(row)
