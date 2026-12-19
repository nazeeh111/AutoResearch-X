"""Operator-owned interpreter and independent packing checks. No project imports."""

import json
import random
import sys

LEAVES = ("zero", "index", "free", "gap", "size", "count", "exact", "small")


def combine(op, x, y):
    if op == "add":
        return x + y
    if op == "sub":
        return x - y
    if op == "mul":
        return x * y
    if op == "min":
        return min(x, y)
    if op == "max":
        return max(x, y)
    raise ValueError("unknown operation")


def place(program, items):
    a, b, c, d = (LEAVES.index(program[key]) for key in "ABCD")
    load, occupancy, choices = [], [], []
    for size in items:
        best, where = None, len(load)
        for index, used in enumerate(load):
            gap = 100 - used - size
            if gap < 0:
                continue
            x = (
                0,
                index,
                100 - used,
                gap,
                size,
                occupancy[index],
                int(not gap),
                int(1 <= gap <= 9),
            )
            left = combine(program["LEFT"], x[a], x[b])
            right = combine(program["RIGHT"], x[c], x[d])
            value = combine(program["ROOT"], left, right)
            if best is None or value > best:
                best, where = value, index
        if where == len(load):
            load.append(0)
            occupancy.append(0)
        load[where] += size
        occupancy[where] += 1
        choices.append(where)
    return choices


def excess(items, choices):
    """Check the proposed assignment before scoring. No infeasible packings get credit."""
    bins = {}
    for size, bucket in zip(items, choices, strict=True):
        if type(size) is not int or not 1 <= size <= 100:
            raise ValueError("bad size")
        if type(bucket) is not int or not 0 <= bucket <= len(bins):
            raise ValueError("invalid bin")
        bins[bucket] = bins.get(bucket, 0) + size
        if bins[bucket] > 100:
            raise ValueError("over capacity")
    return len(bins) - (sum(items) + 99) // 100


def stream(seed, split, index):
    rng = random.Random(f"packing/{seed}/{split}/{index}")
    if split == "transfer":
        return [rng.choice((9, 18, 24, 31, 43, 56, 64)) for _ in range(60)]
    if split in ("dev", "final"):
        return [rng.randint(8, 65) for _ in range(40)]
    raise ValueError("unexpected split")


def measure(job):
    total = round(job.get("previous_score", 0) * job["start"])
    for index in range(job["start"], job["end"]):
        items = stream(job["seed"], job["split"], index)
        total += excess(items, place(job["recipe"], items))
    return total / job["end"]


if __name__ == "__main__":
    for line in sys.stdin:
        print(json.dumps({"score": measure(json.loads(line))}), flush=True)
