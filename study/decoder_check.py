"""Recompute each paid decoder trajectory from zero, then replay policies in reverse order."""

import argparse
import math
import time
from collections import defaultdict
from statistics import fmean

import numpy as np

from arx.common import check, digest, read
from arx.exchange import Observation
from arx.study import exclusive
from arx.worker import rss
from scripts.reference_forward import examples, source_text
from study import decoders as d
from study.policies import controls, measure
from study.records import encode, write
from study.sources import ROOT


def replay(task, frozen, run):
    plan = frozen["spec"]["tasks"][task]["plan"]
    q = plan["protocol"]["quantum"] // 8
    groups = defaultdict(list)
    for job in frozen["jobs"]:
        if job["task"] == plan["evaluator"]:
            groups[job["trial"], job["seed"]].append(job)
    curves = {}
    for (i, seed), rows in reversed(groups.items()):
        stop = max(r["end"] for r in rows)
        job = dict(
            task=plan["evaluator"],
            seed=seed,
            recipe=rows[0]["recipe"],
            split="dev",
            start=0,
            end=stop,
            quantum=q,
            horizon=48 * q,
            **plan["hardware"],
        )
        result = run(task, i, job)
        check(len(result["curve"]) == stop // q, "missing uninterrupted steps")
        for row in rows:
            lo, hi = row["start"], row["end"]
            check(row["initial"] == result["states"].get(str(lo)), "different optimizer input")
            check(
                row["curve"] == result["curve"][lo // q : hi // q],
                "segmentation changed validation",
            )
            check(row["checkpoint"] == result["states"][str(hi)], "different optimizer state")
        curves[i, seed] = [x for _, x in result["curve"]]
    check(len(groups) == 98, "missing decoder seed")
    # Use a second implementation of prefix slicing, minus signs and seed pairing.
    rules = controls("fresh", None, task)
    decisions = {}
    for name in reversed(d.ARMS):
        longer = name == "longer-5"

        def read_prefix(i, t):
            first = curves[i, d.seed(task, "search", 0)]
            if longer:
                return Observation(tuple(-x for x in first[1 : 2 * t : 2]), t)
            second = curves[i, d.seed(task, "search", 1)]
            return Observation(
                tuple(fmean((-x, -y)) for x, y in zip(first[:t], second[:t], strict=True)), t
            )

        decisions[name] = measure(rules["point-5" if longer else name], d.FRESH, read_prefix)
    check(
        digest(d.untimed(decisions)) == digest(d.untimed(frozen[task])),
        "arm order or replay changed decisions",
    )
    return {
        "trajectories": len(groups),
        "units": sum(map(len, curves.values())),
        "schedules": len(decisions),
        "decisions": digest(d.untimed(decisions)),
    }


def targets(task, frozen):
    """Compare both sources and original target bytes. Only permitted after search is sealed."""
    from arx.training import batches

    plan = frozen["spec"]["tasks"][task]["plan"]
    text = source_text(task, ROOT / "work")
    checks = []
    for lane in range(5):
        seed = d.seed(task, "confirm", lane)
        for split in d.SETTINGS:
            job = dict(seed=seed, task=plan["evaluator"], split=split, **plan["hardware"])
            batch, _, actual = batches(job, ROOT / "work/data")
            x, y = batch(actual, 0)
            inputs, reference = examples(task, seed, split, text)
            np.testing.assert_array_equal(inputs, x.numpy())
            compare(reference, y.numpy())
            checks.append(
                dict(
                    split=split,
                    seed=seed,
                    shape=list(reference.shape),
                    inputs=digest(inputs.tobytes()),
                    targets=digest(reference.tobytes()),
                )
            )
        check(checks[-2]["targets"] != checks[-1]["targets"], "identical targets across settings")
    return checks


def compare(reference, observed):
    check(
        reference.shape == observed.shape and np.array_equal(reference, observed),
        "wrong target bytes",
    )


def audit():
    from arx.training import train

    frozen, seal = d.run(d.LOCAL, "search", True)
    binding = {"search": seal, "audit": digest((ROOT / "study/decoder_check.py").read_bytes())}
    folder = d.LOCAL / "checks"
    write(folder / "binding.json", encode(binding))
    records = []

    def full(task, i, job):
        path = folder / f"{task}-{i}-{job['seed']}.json"
        if not path.exists():
            w, c = time.monotonic(), time.process_time()
            states = {}

            def remember(step, raw, *_):
                states[str(step)] = digest(raw)

            result, _ = train(job, ROOT / "work/data", None, remember)
            value = dict(
                job=digest(job),
                curve=result["curve"],
                states=states,
                wall_s=time.monotonic() - w,
                cpu_s=time.process_time() - c,
            )
            write(path, encode({"value": value, "hash": digest(value)}))
        item = read(path)
        value = item["value"]
        check(item["hash"] == digest(value) and value["job"] == digest(job), "changed rerun")
        records.append(value)
        if len(records) % 10 == 0:
            print("reproduced", len(records), task, flush=True)
        return value

    out = {task: replay(task, frozen, full) for task in d.TASKS}
    cost = {k: math.fsum(r[k] for r in records) for k in ("cpu_s", "wall_s")}
    result = {**binding, "replay": out, "cost": cost, "trajectories": digest(records)}
    write(d.LOCAL / "replay.json", encode(result))
    print(result, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("replay", "targets"))
    with exclusive(d.LOCAL):
        if parser.parse_args().phase == "replay":
            audit()
        else:
            frozen, seal = d.run(d.LOCAL, "search", True)
            check(read(d.LOCAL / "replay.json")["search"] == seal, "missing trajectory check")
            path = d.LOCAL / "targets.json"
            matches = {task: targets(task, frozen) for task in d.TASKS}
            write(path, encode({"search": seal, "targets": matches}))
            print("verified 20 input and target fingerprints", rss(), flush=True)
