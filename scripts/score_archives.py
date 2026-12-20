"""Check every terminal loss and decision with a separate float64 implementation."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import math
import os
import sys
import tempfile
import time
import zipfile
from pathlib import Path

if __package__:
    from . import reference_forward as model
else:
    import reference_forward as model

ROOT = Path(__file__).resolve().parents[1]
E = ROOT / "evidence"
PANELS = ("rtl", "followup", "readout", "outage", "novel", "bytes")
TOLERANCE = 3e-5


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(file):
    return json.loads(file.read_bytes())


def checksum(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def write(file, value):
    file.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=file.parent, mode="w", delete=False) as out:
        json.dump(value, out, sort_keys=True, separators=(",", ":"), allow_nan=False)
        out.write("\n")
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name, file)


def entries(panel):
    root = E / panel
    meta = read(E / "weights" / (panel + ".json"))
    jobs = {}
    if panel == "novel":
        seal = read(root / "freeze.json")
        recipes = {checksum(r): r for r in seal["candidates"].values()}
        for r in read(root / "fits.json"):
            jobs[r["job"]] = (
                r["weights"],
                r["seed"],
                "novel",
                recipes[r["recipe"]]["activation"],
                r["score"],
                r["targets"],
            )
    else:
        for path in sorted((root / "traces").glob("r*.json")):
            for r in read(path)["rows"]:
                if r["phase"] == "confirm" and "error" not in r:
                    key = path.stem + "/" + r["id"]
                    require(key not in jobs and r["start"] == 0, "unexpected assignment")
                    jobs[key] = (
                        r["checkpoint"],
                        r["seed"],
                        r["split"],
                        r["recipe"]["activation"],
                        r["score"],
                        r["details"]["targets"],
                    )
    require(
        len(jobs) == meta["jobs"]
        and {k: r[0] for k, r in jobs.items()} == meta.get("roles", meta.get("weights")),
        "roles differ from inspected checkpoints",
    )
    identity = {
        "archive": meta["archive_sha256"],
        "panel": panel,
        "jobs": checksum(jobs),
        "model": hashlib.sha256(Path(model.__file__).read_bytes()).hexdigest(),
    }
    return jobs, identity


def compare(panel, jobs, results):
    require(set(results) == set(jobs), "incomplete scoring")
    errors = {}
    for name, (_, _, _, _, expected, count) in jobs.items():
        r = results[name]
        require(r["targets"] == count and math.isfinite(r["loss"]), "score dimensions")
        errors[name] = abs(r["loss"] - expected)
    worst = max(errors, key=errors.get)
    require(
        errors[worst] <= TOLERANCE, f"independent reduction differs at {worst}: {errors[worst]}"
    )
    root = E / panel
    checks = 0
    if panel == "novel":
        seal = read(root / "freeze.json")
        index = {
            (r["recipe"], r["seed"]): results[r["job"]]["loss"] for r in read(root / "fits.json")
        }
        decisions = read(root / "summary.json")["settings"]
        baseline = checksum(seal["candidates"]["baseline"])
        for key, recipe in seal["candidates"].items():
            promoted = all(
                index[baseline, seed] - index[checksum(recipe), seed] > 0.003
                for seed in seal["seeds"]
            )
            require(promoted == decisions[key]["pass"], "changed cross-corpus decision")
            checks += int(key != "baseline")
    else:
        objective = read(root / "study.json")["plan"]["objective"]
        for arm, report in read(root / "decisions.json").items():
            if "settings" not in report:
                require(
                    report["verdict"] == "retain" and not report["target_met"],
                    "unmeasured promotion",
                )
                continue
            paired = []
            for split in ("final", "transfer"):
                rows = [
                    [
                        results[f"{arm}/{split}-{i:02d}-{role}"]["loss"]
                        for role in ("baseline", "candidate")
                    ]
                    for i in range(5)
                ]
                paired.append(rows)
            passed = all(b - c > objective["margin"] for group in paired for b, c in group)
            target = all(
                math.fsum(r[int(passed)] for r in group) / 5 <= objective["target"]
                for group in paired
            )
            require(
                passed == (report["verdict"] == "promote") and target == report["target_met"],
                "different threshold decision " + arm,
            )
            checks += 1
    return {
        "decisions": checks,
        "scored": len(jobs),
        "maximum_error": errors[worst],
        "worst": worst,
        "absolute_tolerance": TOLERANCE,
        "targets": sum(r["targets"] for r in results.values()),
    }


def measure(panel, archive, jobs, identity, *, record):
    started = time.monotonic()
    with archive.open("rb") as fp:
        require(
            hashlib.file_digest(fp, "sha256").hexdigest() == identity["archive"],
            "different model archive",
        )
    text = model.source_text(panel, ROOT / "work")
    if panel not in ("rtl", "novel"):
        import torch

        torch.set_num_threads(1)
    work = ROOT / "work"
    work.mkdir(exist_ok=True)
    dest = work / ("reference-" + panel + ".json")
    previous = (
        read(dest)
        if record and dest.exists()
        else {"identity": identity, "results": {}, "seconds": 0.0}
    )
    require(
        previous["identity"] == identity and set(previous["results"]) <= set(jobs),
        "different in-progress scoring",
    )
    results = previous["results"]
    groups = {}
    for label, r in jobs.items():
        groups.setdefault(r[0], []).append(label)
    with zipfile.ZipFile(archive) as z:
        require(
            z.namelist() == ["checkpoints/" + k + ".safetensors" for k in sorted(groups)],
            "unexpected model file",
        )
        for i, (key, batch) in enumerate(sorted(groups.items()), 1):
            if all(x in results for x in batch):
                continue
            member = z.getinfo("checkpoints/" + key + ".safetensors")
            require(
                member.file_size < 2_000_000 and member.compress_type == 0, "invalid payload size"
            )
            payload = z.read(member)
            require(hashlib.sha256(payload).hexdigest() == key, "unexpected model bytes")
            cache = {}
            for label in batch:
                _, seed, split, activation, _, _ = jobs[label]
                args = (seed, split, activation)
                if args not in cache:
                    cache[args] = model.evaluate(payload, panel, *args, text)
                results[label] = cache[args]
            if i % 10 == 0 or i == len(groups):
                if record:
                    write(
                        dest,
                        {
                            "identity": identity,
                            "results": results,
                            "seconds": previous["seconds"] + time.monotonic() - started,
                        },
                    )
                print(panel, i, "of", len(groups), "distinct states", flush=True)
    return results, previous["seconds"] + time.monotonic() - started


def check(panel, archive=None, *, record=False):
    path = E / "reference" / (panel + ".json")
    jobs, identity = entries(panel)
    if record:
        require(
            not path.exists() and archive is not None, "choose an unpublished panel and its archive"
        )
        work = ROOT / "work"
        work.mkdir(exist_ok=True)
        with (work / ("reference-" + panel + ".lock")).open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            results, elapsed = measure(panel, archive, jobs, identity, record=True)
            summary = compare(panel, jobs, results)
            write(
                path,
                {"identity": identity, "results": results, "summary": summary, "audit_s": elapsed},
            )
    existing = read(path)
    require(
        existing["identity"] == identity and 0 <= existing["audit_s"] < 1e8,
        "changed scoring identity",
    )
    require(
        existing["summary"] == compare(panel, jobs, existing["results"]), "reference summary drift"
    )
    if archive and not record:
        fresh, _ = measure(panel, archive, jobs, identity, record=False)
        compare(panel, jobs, fresh)
        require(
            all(abs(v["loss"] - existing["results"][k]["loss"]) <= 1e-7 for k, v in fresh.items()),
            "different reference run",
        )
    print(panel, existing["summary"], flush=True)
    return existing


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("panel", choices=PANELS)
    p.add_argument("--archive", type=Path)
    p.add_argument("--record", action="store_true")
    options = p.parse_args()
    try:
        check(options.panel, options.archive, record=options.record)
    except (ValueError, OSError, KeyError) as exc:
        sys.exit(str(exc))
