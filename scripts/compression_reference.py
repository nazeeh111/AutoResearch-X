"""Audit the compression panel against two ordinary zlib settings after the primary test."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.audit import replay  # noqa: E402
from arx.common import atomic, check, digest, number, read  # noqa: E402
from arx.tasks import corpus  # noqa: E402
from arx.worker import deadline  # noqa: E402

PANEL = ROOT / "evidence/compression"
TARGET = ROOT / "evidence/analysis/compression-reference.json"
REFERENCES = ("default", "level9")


def blocks(raw, split, seed):
    size = 512 if split == "transfer" else 4096
    payload = json.dumps([seed, split], separators=(",", ":")).encode()
    rng = random.Random(int.from_bytes(hashlib.sha256(payload).digest()[:4], "big"))
    result = []
    for _ in range(96):
        offset = rng.randint(0, len(raw) - size)
        result.append(raw[offset : offset + size])
    return result


def byte_count(chunks, recipe):
    count = 0
    for block in chunks:
        if recipe == "default":
            result = zlib.compress(block)
        elif recipe == "level9":
            result = zlib.compress(block, 9)
        else:
            z = zlib.compressobj(
                recipe["level"],
                wbits=recipe["window"],
                memLevel=recipe["memory"],
                strategy=recipe["strategy"],
            )
            result = z.compress(block) + z.flush()
        check(zlib.decompress(result) == block, "round-trip mismatch")
        count += len(result)
    return count


def measure(data, header, rows):
    check(zlib.ZLIB_RUNTIME_VERSION == header["versions"]["zlib"], "use the measured zlib runtime")
    raw = {s: corpus(data, s) for s in ("final", "transfer")}
    controls = {}
    verified = {}
    for arm, scores in sorted(rows.items()):
        verified[arm] = {}
        for r in scores:
            source = r["split"]
            parts = blocks(raw[source], source, r["seed"])
            key = source + "/" + str(r["seed"])
            if key not in controls:
                controls[key] = {name: byte_count(parts, name) for name in REFERENCES}
            verified[arm][r["id"]] = byte_count(parts, r["recipe"])
    return {"references": controls, "repeated_output_bytes": verified}


def summarize(header, rows, outcomes, values):
    cutoff = header["plan"]["objective"]["margin"]
    target = header["plan"]["objective"]["target"]
    result = {}
    index = {}
    for arm, scores in sorted(rows.items()):
        seen = values["repeated_output_bytes"][arm]
        check(len(scores) == len(seen) == 20, "expected all measured roles")
        for r in scores:
            sample = r["details"]
            key = r["split"] + "/" + str(r["seed"])
            size = 96 * (512 if r["split"] == "transfer" else 4096)
            check(
                sample["bytes_in"] == size
                and r["end"] == 96
                and r["start"] == 0
                and sample["bytes_out"] == seen[r["id"]]
                and r["score"] == seen[r["id"]] / size,
                "different compression measurement",
            )
            index[key] = (r["split"], size)
    check(len(index) == len(values["references"]) == 30, "expected 30 shared streams")
    for method in REFERENCES:
        fractions = {}
        for key, (_, size) in index.items():
            count = values["references"][key][method]
            check(type(count) is int and 0 < count < 2 * size, "invalid reference size")
            fractions[key] = count / size
        means = {
            split: math.fsum(fractions[k] for k, (s, _) in index.items() if s == split) / 15
            for split in ("final", "transfer")
        }
        comparison = {}
        for arm, scores in sorted(rows.items()):
            promoted = outcomes[arm]["verdict"] == "promote"
            role = "candidate" if promoted else "baseline"
            gains = [
                fractions[r["split"] + "/" + str(r["seed"])] - r["score"]
                for r in scores
                if r["role"] == role
            ]
            check(len(gains) == 10, "number of paired seeds")
            comparison[arm] = {
                "promoted": promoted,
                "better_mean": math.fsum(gains) > 0,
                "mean_gain": math.fsum(gains) / 10,
                "minimum_gain": min(gains),
                "clears_margin": min(gains) > cutoff,
            }
        q = [r for r in comparison.values() if r["promoted"]]
        result[method] = {
            "mean_fraction": means,
            "promoted": len(q),
            "beats_reference_on_average": sum(r["better_mean"] for r in q),
            "beats_reference_every_pair": sum(r["clears_margin"] for r in q),
            "pooled_means_reach_target": max(means.values()) <= target,
            "comparisons": comparison,
        }
    return result


def audit(*, data=None, verify=True, checked=False):
    if not verify:
        check(data is not None and not TARGET.exists(), "expected data and an unused target")
    header = read(PANEL / "study.json")
    expected = read(PANEL / "decisions.json") if checked else replay(PANEL)
    roles = {
        arm: [
            r for r in read(PANEL / "traces" / (arm + ".json"))["rows"] if r["phase"] == "confirm"
        ]
        for arm in expected
    }
    if data is not None:
        start = time.monotonic()
        with deadline(600):
            counts = measure(data, header, roles)
        elapsed = time.monotonic() - start
    if verify:
        old = read(TARGET)
        if data is not None:
            check(counts == old["counts"], "different reference readings")
        counts = old["counts"]
        elapsed = old["audit_s"]
    check(number(elapsed, 0, 600), "audit time")
    result = {
        "study": digest(header),
        "zlib": header["versions"]["zlib"],
        "audit_s": elapsed,
        "units": "Compressed bytes per input byte, lower is better",
        "scope": "Additional descriptive comparisons. No change to a nomination or a decision.",
        "jobs": sum(len(s) for s in roles.values()),
        "counts": counts,
        "summary": summarize(header, roles, expected, counts),
    }
    if not verify:
        atomic(TARGET, result)
    check(read(TARGET) == result, "different zlib diagnostic")
    print("Verified", result["jobs"], "compression records in the diagnostic")
    for k, v in result["summary"].items():
        print(
            k,
            v["mean_fraction"],
            "promotions exceeding reference on all pairs",
            v["beats_reference_every_pair"],
        )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, help="also remeasure from the protected text")
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    audit(data=args.data, verify=not args.record)
