"""Locate unstable decisions in paired launches, then verify a corrected archive adapter."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

from panel import V2, checkout
from prepare import ROOT, archive

sys.path.insert(0, str(ROOT))
from arx.audit import replay  # noqa: E402
from arx.common import atomic, check, digest, read, seed_of, source_id  # noqa: E402
from arx.provenance import V2 as LEGACY  # noqa: E402

PANEL = ROOT / "evidence" / "repair"
FOLDER = ROOT / "evidence" / "reproduction"
ARM = "r001-openevolve"
# Same development prefix for all draws. Only the controller and hash seed vary.
EXERCISE = """
from arx.common import read,seed_of,source_id
from arx.policy import population
from arx.population import verify_population
from pathlib import Path
import json,sys
base=Path(sys.argv[1])
case=base/"evidence/repair"
lib=base/"work/population"
verify_population(lib)
h=read(case/"study.json")
rows=read(case/"traces/r001-openevolve.json")["rows"][:8]
seed=seed_of(h["seed"],"search",1)
print(json.dumps({"controller":source_id(),"draws":[population(rows,h["plan"],seed,lib)
                                                     for _ in range(32)]}))
"""


def experiment(target):
    check(not target.exists(), "preserve the original observations")
    archive()
    original = checkout(V2)
    result = {"campaign": ARM, "prefix": 8, "draws": {}}
    for label, here, seed in (
        ("historic", original, 0),
        ("ordered", ROOT, 0),
        ("ordered_alt", ROOT, 126),
    ):
        start = time.monotonic()
        text = subprocess.check_output(
            [sys.executable, "-B", "-c", EXERCISE, str(ROOT)],
            cwd=here,
            env={**os.environ, "PYTHONHASHSEED": str(seed), "OPENBLAS_NUM_THREADS": "1"},
            text=True,
            timeout=180,
        )
        result["draws"][label] = {
            **json.loads(text),
            "hash_seed": seed,
            "wall_s": time.monotonic() - start,
        }
    atomic(target, result)
    print(json.dumps(draw_counts(result), indent=2))


def draw_counts(data):
    rows = read(PANEL / "traces" / (ARM + ".json"))["rows"][:8]
    expected = {r["id"] for r in rows}
    check(data["prefix"] == len(rows) and data["campaign"] == ARM, "wrong archive experiment")
    result = {}
    for label, seed in (("historic", 0), ("ordered", 0), ("ordered_alt", 126)):
        item = data["draws"][label]
        controller = LEGACY if label == "historic" else source_id()
        check(item["controller"] == controller and item["hash_seed"] == seed, "wrong controller")
        check(len(item["draws"]) == 32, "incomplete draws")
        histogram = Counter()
        for parent, inspirations in item["draws"]:
            check({parent, *inspirations} <= expected, "unknown program sampled")
            histogram[" ".join([parent, *inspirations])] += 1
        result[label] = dict(histogram)
    check(
        len(result["ordered"]) == 1 and result["ordered"] == result["ordered_alt"],
        "insertion order did not stabilize the sampled prefix",
    )
    return result


def behavior(path):
    reports = replay(path)
    headers = read(path / "study.json")
    freeze = read(path / "freeze.json")
    rows = {}
    for name in ["history", *sorted(reports)]:
        data = read(path / "traces" / (name + ".json"))["rows"]
        # All fields except clocks, memory high water and derived time-dependent heads.
        rows[name] = [
            {key: v for key, v in r.items() if key not in ("cost", "peak_rss_bytes", "seal")}
            for r in data
        ]
    return headers, freeze, reports, rows


def compare(a, b):
    left, first, x, u = behavior(a)
    right, second, y, v = behavior(b)
    check(
        left == right and x.keys() == y.keys() and u["history"] == v["history"],
        "different protocol or calibration bank",
    )
    changed = {}
    for arm in sorted(x):
        diffs = []
        for aa, bb in zip(u[arm], v[arm], strict=True):
            check(aa["id"] == bb["id"], "changed job order")
            if aa != bb:
                diffs.append((aa, bb))
        if not diffs:
            continue
        aa, bb = diffs[0]
        changed[arm] = {
            "first_job": aa["id"],
            "different_jobs": len(diffs),
            "first_fields": sorted(k for k in aa.keys() | bb.keys() if aa.get(k) != bb.get(k)),
            "parents": [r.get("selection_parent") for r in (aa, bb)],
            "nominees": [f["campaigns"][arm]["recipe"] for f in (first, second)],
            "quality": [r[arm]["selected_mean"] for r in (x, y)],
        }
    return {
        "header": digest(left),
        "engine": left["source"],
        "campaigns": len(x),
        "jobs_each": sum(len(t) for t in u.values()),
        "behavior_digests": [digest(u), digest(v)],
        "changed": changed,
        "same_verdict": sum(x[k]["verdict"] == y[k]["verdict"] for k in x),
        "same_scores": sum(x[k]["settings"] == y[k]["settings"] for k in x),
        "same_nominations": sum(
            first["campaigns"][k]["recipe"] == second["campaigns"][k]["recipe"] for k in x
        ),
    }


def verify(write=False):
    old = compare(PANEL, FOLDER / "repair-repeat")
    current = compare(FOLDER / "ordered-a", FOLDER / "ordered-b")
    check(old["engine"] == LEGACY and current["engine"] == source_id(), "protocol identity")
    check(not current["changed"] and current["same_scores"] == 14, "fresh controller variance")
    originals = read(PANEL / "study.json")
    check(seed_of(originals["seed"], "search", 1) == 4081745661, "sampling seed")
    timings = {}
    for folder in ("repair-repeat", "ordered-a", "ordered-b"):
        root = FOLDER / folder
        timings[folder] = (
            sum(
                r["cost"]["wall_s"]
                for p in sorted((root / "traces").glob("*.json"))
                for r in read(p)["rows"]
            )
            + read(root / "calibration.json")["seconds"]
        )
    report = {
        "draw_histogram": draw_counts(read(FOLDER / "draws.json")),
        "original": old,
        "corrected": current,
        "additional_active_s": timings,
    }
    dest = FOLDER / "comparison.json"
    if write and not dest.exists():
        atomic(dest, report)
    check(read(dest) == report, "repeatability report differs")
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    group = p.add_mutually_exclusive_group()
    group.add_argument("--exercise", type=Path, help="draw again from the isolated prefix")
    group.add_argument(
        "--record", action="store_true", help="write comparison for reviewed launches"
    )
    args = p.parse_args()
    if args.exercise:
        experiment(args.exercise)
    else:
        print(json.dumps(verify(args.record), indent=2, sort_keys=True))
