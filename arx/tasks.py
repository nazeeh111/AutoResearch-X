"""Trusted evaluators. The only editable input is a typed recipe."""

from __future__ import annotations

import math
import random
import time
import zlib
from pathlib import Path

from .common import check, digest, seed_of

CORPUS = {
    "train": "2020ddbb2988648b625422110087228b5cddf29572655b5cc56d3f1543d436f8",
    "dev": "387fb6cccfe3979eb8fbfa5277eaab98a8def80ef6290fbe747a4dd2b4aec324",
    "transfer_train": "fda798c4397519edcd7973de246bf7e507190c8b752886fe843a9a50d83829a0",
    "final": "7d9ad2947ce43102b6a0bba097acf53f02e7a868c685fdeb4f58430ecb5bb53c",
    "transfer": "1864c5e88a1b71f85c803b963f8156998d030d0ef4ed67d7ce331a428fb96f1a",
}


def corpus(directory, split):
    path = Path(directory) / split
    check(
        not path.is_symlink() and path.is_file(),
        "prepare the pinned text with scripts/prepare.py text",
    )
    raw = path.read_bytes()
    check(digest(raw) == CORPUS[split], f"protected {split} corpus changed")
    return raw


def compressed(job, data):
    recipe = job["recipe"]
    raw = corpus(data, job["split"])
    size = 512 if job["split"] == "transfer" else 4096
    rng = random.Random(seed_of(job["seed"], job["split"]))
    total = round(job.get("previous_score", 0) * size * job["start"])
    for idx in range(job["end"]):
        if idx < job["start"]:
            rng.randrange(len(raw) - size + 1)
            continue
        offset = rng.randrange(len(raw) - size + 1)
        coder = zlib.compressobj(
            recipe["level"], zlib.DEFLATED, recipe["window"], recipe["memory"], recipe["strategy"]
        )
        compressed = coder.compress(raw[offset : offset + size]) + coder.flush()
        check(zlib.decompress(compressed) == raw[offset : offset + size], "lossy compression")
        total += len(compressed)
    return total / (size * job["end"]), {"bytes_in": size * job["end"], "bytes_out": total}


def simulate(job):
    """Crossing learning curves. No measured GPU or language-model claims."""
    recipe = job["recipe"]
    early = recipe["speed"]
    stability = recipe["stability"]
    interaction = recipe["mix"]
    env = job["split"]
    # The fast solver has a floor. Its response changes on the shifted distribution.
    penalty = 0.27 if env == "transfer" else 0.08
    floor = (
        1.5
        + penalty * early**2
        + 0.17 * (stability - 1.5) ** 2
        + 0.12 * (interaction - 0.5 * stability) ** 2
    )
    t = job["end"] / job["quantum"]
    rng = random.Random(seed_of(job["seed"], env))
    noise = rng.gauss(0, 0.035) + rng.gauss(0, 0.028) * early
    transient = 2.1 * math.exp(-0.48 * (early + 0.6) * t)
    return floor + transient + noise, {"synthetic": True}


def routes(job):
    """Generate point sets, commit to a tour, check it, then measure length."""
    cost = []
    r = job["recipe"]
    for example in range(job["start"], job["end"]):
        rng = random.Random(seed_of(job["seed"], job["split"], example))
        if job["split"] == "transfer":
            locations = [(0.6 * (i % 2) + rng.random() * 0.4, rng.random()) for i in range(36)]
        else:
            locations = [(rng.random(), rng.random()) for _ in range(22)]
        dist = [[math.dist(x, y) for x in locations] for y in locations]
        tour = [0]
        unseen = set(range(1, len(locations)))
        while unseen:
            here = tour[-1]

            def score(i):
                onward = min((dist[i][j] for j in unseen if j != i), default=dist[i][0])
                return (dist[here][i] + r["future"] * onward + r["depot"] * dist[0][i], i)

            selected = min(unseen, key=score)
            tour.append(selected)
            unseen.remove(selected)
        tour.append(0)
        for _ in range(r["passes"]):
            for i in range(1, len(tour) - 2):
                for j in range(i + 1, len(tour) - 1):
                    a, b, c, d = tour[i - 1], tour[i], tour[j], tour[j + 1]
                    if dist[a][b] + dist[c][d] > dist[a][c] + dist[b][d]:
                        tour[i : j + 1] = tour[i : j + 1][::-1]
        check(tour[-1] == 0 and sorted(tour[:-1]) == list(range(len(locations))), "invalid tour")
        cost.append(sum(dist[i][j] for i, j in zip(tour, tour[1:])) / math.sqrt(len(locations)))
    total = math.fsum(cost) + job["start"] * job.get("previous_score", 0.0)
    return total / job["end"], {"tours": len(cost)}


def evaluate(job, data, checkpoint=None, callback=None):
    started = time.perf_counter()
    if job["task"] in ("nanochat", "trace-rtl"):
        from .training import train

        return train(job, data, checkpoint, callback)
    check(job["device"] == "cpu", "this evaluator is CPU only")
    if job["task"] == "compression":
        score, details = compressed(job, data)
    elif job["task"] == "simulator":
        score, details = simulate(job)
    elif job["task"] == "routing":
        score, details = routes(job)
    else:
        raise ValueError("unknown trusted evaluator")
    return {
        "score": score,
        "details": details,
        "training_s": 0.0,
        "evaluation_s": time.perf_counter() - started,
        "curve": [[job["end"], score]],
    }, None
