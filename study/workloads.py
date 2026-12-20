"""Trusted workloads. Only the observer callback crosses the search boundary."""

import csv
import io
import json
import math
import random
import time

import numpy as np

from arx.exchange import Observation
from study.neural import BASE, HORIZON, prepare, proposals, seed
from study.sources import STUDY, penn, verified

NAS = (
    "alexnet_imagenet",
    "cudaconvnet_cifar10",
    "cudaconvnet_svhn",
    "deep_resnets_cifar10",
    "deep_resnets_tinyimagenet",
    "lstm_ptb",
    "metaqnn_cifar10",
    "metaqnn_svhn",
)
BLOCKS = 4


def divided(name, n):
    order = list(range(n))
    random.Random(f"exchange/roster/{name}").shuffle(order)
    return order[:80], [order[j : j + 48] for j in range(80, n - 47, 48)]


def architecture(name, *, terminal=False):
    """Use complete equal quanta. Never inspect a validation value past the current phase."""
    if name not in NAS:
        raise ValueError("unknown architecture archive")
    raw = verified("nas", "data/" + name + ".csv")
    reader = csv.reader(io.StringIO(raw.decode()))
    fields = next(reader)
    columns = [
        j for j, c in enumerate(fields) if c.startswith(("ep_", "acc_")) and not c.endswith("_0")
    ]
    if len(columns) < 20:
        raise ValueError("too few architecture checkpoints")
    stem = fields[columns[0]].split("_")[0]
    if [fields[j] for j in columns] != [f"{stem}_{n + 1}" for n in range(len(columns))]:
        raise ValueError("unordered or duplicate architecture checkpoints")
    horizon = 50 if len(columns) >= 50 else 20
    quantum = len(columns) // horizon
    cap = 21 if horizon == 50 else 11
    chosen = (
        [columns[horizon * quantum - 1]]
        if terminal
        else [columns[t * quantum - 1] for t in range(1, cap + 1)]
    )
    direction = -1 if name == "lstm_ptb" else 1
    values = np.array([[direction * float(row[j]) for j in chosen] for row in reader])
    if not np.isfinite(values).all():
        raise ValueError(f"nonfinite architecture score in {name}")
    expected = json.loads((STUDY / "tasks.json").read_text())["architecture_rows_and_columns"][name]
    if [len(values), len(columns)] != expected:
        raise ValueError("architecture population changed")
    return values, quantum, horizon


class Archive:
    def __init__(self, curves, times=None):
        if not np.isfinite(curves).all():
            raise ValueError("invalid trajectory")
        if times is not None and (
            not np.isfinite(times).all() or np.min(times) <= 0 or np.min(np.diff(times)) < 0
        ):
            raise ValueError("invalid cumulative prices")
        self.curves = curves.tolist()
        self.times = times.tolist() if times is not None else None

    def __call__(self, index, t):
        return Observation(
            tuple(self.curves[index][:t]), self.times[index][t - 1] if self.times else t
        )


class Search:
    """Share identical deterministic prefixes but charge each strategy for using them."""

    def __init__(self, net, name, block):
        self.net = net
        self.seed = seed("search", name, block)
        self.recipes = proposals(name, block)
        self.states = [net.initial() for _ in self.recipes]
        self.losses = [[] for _ in self.recipes]
        self.training = [[] for _ in self.recipes]
        self.scoring = [[] for _ in self.recipes]
        self.cpu = [[] for _ in self.recipes]
        self.wall = [[] for _ in self.recipes]
        w, c = time.perf_counter_ns(), time.process_time_ns()
        a, b = net.initial(), net.initial()
        v = net.advance(BASE, self.seed, a, 0, 2)
        u = net.advance(BASE, self.seed, b, 0, 1) + net.advance(BASE, self.seed, b, 1, 2)
        if v != u or not np.array_equal(a, b):
            raise ValueError("baseline restart changed the training trajectory")
        self.baseline = {
            "quality": v,
            "wall_ns": time.perf_counter_ns() - w,
            "cpu_ns": time.process_time_ns() - c,
        }

    def __call__(self, i, t):
        while len(self.losses[i]) < t:
            step = len(self.losses[i])
            w, c = time.perf_counter_ns(), time.process_time_ns()
            (val,) = self.net.advance(self.recipes[i], self.seed, self.states[i], step, step + 1)
            self.cpu[i].append(time.process_time_ns() - c)
            self.wall[i].append(time.perf_counter_ns() - w)
            self.training[i].append(self.net.fit_ns)
            self.scoring[i].append(self.net.eval_ns)
            self.losses[i].append(val)
        return Observation(tuple(self.losses[i][:t]), t)

    def report(self):
        return {
            "baseline": self.baseline,
            "seed": self.seed,
            "recipes": self.recipes,
            "quality": self.losses,
            "cpu_ns": self.cpu,
            "wall_ns": self.wall,
            "training_ns": self.training,
            "evaluation_ns": self.scoring,
            "working_state_bytes": sum(a.nbytes for a in self.states),
            "validation_rows": len(self.net.w),
        }


def live_networks(name):
    data = penn(name, final=True)
    return {s: prepare(data, s) for s in ("same", "more")}


def confirm(nets, name, block, finalists, *, sealed=None):
    """A fresh start per setting, seed and recipe. Reuse only identical comparisons."""
    configs = proposals(name, block)
    if len(set(configs)) != 48 or BASE in configs:
        raise ValueError("duplicate proposal")
    roles = [-1, *sorted(finalists)]
    runs = {str(j): [] for j in roles}
    for j in range(5):
        setting = "same" if j < 3 else "more"
        key = seed("confirm", name, block, j)
        random.Random(key).shuffle(roles)
        for idx in roles:
            recipe = BASE if idx == -1 else configs[idx]
            if sealed is None:
                record, _ = nets[setting].confirm(recipe, key)
            else:
                from study.records import checkpoint

                job = f"{name}/{block}/{idx}/{key}"
                record = checkpoint(
                    "fit", job, sealed, lambda: nets[setting].confirm(recipe, key)[0], units=HORIZON
                )["data"]
                if record["seed"] != key:
                    raise ValueError("changed seed on restart")
            runs[str(idx)].append({"setting": setting, **record})
    return {
        "fits": runs,
        "test_rows": len(nets["same"].w),
        "horizon": HORIZON,
        "passed": sorted(i for i in finalists if gate(runs, i)),
    }


def gate(fits, idx):
    """Require every paired win and at least 1% lower mean cross-entropy."""
    old, new = fits["-1"], fits[str(idx)]
    if len(old) != 5 or len(new) != 5 or len({x["seed"] for x in old}) != 5:
        raise ValueError("incomplete confirmation")
    for j, (a, b) in enumerate(zip(old, new)):
        if (
            a["seed"] != b["seed"]
            or a["setting"] != b["setting"]
            or a["setting"] != ("same" if j < 3 else "more")
        ):
            raise ValueError("unpaired confirmation")
        for x in (a, b):
            if not (
                math.isfinite(x["score"])
                and x["score"] <= 0
                and abs(x["score"] - x["reference"]) < 1e-9
            ):
                raise ValueError("unverified terminal score")
    deltas = [b["score"] - a["score"] for a, b in zip(old, new)]
    return min(deltas) > 0 and math.fsum(r["score"] for r in new) >= 0.99 * math.fsum(
        r["score"] for r in old
    )
