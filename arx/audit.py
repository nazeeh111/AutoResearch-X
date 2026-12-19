"""Offline reconstruction. This module does not import torch or launch candidate code."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path

from .common import check, decode, digest, encode, number, read, seed_of
from .contract import NEURAL, enforce, gain, patch, validate
from .ledger import Ledger, chain
from .policy import select, winner
from .study import assignment, campaign_names, decide, paired_jobs, prior_rows


def same(a, b, label):
    check(encode(a) == encode(b), "replay mismatch in " + label)


def cost_check(row, plan):
    c = row["cost"]
    check(all(number(v, 0) for v in c.values()), "invalid resource reading")
    b = plan["budget"]
    expected = c["wall_s"] * b["hourly_usd"] / 3600 + c["calls"] * b["proposal_usd"]
    check(math.isclose(expected, c["usd"], abs_tol=1e-10), "cost drift")
    check(c["calls"] in (0, 1) and c["attempts"] >= 1, "invalid attempts")
    if "error" not in row:
        check(number(row["score"]), "invalid score")
        check(
            row["curve"]
            and row["curve"][-1][0] == row["end"]
            and all(number(y) for x, y in row["curve"]),
            "missing learning curve",
        )
        if plan["evaluator"] in NEURAL:
            check(len(row["checkpoint"]) == 64, "lost checkpoint digest")
            check(abs(row["score"] - row["details"]["trainer_bpb"]) < 2e-5, "scorers disagree")
            if row["split"] == "dev":
                check(abs(row["score"] - row["curve"][-1][1]) < 2e-5, "dev curve disagreement")


def check_job(row, job):
    for key, value in job.items():
        same(row[key], value, "job " + key)


def verify_search(header, rows, repeat, policy, bank, tuning, seal):
    plan, base = header["plan"], header["base"]
    seed = seed_of(header["seed"], "search", repeat)
    active = bank if policy in ("memory", "arx") else []
    check(0 < len(rows) <= plan["budget"]["search"] + 2, "search count")
    for idx, row in enumerate(rows):
        check(row["id"] == f"s{idx:03d}" and row["phase"] == "search", "search order")
        cost_check(row, plan)
        if "error" in row:
            check(idx == len(rows) - 1 and seal["candidate"] is None, "promoting a failed search")
            return
        enforce(plan, base["recipe"], row["recipe"])
        same(row["patch"], patch(plan, base, row["recipe"]), "patch")
        check(row["cost"]["calls"] == int(idx >= 2), "model billing")
        if idx < 2:
            check_job(row, assignment(header, base["recipe"], seed))
            check(row["action"] == "baseline", "first reproduce the baseline")
            continue
        # Re-evaluate the recorded slate from its logits and earlier evidence alone.
        parent = next((r for r in rows[:idx] if r["id"] == row["parent"]), None)
        check(parent is not None, "future parent")
        for r in row["slate"]:
            enforce(plan, base["recipe"], r)
        check(len(row["slate"]) == len(row["agent"]["logits"]) == 8, "proposal arity")
        if "ranker" in header["runtime"]:
            check(row["agent"]["tokens"] == 384, "unmatched token spend")
        offer = {
            "action": row["action"],
            "choices": row["slate"],
            "parent": row["parent"],
            "inspirations": row["inspirations"],
            "stopped": row.get("stopped", []),
        }
        if policy != "openevolve" and "stopped" in row:
            from .policy import proposal

            planned = proposal(plan, base["recipe"], rows[:idx], bank, policy, seed, idx - 2)
            for key in ("choices", "stopped"):
                same(offer[key], planned[key], "scheduler " + key)
            if row["action"] != "replicate":
                same(offer["action"], planned["action"], "action")
                same(offer["parent"], planned["parent"], "parent")
        selected = select(
            plan, base["recipe"], rows[:idx], bank, policy, tuning, offer, row["agent"]
        )
        for k in ("recipe", "prior", "retrieved", "preferred", "action"):
            same(row[k], selected[k], "proposal " + k)
        is_extension = row["action"] == "extend"
        run_seed = seed_of(seed, idx - 2, "replicate") if row["action"] == "replicate" else seed
        if is_extension:
            run_seed = parent["seed"]
        check_job(
            row,
            assignment(
                header, row["recipe"], run_seed, 1 + int(is_extension), start=int(is_extension)
            ),
        )
    check(len(rows) == plan["budget"]["search"] + 2, "incomplete study")
    check(
        math.isclose(rows[0]["score"], rows[1]["score"], abs_tol=1e-6, rel_tol=1e-6),
        "unreproduced baseline",
    )
    nominated = winner(plan, rows, active, policy)
    same(seal["candidate"], nominated["id"], "nomination")
    same(seal["recipe"], nominated["recipe"], "frozen recipe")


def verify_freeze(root, header, freeze):
    base, plan = header["base"], header["plan"]
    validate(plan, base["recipe"])
    raw = base["raw"].encode()
    obj = b"blob " + str(len(raw)).encode() + b"\0" + raw
    oid = hashlib.new("sha1" if len(base["blob"]) == 40 else "sha256", obj).hexdigest()
    check(oid == base["blob"] and digest(raw) == base["sha256"], "base blob drift")
    same(decode(raw), base["recipe"], "baseline")
    check(digest(header) == freeze["study"], "study drift")
    cal = read(root / "calibration.json")
    history = Ledger(root, "history", digest(header))
    check(
        digest(cal) == freeze["calibration"] and cal["head"] == history.head, "changed prior data"
    )
    check(len(history.rows) == plan["protocol"]["history"] * 2, "incomplete prior bank")
    for i, row in enumerate(history.rows):
        cost_check(row, plan)
        check(
            row["phase"] == "calibration"
            and row["split"] == "dev"
            and row["id"] == f"h{i // 2:03d}-{i % 2 + 1}"
            and "error" not in row,
            "history contamination",
        )
        check_job(
            row,
            assignment(
                header,
                row["recipe"],
                seed_of(header["seed"], "pilot", i // 2),
                i % 2 + 1,
                start=i % 2,
            ),
        )
        if i % 2:
            same(row["recipe"], history.rows[i - 1]["recipe"], "history continuation")
    bank = prior_rows(history)
    names = list(campaign_names(header))
    check({n for n, _, _ in names} == set(freeze["campaigns"]), "missing arm")
    for name, repeat, policy in names:
        ledger = Ledger(root, name, digest(header))
        seal = freeze["campaigns"][name]
        rows = ledger.rows[: seal["count"]]
        check(chain(ledger.origin, rows) == seal["head"], "modified frozen search")
        verify_search(header, rows, repeat, policy, bank, cal["tuning"], seal)


def replay(root, name=None):
    root = Path(root)
    header = read(root / "study.json")
    freeze = read(root / "freeze.json")
    verify_freeze(root, header, freeze)
    reports = read(root / "decisions.json")
    check(set(reports) == set(freeze["campaigns"]), "missing campaign verdict")
    check(name is None or name in reports, "unknown campaign")
    b = header["plan"]["budget"]
    history = Ledger(root, "history", digest(header))
    share = (history.spent + read(root / "calibration.json")["seconds"]) / header["repeats"]
    verified = {}
    for campaign, repeat, policy in campaign_names(header):
        if name and campaign != name:
            continue
        ledger = Ledger(root, campaign, digest(header))
        seal = freeze["campaigns"][campaign]
        post = ledger.rows[seal["count"] :]
        jobs = list(paired_jobs(header, repeat, seal["recipe"])) if seal["candidate"] else []
        check(
            len(post) <= len(jobs) and (ledger.failed or len(post) == len(jobs)),
            "missing confirmation",
        )
        for index, (row, (label, role, job)) in enumerate(zip(post, jobs)):
            check(row["phase"] == "confirm" and row["id"] == label, "test ordering")
            cost_check(row, header["plan"])
            if "error" in row:
                check(index == len(post) - 1, "continued after failure")
                continue
            check(row["seal"] == digest(freeze) and row["role"] == role, "test before freeze")
            check_job(row, job)
            check(
                row["cost"]["calls"] == 0 and row["start"] == 0,
                "confirmation reused a checkpoint or agent",
            )
        if not ledger.failed:
            check(
                ledger.spent + share <= b["seconds"]
                and sum(r["cost"]["wall_s"] for r in ledger.rows[: seal["count"]]) + share
                <= b["seconds"] - b["reserve_seconds"],
                "time reserve exceeded",
            )
            check(
                sum(r["cost"]["usd"] for r in ledger.rows) + share * b["hourly_usd"] / 3600
                <= b["max_usd"] + 1e-9,
                "price limit exceeded",
            )
        verdict = decide(header, seal, ledger.rows)
        same(reports[campaign], {"head": ledger.head, **verdict}, "verdict")
        if "settings" in verdict:
            # Independent paired comparison without using the aggregation routine.
            by_id = {r["id"]: r for r in post}
            wins = [
                gain(
                    header["plan"],
                    by_id[r["id"].replace("candidate", "baseline")]["score"],
                    r["score"],
                )
                > header["plan"]["objective"]["margin"]
                for r in post
                if r["role"] == "candidate"
            ]
            check(all(wins) == (verdict["verdict"] == "promote"), "independent sign check")
        verified[campaign] = {"head": ledger.head, **verdict}
    return verified


def trace(root, name):
    root = Path(root)
    report = replay(root, name)[name]
    header = read(root / "study.json")
    freeze = read(root / "freeze.json")
    seal = freeze["campaigns"][name]
    log = Ledger(root, name, digest(header))
    row = next((r for r in log.rows if r["id"] == seal["candidate"]), {})
    return {
        "campaign": name,
        "decision": report,
        "input_commit": header["base"]["commit"],
        "freeze_sha256": digest(freeze),
        "candidate": seal["candidate"],
        "search_steps": row.get("end"),
        "hypothesis": row.get("hypothesis"),
        "patch": row.get("patch"),
        "confirmation": [
            {k: r.get(k) for k in ("id", "seed", "start", "end", "score", "checkpoint", "error")}
            for r in log.rows[seal["count"] :]
        ],
    }
