"""Replay a released algorithm patch over the same 300 streams in a disposable checkout."""

from __future__ import annotations

import argparse
import json
import runpy
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.common import atomic, check, digest, read  # noqa: E402
from arx.contract import patch  # noqa: E402
from arx.ledger import Ledger  # noqa: E402

PANEL = ROOT / "evidence/packing"
NAME = "r002-schedule"
ORIGINAL = "ae86d15aac90d96189162e02455f819de1db7505af0a2e42263dc2bf1b2d6527"
PATCHED = "5337b4e13c3ce4bca5ccbe0e0ad2cb23d326529262cb68e8eda94e6076d254bd"
EVALUATOR = "92f00cf7eb56d438c115f28f91b001d38e6ce972b796e5f9837661667272501d"


def reference(items, use_count):
    capacities, occupancy, assignments = [], [], []
    for size in items:
        feasible = (j for j, cap in enumerate(capacities) if cap >= size)
        target = min(
            feasible,
            key=lambda i: capacities[i] - (occupancy[i] if use_count else 0),
            default=len(capacities),
        )
        if target == len(capacities):
            capacities.append(100)
            occupancy.append(0)
        capacities[target] -= size
        occupancy[target] += 1
        assignments.append(target)
    return assignments


def reconstruct(directory):
    header = read(PANEL / "study.json")
    freeze = read(PANEL / "freeze.json")
    seal = freeze["campaigns"][NAME]
    outcome = read(PANEL / "decisions.json")[NAME]
    check(outcome["verdict"] == "promote", "missing packing promotion")
    ledger = Ledger(PANEL, NAME, digest(header))
    check(ledger.head == outcome["head"] and digest(header) == freeze["study"], "changed study")
    path = Path("examples/packing/program.py")
    old = (ROOT / path).read_bytes()
    evaluator = ROOT / "examples/packing/evaluate.py"
    check(digest(old) == ORIGINAL == header["base"]["sha256"], "unreviewed implementation")
    check(digest(evaluator.read_bytes()) == EVALUATOR, "unreviewed checker")
    program = directory / path
    program.parent.mkdir(parents=True)
    program.write_bytes(old)
    original = runpy.run_path(str(program))["pack"]
    judge = runpy.run_path(str(evaluator))
    delta = (PANEL / "patches" / (NAME + ".patch")).read_bytes()
    check(
        patch(header["plan"], header["base"], seal["recipe"]).encode() == delta
        and header["plan"]["scope"]["file"] == path.as_posix(),
        "unexpected patch",
    )
    subprocess.run(["git", "init", "-q"], cwd=directory, check=True)
    subprocess.run(["git", "apply", "-"], input=delta, cwd=directory, check=True)
    # This case study runs one fixed, reviewed file. Never execute an arbitrary candidate.
    check(digest(program.read_bytes()) == PATCHED, "unexpected deployment file")
    candidate = runpy.run_path(str(program))["pack"]
    results = {}
    traces = []
    tests = ledger.rows[seal["count"] :]
    for split in ("final", "transfer"):
        totals = Counter()
        for j in range(5):
            labels = [
                next(t for t in tests if t["id"] == f"{split}-{j:02d}-{role}")
                for role in ("baseline", "candidate")
            ]
            base, edit = labels
            check(
                base["seed"] == edit["seed"]
                and all(
                    r["start"] == 0 and r["end"] == 30 and r["seal"] == digest(freeze)
                    for r in labels
                ),
                "bad pairing",
            )
            trial = Counter()
            for i in range(30):
                items = judge["stream"](base["seed"], split, i)
                a, b = original(items), candidate(items)
                check(a == judge["place"](base["recipe"], items), "baseline assignments disagree")
                check(b == judge["place"](edit["recipe"], items), "deployed assignments disagree")
                check(b == reference(items, True), "simplified expression disagrees")
                best = reference(items, False)
                traces.append([items, a, b, best])
                trial["streams"] += 1
                trial["items"] += len(items)
                trial["baseline"] += judge["excess"](items, a)
                trial["candidate"] += judge["excess"](items, b)
                trial["best_fit"] += judge["excess"](items, best)
                trial["changes_from_best_fit"] += int(b != best)
                trial["baseline_bins"] += len(set(a))
                trial["candidate_bins"] += len(set(b))
            for job in labels:
                check(trial[job["role"]] / 30 == job["score"], "stored metric differs")
            totals.update(trial)
        results[split] = dict(totals)
    return {
        "campaign": NAME,
        "study": digest(header),
        "patch": digest(delta),
        "program": PATCHED,
        "assignments": digest(traces),
        "settings": results,
    }


def check_deployment(verify=True):
    destination = ROOT / "evidence/analysis/packing-deployment.json"
    with tempfile.TemporaryDirectory(prefix="arx-pack-") as folder:
        result = reconstruct(Path(folder))
    if verify or destination.exists():
        check(read(destination) == result, "packing deployment record changed")
    else:
        atomic(destination, result)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--verify", action="store_true")
    check_deployment(p.parse_args().verify)
