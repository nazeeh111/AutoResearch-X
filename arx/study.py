"""Budgeted study orchestrator. All searches must commit before any test worker starts."""

from __future__ import annotations

import fcntl
import importlib.metadata
import math
import platform
import random
import time
import zlib
from contextlib import contextmanager
from pathlib import Path

from .common import atomic, check, digest, read, seed_of, source_id
from .contract import NEURAL, POLICIES, decision, enforce, patch, snapshot
from .ledger import Ledger
from .policy import diverse, proposal, select, tune_tpe, winner
from .worker import Runtime, deadline, runtime_identity


def campaign_names(header):
    for repeat in range(header["repeats"]):
        policies = header["policies"].copy()
        random.Random(seed_of(header["seed"], repeat, "order")).shuffle(policies)
        for policy in policies:
            yield f"r{repeat:03d}-{policy}", repeat, policy


def setup(plan, repository, revision, options, seed, policies, repeats):
    check(type(repeats) is int and 1 <= repeats <= 1000, "repeat limit")
    check(type(seed) is int and 0 <= seed < 2**32, "seed limit")
    check(
        policies and len(set(policies)) == len(policies) and set(policies) <= set(POLICIES),
        "policy",
    )
    check(
        (plan["evaluator"] == "external") == bool(options.get("evaluator")),
        "supply trusted evaluator script for external only",
    )
    from .contract import ceiling

    check(
        ceiling(plan) * len(policies) * repeats <= plan["budget"]["max_usd"],
        "total study price would exceed max_usd",
    )
    versions = {"python": platform.python_version(), "zlib": zlib.ZLIB_RUNTIME_VERSION}
    if plan["evaluator"] in NEURAL and not options.get("ssh"):
        versions.update(
            {k: importlib.metadata.version(k) for k in ("torch", "numpy", "safetensors")}
        )
    if "openevolve" in policies:
        from .population import verify_population

        versions["population"] = verify_population(options.get("population"))
        versions["population_order"] = "insertion-migration-1"
    return {
        "schema": 3,
        "source": source_id(),
        "seed": seed,
        "policies": list(policies),
        "repeats": repeats,
        "plan": plan,
        "base": snapshot(plan, repository, revision),
        "runtime": runtime_identity(options),
        "versions": versions,
        "machine": platform.machine(),
        "system": platform.system(),
    }


def assignment(header, recipe, seed, units=1, split="dev", start=0):
    plan = header["plan"]
    enforce(plan, header["base"]["recipe"], recipe)
    p = plan["protocol"]
    q = p["quantum"]
    return {
        "task": plan["evaluator"],
        "recipe": recipe,
        "seed": seed,
        "start": start * q,
        "end": units * q,
        "quantum": q,
        "horizon": p["long"] * q,
        "split": split,
        **plan["hardware"],
    }


def paired_jobs(header, repeat, candidate):
    plan = header["plan"]
    n = plan["protocol"]["seeds"]
    for split in ("final", "transfer"):
        for idx in range(n):
            seed = seed_of(header["seed"], "confirm", repeat, split, idx)
            roles = [("baseline", header["base"]["recipe"]), ("candidate", candidate)]
            if (idx + repeat) % 2:
                roles.reverse()
            for role, recipe in roles:
                job = assignment(header, recipe, seed, plan["protocol"]["long"], split)
                yield f"{split}-{idx:02d}-{role}", role, job


def paired_rows(rows):
    pairs = {"final": {}, "transfer": {}}
    for row in rows:
        entry = pairs[row["split"]].setdefault(row["seed"], {"seed": row["seed"]})
        check(row["role"] not in entry, "duplicate final receipt")
        entry[row["role"]] = row["score"]
    return {k: list(v.values()) for k, v in pairs.items()}


def prior_rows(ledger):
    result = []
    for i in range(0, len(ledger.rows), 2):
        first, last = ledger.rows[i : i + 2]
        result.append({**last, "short": first["score"]})
    return result


def search_builder(header, ledger, policy, repeat, history, index, tuned, lib):
    plan, base = header["plan"], header["base"]["recipe"]
    seed = seed_of(header["seed"], "search", repeat)

    def make(infer):
        if index < 0:
            return (
                assignment(header, base, seed),
                {"action": "baseline", "hypothesis": "Reproduce the pinned recipe", "patch": ""},
                None,
            )
        offer = proposal(plan, base, ledger.rows, history, policy, seed, index, lib)
        if header["runtime"].get("agent"):
            offer["space"] = plan["scope"]["fields"]
            offer["base"] = {k: base[k] for k in offer["space"]}
            offer["objective"] = plan["objective"]
            offer["observations"] = [
                {
                    "action": r["action"],
                    "values": {k: r["recipe"][k] for k in offer["space"]},
                    "score": r["score"],
                    "end": r["end"],
                }
                for r in ledger.rows[-32:]
            ]
        if len(header["policies"]) == 1 and offer["action"] in ("replicate", "extend"):
            # A single deployment need not pay for a ranking the scheduler cannot use.
            response = {"logits": [0.0] * 8, "tokens": 0, "skipped": True}
        else:
            response = infer(offer, seed_of(seed, index, "rank"))
        meta = select(plan, base, ledger.rows, history, policy, tuned, offer, response)
        recipe = meta.pop("recipe")
        meta["patch"] = patch(plan, header["base"], recipe)
        parent = next(r for r in ledger.rows if r["id"] == meta["parent"])
        if meta["action"] == "extend":
            job = assignment(header, recipe, parent["seed"], 2, start=1)
            if plan["evaluator"] not in NEURAL:
                job["previous_score"] = parent["score"]
            return job, meta, parent["checkpoint"]
        run_seed = seed_of(seed, index, "replicate") if meta["action"] == "replicate" else seed
        return assignment(header, recipe, run_seed), meta, None

    return make


def run_history(header, root, runtime):
    plan = header["plan"]
    history = Ledger(root, "history", digest(header))
    base = header["base"]["recipe"]
    budget = plan["budget"]
    for i in range(plan["protocol"]["history"]):
        for unit in (1, 2):
            idx = i * 2 + unit - 1
            if idx < len(history.rows):
                continue
            if history.failed:
                break

            def build(_):
                recipe = base if not i else diverse(plan, base, i - 1, header["seed"])
                seed = seed_of(header["seed"], "pilot", i)
                job = assignment(header, recipe, seed, unit, start=unit - 1)
                if unit == 2 and plan["evaluator"] not in NEURAL:
                    job["previous_score"] = history.rows[-1]["score"]
                return (
                    job,
                    {"action": "calibrate"},
                    None if unit == 1 else history.rows[-1]["checkpoint"],
                )

            allowed = budget["seconds"] - budget["reserve_seconds"] - history.spent
            history.run(f"h{i:03d}-{unit}", build, runtime, allowed, plan, "calibration")
    bank = [] if history.failed else prior_rows(history)
    path = root / "calibration.json"
    if not path.exists():
        t = time.monotonic()
        available = budget["seconds"] - budget["reserve_seconds"] - history.spent
        failure = history.rows[-1]["error_type"] if history.failed else None
        tuning = None
        if not failure:
            try:
                with deadline(available):
                    if "tpe" in header["policies"]:
                        tuning = tune_tpe(plan, bank)
            except TimeoutError:
                failure = "TimeoutError"
        atomic(
            path,
            {
                "tuning": tuning,
                "seconds": time.monotonic() - t,
                "head": history.head,
                "failure": failure,
            },
        )
    cal = read(path)
    check(cal["head"] == history.head, "calibration mismatch")
    return history, bank, cal


def search(header, root, options, runtime):
    manifest = digest(header)
    plan, b = header["plan"], header["plan"]["budget"]
    history, bank, cal = run_history(header, root, runtime)
    share = (history.spent + cal["seconds"]) / header["repeats"]
    seals = {}
    for name, repeat, policy in campaign_names(header):
        runtime.close()
        ledger = Ledger(root, name, manifest)
        if cal.get("failure"):
            check(not ledger.rows, "work followed a calibration failure")
            atomic(ledger.path, {"head": ledger.head, "rows": []})
            seals[name] = {
                "head": ledger.head,
                "count": 0,
                "candidate": None,
                "recipe": header["base"]["recipe"],
                "reason": "calibration failure",
            }
            continue
        for idx in range(len(ledger.rows), b["search"] + 2):
            if ledger.failed:
                break
            allowed = b["seconds"] - b["reserve_seconds"] - share - ledger.spent
            build = search_builder(
                header,
                ledger,
                policy,
                repeat,
                bank,
                idx - 2,
                cal["tuning"],
                options.get("population"),
            )
            ledger.run(f"s{idx:03d}", build, runtime, allowed, plan, "search")
            if idx == 1 and not ledger.failed:
                a, b0 = ledger.rows[0], ledger.rows[1]
                check(
                    math.isclose(a["score"], b0["score"], abs_tol=1e-6, rel_tol=1e-6),
                    "baseline was not reproducible",
                )
        if ledger.failed:
            chosen = None
        else:
            check(len(ledger.rows) == b["search"] + 2, "incomplete search")
            check(
                math.isclose(
                    ledger.rows[0]["score"], ledger.rows[1]["score"], abs_tol=1e-6, rel_tol=1e-6
                ),
                "baseline was not reproducible",
            )
            active = bank if policy in ("arx", "memory") else []
            chosen = winner(plan, ledger.rows, active, policy)
        seals[name] = {
            "head": ledger.head,
            "count": len(ledger.rows),
            "candidate": chosen["id"] if chosen else None,
            "recipe": chosen["recipe"] if chosen else header["base"]["recipe"],
            "reason": "measurement failure" if ledger.failed else "search allocation exhausted",
        }
        print(f"search {name} {ledger.spent:.2f}s {seals[name]['candidate']}", flush=True)
    freeze = {"study": manifest, "calibration": digest(cal), "campaigns": seals}
    atomic(root / "freeze.json", freeze)
    return freeze


def decide(header, seal, rows):
    plan = header["plan"]
    if not seal["candidate"] or any("error" in x for x in rows):
        return {"verdict": "retain", "reason": "incomplete evidence", "target_met": False}
    verdict = decision(plan, paired_rows(rows[seal["count"] :]))
    return verdict


def confirm(header, root, runtime, freeze):
    from .audit import verify_freeze

    verify_freeze(root, header, freeze)
    plan = header["plan"]
    hist = Ledger(root, "history", digest(header))
    share = (hist.spent + read(root / "calibration.json")["seconds"]) / header["repeats"]
    reports = {}
    for name, repeat, policy in campaign_names(header):
        runtime.close()
        ledger = Ledger(root, name, digest(header))
        seal = freeze["campaigns"][name]
        if seal["candidate"]:
            for i, (label, role, job) in enumerate(paired_jobs(header, repeat, seal["recipe"])):
                if ledger.failed:
                    break
                idx = seal["count"] + i
                if idx < len(ledger.rows):
                    row = ledger.rows[idx]
                    check(
                        row["id"] == label
                        and row["seal"] == digest(freeze)
                        and all(row[k] == v for k, v in job.items()),
                        "wrong completed pairing",
                    )
                    continue

                def build(_):
                    return job, {"role": role, "seal": digest(freeze)}, None

                left = plan["budget"]["seconds"] - ledger.spent - share
                ledger.run(label, build, runtime, left, plan, "confirm")
        result = decide(header, seal, ledger.rows)
        reports[name] = {"head": ledger.head, **result}
        print(f"confirmation {name} {ledger.spent:.2f}s {result['verdict']}", flush=True)
    atomic(root / "decisions.json", reports)
    return reports


@contextmanager
def exclusive(root):
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".lock").open("a") as fp:
        fcntl.flock(fp, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def run(
    plan,
    repository,
    out,
    *,
    policies=("arx",),
    seed=17,
    repeats=1,
    revision="HEAD",
    options=None,
    freeze_only=False,
):
    """Run or resume a study against the exact original inputs."""
    options = options or {}
    root = Path(out)
    with exclusive(root):
        if (root / "study.json").exists() and revision == "HEAD":
            revision = read(root / "study.json")["base"]["commit"]
        header = setup(plan, repository, revision, options, seed, policies, repeats)
        from .memory import bind

        bind(root, header, options.get("prior"))
        if (root / "decisions.json").exists():
            from .audit import replay

            return replay(root)
        if (root / "freeze.json").exists():
            freeze = read(root / "freeze.json")
        else:
            runtime = Runtime("search", options)
            try:
                freeze = search(header, root, options, runtime)
            finally:
                runtime.close()
        if freeze_only:
            return freeze
        runtime = Runtime("confirm", options)
        try:
            return confirm(header, root, runtime, freeze)
        finally:
            runtime.close()
