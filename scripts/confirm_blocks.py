"""Confirm frozen blocks concurrently while retaining per-campaign job and cost limits.

The parent alone publishes decisions. It lends its exclusive study lock to
each child, which owns a disjoint set of blocks. No runner can start search
or change the original plan in this mode.
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import importlib.metadata
import json
import os
import platform
import subprocess
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(__file__).resolve()


def schedule(header, freeze, workers):
    from arx.common import check, digest

    plan = header["plan"]
    threads = plan["hardware"]["threads"]
    check(
        plan["hardware"]["device"] == "cpu"
        and plan["evaluator"] != "external"
        and not header["runtime"].get("ssh"),
        "only built-in local CPU tasks",
    )
    check(
        plan["budget"]["hourly_usd"] == plan["budget"]["proposal_usd"] == 0,
        "concurrent mode is for unbilled CPU studies",
    )
    check(
        type(workers) is int
        and 1 <= workers <= header["repeats"]
        and workers * threads <= (os.cpu_count() or 1),
        "worker count exceeds CPU or block limit",
    )
    return {
        "scheduler": hashlib.sha256(SCRIPT.read_bytes()).hexdigest(),
        "controller": header["source"],
        "study": digest(header),
        "freeze": digest(freeze),
        "threads_per_trainer": threads,
        "lanes": [list(range(i, header["repeats"], workers)) for i in range(workers)],
    }


def paired_prefix(header, freeze, study, arm, block, *, complete=False):
    from arx.audit import check_job, cost_check
    from arx.common import check, digest
    from arx.ledger import Ledger, chain
    from arx.study import paired_jobs

    log = Ledger(study, arm, digest(header))
    seal = freeze["campaigns"][arm]
    check(chain(log.origin, log.rows[: seal["count"]]) == seal["head"], "changed search")
    jobs = list(paired_jobs(header, block, seal["recipe"])) if seal["candidate"] else []
    observed = log.rows[seal["count"] :]
    check(len(observed) <= len(jobs), "unexpected final roles")
    if complete:
        check(log.failed or len(jobs) == len(observed), "missing final job")
    for i, row in enumerate(observed):
        label, role, job = jobs[i]
        check(row["phase"] == "confirm" and row["id"] == label, "test order changed")
        cost_check(row, header["plan"])
        if "error" in row:
            check(i + 1 == len(observed), "work followed a failure")
        else:
            check_job(row, job)
            check(
                row["role"] == role
                and row["cost"]["calls"] == 0
                and row["start"] == 0
                and row["seal"] == digest(freeze),
                "pair drift",
            )
    return log, jobs[len(observed) :]


def run_lane(request):
    # No caller-provided search repository goes on the import path.
    sys.path.insert(0, request["implementation"])
    from arx.common import check, digest, read, source_id
    from arx.ledger import Ledger
    from arx.study import campaign_names, decide
    from arx.worker import Runtime

    root = Path(request["study"])
    fd = request["lock"]
    check(os.path.samestat(os.fstat(fd), os.stat(root / ".lock")), "missing inherited lock")
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    header = read(root / "study.json")
    frozen = read(root / "freeze.json")
    record = read(root / "blocks.json")
    check(
        record == schedule(header, frozen, len(record["lanes"]))
        and digest(record) == request["pin"],
        "configuration changed before execution",
    )
    check(source_id() == header["source"], "required measured controller not installed")
    assigned = record["lanes"][request["lane"]]
    plan = header["plan"]
    pilot = Ledger(root, "history", digest(header))
    share = (pilot.spent + read(root / "calibration.json")["seconds"]) / header["repeats"]
    rt = Runtime("confirm", {"data": request["data"]})
    try:
        for arm, block, _ in campaign_names(header):
            if block not in assigned:
                continue
            if header["schema"] >= 2:
                rt.close()
            log, missing = paired_prefix(header, frozen, root, arm, block)
            for label, role, job in missing:
                if log.failed:
                    break

                def build(_):
                    return job, {"role": role, "seal": digest(frozen)}, None

                remaining = plan["budget"]["seconds"] - share - log.spent
                log.run(label, build, rt, remaining, plan, "confirm")
            verdict = decide(header, frozen["campaigns"][arm], log.rows)
            print(f"confirmation {arm} {log.spent:.2f}s {verdict['verdict']}", flush=True)
    finally:
        rt.close()


def selected_engine(header):
    from panel import checkout

    from arx.provenance import V1_COMMIT, V2_COMMIT, engine

    engine(header, cold=True)
    if header["schema"] == 1:
        return checkout(V1_COMMIT)
    if header["schema"] == 2:
        return checkout(V2_COMMIT)
    return ROOT


def environment(header):
    from arx.common import check
    from arx.contract import NEURAL

    expect = {"python": platform.python_version(), "zlib": zlib.ZLIB_RUNTIME_VERSION}
    if header["plan"]["evaluator"] in NEURAL:
        expect.update({k: importlib.metadata.version(k) for k in ("torch", "numpy", "safetensors")})
    check(
        header["machine"] == platform.machine()
        and header["system"] == platform.system()
        and all(header["versions"].get(k) == v for k, v in expect.items()),
        "worker environment differs",
    )


def confirm(root, data, workers, preflight=False):
    from arx.audit import replay, verify_freeze
    from arx.common import atomic, check, digest, read
    from arx.study import campaign_names, decide

    root = root.resolve()
    check((root / "freeze.json").is_file(), "a frozen study is required")
    with (root / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        header = read(root / "study.json")
        frozen = read(root / "freeze.json")
        spec = schedule(header, frozen, workers)
        stamp = root / "blocks.json"
        if stamp.exists():
            check(read(stamp) == spec, "resume with the registered worker count and script")
        if (root / "decisions.json").exists():
            replay(root)
            print("Verified completed study. No work repeated.")
            return
        environment(header)
        verify_freeze(root, header, frozen)
        implementation = selected_engine(header)
        check((root / "private").is_dir(), "resume the original study, not a portable export")
        for arm, block, _ in campaign_names(header):
            ledger, missing = paired_prefix(header, frozen, root, arm, block)
            if not stamp.exists():
                check(
                    len(ledger.rows) == frozen["campaigns"][arm]["count"],
                    "cannot change scheduling partway through confirmation",
                )
            intent = ledger.recover(missing[0][0] if missing else "done")
            if intent:
                check(stamp.exists() and missing and not ledger.failed, "unexpected pending job")
                job = missing[0]
                if "job" in intent:
                    check(
                        intent["job"] == job[2]
                        and intent["info"] == {"role": job[1], "seal": digest(frozen)},
                        "unexpected pending assignment",
                    )
        if preflight:
            print(json.dumps(spec, sort_keys=True))
            return
        if not stamp.exists():
            atomic(stamp, spec)
        print("Confirmed block allocation", json.dumps(spec["lanes"]), flush=True)
        children = []
        try:
            for index in range(workers):
                params = {
                    "study": str(root),
                    "data": str(data.resolve()),
                    "implementation": str(implementation),
                    "pin": digest(spec),
                    "lane": index,
                    "lock": lock.fileno(),
                }
                child = subprocess.Popen(
                    [sys.executable, "-I", "-B", "-u", str(SCRIPT), "--lane"],
                    cwd=implementation,
                    stdin=subprocess.PIPE,
                    pass_fds=(lock.fileno(),),
                )
                children.append(child)
                child.stdin.write(json.dumps(params).encode())
                child.stdin.close()
            codes = [c.wait() for c in children]
            check(
                not any(codes),
                "one or more confirmation processes stopped. Resume the same command",
            )
        finally:
            for c in children:
                if c.poll() is None:
                    c.terminate()
            for c in children:
                c.wait()
        check(
            header == read(root / "study.json")
            and frozen == read(root / "freeze.json")
            and read(stamp) == spec,
            "study changed during confirmation",
        )
        results = {}
        for arm, block, _ in campaign_names(header):
            log, _ = paired_prefix(header, frozen, root, arm, block, complete=True)
            outcome = decide(header, frozen["campaigns"][arm], log.rows)
            results[arm] = {"head": log.head, **outcome}
        atomic(root / "decisions.json", results)
        check(replay(root) == results, "confirmation readback mismatch")
        print("Replayed", len(results), "campaigns", flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--lane"]:
        run_lane(json.load(sys.stdin))
    else:
        sys.path.insert(0, str(ROOT))
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("study", type=Path)
        parser.add_argument("--workers", type=int, required=True)
        parser.add_argument("--data", type=Path, default=ROOT / "work/data")
        parser.add_argument("--preflight", action="store_true")
        args = parser.parse_args()
        try:
            confirm(args.study, args.data, args.workers, args.preflight)
        except (OSError, ValueError, KeyError) as e:
            raise SystemExit(str(e)) from e
