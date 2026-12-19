"""Build an external plan and exercise its contract before a longer search."""

from __future__ import annotations

import math
import time

from .common import check, decode, digest, number
from .contract import NEURAL, snapshot
from .study import assignment, setup
from .worker import Runtime, deadline


def create_plan(
    repository,
    file,
    fields,
    *,
    name,
    metric,
    direction,
    target,
    margin=0.0,
    device="cpu",
    threads=1,
    quantum=4,
    long=6,
    seeds=5,
    history=8,
    search=12,
    seconds=600,
    reserve_seconds=None,
    hourly_usd=0.0,
    proposal_usd=0.0,
    max_usd=0.0,
):
    """Build and validate a JSON-serializable plan against the current Git HEAD."""
    plan = {
        "name": name,
        "evaluator": "external",
        "scope": {"file": str(file), "fields": fields},
        "objective": {"metric": metric, "direction": direction, "target": target, "margin": margin},
        "hardware": {"device": device, "threads": threads},
        "protocol": {"quantum": quantum, "long": long, "seeds": seeds, "history": history},
        "budget": {
            "search": search,
            "seconds": seconds,
            "reserve_seconds": seconds * 0.6 if reserve_seconds is None else reserve_seconds,
            "hourly_usd": hourly_usd,
            "proposal_usd": proposal_usd,
            "max_usd": max_usd,
        },
    }
    snapshot(plan, repository)
    return plan


def from_flags(args):
    options = vars(args).copy()
    for key in ("command", "out", "repo", "file", "field"):
        options.pop(key)
    fields = {}
    for flag in args.field:
        name, sep, value = flag.partition("=")
        check(sep and name and name not in fields, "use one --field 'NAME=[...]' per name")
        fields[name] = decode(value)
    return create_plan(args.repo, args.file, fields, **options)


def probe(plan, repository=".", *, options=None, seed=17, timeout=120):
    """Compare two cold starts, a continuation and a full run on development data."""
    check(number(timeout, 0.001, 604800), "invalid probe time limit")
    opts = {"fresh_worker": True, **(options or {})}
    check(set(opts) <= {"data", "ssh", "evaluator", "fresh_worker"}, "probe options")
    opts["fresh_worker"] = True
    header = setup(plan, repository, "HEAD", opts, seed, ["arx"], 1)
    b = plan["budget"]
    cap = min(timeout, b["seconds"] - b["reserve_seconds"])
    check(cap * b["hourly_usd"] / 3600 <= b["max_usd"], "probe price ceiling")
    rt = Runtime("search", opts)
    start = time.monotonic()
    receipts = []

    def one(units, previous=None):
        job = assignment(header, header["base"]["recipe"], seed, units, start=int(bool(previous)))
        if previous and plan["evaluator"] not in NEURAL:
            job["previous_score"] = previous[0]
        tic = time.monotonic()
        remaining = cap - (tic - start)
        with deadline(remaining):
            result, state, _ = rt.execute(
                job, previous[1] if previous else None, remaining, lambda *_: None
            )
        receipts.append(
            {
                "split": job["split"],
                "from": job["start"],
                "to": job["end"],
                "score": result["score"],
                "wall_s": time.monotonic() - tic,
                "checkpoint": digest(state) if state else None,
            }
        )
        return result["score"], state

    try:
        left, right = one(1), one(1)
        check(
            math.isclose(left[0], right[0], rel_tol=1e-6, abs_tol=1e-6),
            "baseline changes between clean workers",
        )
        extended, full = one(2, left), one(2)
        check(
            math.isclose(extended[0], full[0], rel_tol=1e-6, abs_tol=1e-6),
            "continuation disagrees with a full run. Check previous_score and interval bounds",
        )
        if extended[1] is not None and plan["hardware"]["device"] == "cpu":
            check(extended[1] == full[1], "continuation changed CPU weights or optimizer")
    finally:
        rt.close()
    wall = time.monotonic() - start
    return {
        "commit": header["base"]["commit"],
        "input_sha256": header["base"]["sha256"],
        "runtime": header["runtime"],
        "seed": seed,
        "checks": receipts,
        "worker_limit_s": cap,
        "wall_s": wall,
        "usd": wall * b["hourly_usd"] / 3600,
        "units": sum(x["to"] - x["from"] for x in receipts),
    }


def calibrate(plan, repository, out, *, seed=17, options=None):
    """Create or resume only the reusable pilot bank, without access to final data."""
    from pathlib import Path

    from .common import read
    from .diagnostics import advise
    from .memory import bind
    from .study import exclusive, run_history

    opts = options or {}
    check(set(opts) <= {"data", "ssh", "evaluator", "fresh_worker"}, "pilot options")
    check(plan["protocol"]["history"] > 0, "request at least one pilot recipe")
    root = Path(out)
    with exclusive(root):
        metadata = root / "study.json"
        revision = read(metadata)["base"]["commit"] if metadata.exists() else "HEAD"
        header = setup(plan, repository, revision, opts, seed, ["arx"], 1)
        check(
            not (root / "freeze.json").exists() and not list((root / "traces").glob("r*.json")),
            "a search already exists here",
        )
        bind(root, header)
        check("reuse" not in header, "use the original study for calibration")
        runtime = Runtime("search", opts)
        try:
            history, _, receipt = run_history(header, root, runtime)
        finally:
            runtime.close()
        check(not receipt["failure"], "pilot failed: " + str(receipt["failure"]))
        return {
            "commit": header["base"]["commit"],
            "study": digest(header),
            "jobs": len(history.rows),
            "active_s": history.spent + receipt["seconds"],
            "usd": sum(r["cost"]["usd"] for r in history.rows)
            + receipt["seconds"] * plan["budget"]["hourly_usd"] / 3600,
            "screen": advise(root),
        }
