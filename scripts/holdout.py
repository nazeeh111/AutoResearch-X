"""Commit and verify all studies sharing the same held-out text, before evaluation."""

from __future__ import annotations

import argparse
import hashlib
import sys
from contextlib import ExitStack
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.audit import verify_freeze  # noqa: E402
from arx.common import atomic, check, digest, read  # noqa: E402
from arx.ledger import Ledger, chain  # noqa: E402
from arx.study import campaign_names, exclusive  # noqa: E402

E = ROOT / "evidence"
PANELS = ("bytes", "compression", "followup")
TARGET = E / "text-freeze.json"


def match_header(original, followup, plan):
    check(
        digest(original) == plan["primary"] and plan["pool_with_primary"] is False,
        "unrecognized primary study",
    )
    expected = plan["additional_panel"]
    check(
        followup["schema"] == 3
        and followup["source"] == expected["engine"]
        and followup["base"]["commit"] == expected["base"]
        and digest(followup["plan"]) == expected["plan_sha256"],
        "changed followup inputs",
    )
    for key in ("policies", "runtime", "seed", "repeats"):
        check(followup[key] == expected[key], "followup registration drift in " + key)
    for key in ("policies", "runtime", "base", "plan", "machine", "system"):
        check(original[key] == followup[key], "inputs differ between panels: " + key)
    for key in ("python", "torch", "numpy", "safetensors", "population"):
        check(original["versions"][key] == followup["versions"][key], "different library: " + key)


def documented_failure(root, original, plan):
    case = plan["primary_failure"]
    log = Ledger(root, case["campaign"], digest(original))
    check(
        log.head == case["closed_head"] and log.failed and log.rows[-1] == case["charge"],
        "unverified interruption",
    )
    check(
        log.rows[-2]["id"] == case["last_committed_job"]
        and chain(log.origin, log.rows[:-1]) == case["prefix_head"]
        and case["unresolved_stage"] == "proposing"
        and log.rows[-1]["id"] == case["unresolved_call"]
        and log.rows[-1]["cost"]["calls"] == 1
        and "agent" not in log.rows[-1],
        "unexpected recovery behavior",
    )


def followup_timeout(folder):
    case = read(E / "followup-timeout.json")
    h = read(folder / "study.json")
    name = case["campaign"]
    log = Ledger(folder, name, digest(h))
    r = log.rows[-1]
    check(
        case["study"] == digest(h)
        and name == "r000-tpe"
        and log.failed
        and chain(log.origin, log.rows[:-1]) == case["previous"]
        and log.head == case["closed"]
        and r["id"] == case["trial"] == "s013"
        and r["error_type"] == case["outcome"] == "TimeoutError",
        "unverified time limit in followup",
    )
    c = r["cost"]
    check(
        c["calls"] == case["calls"] == 1
        and c["attempts"] == 2
        and r["agent"]["tokens"] == case["tokens"] == 384
        and digest(r["agent"]) == case["ranker_output"]
        and case["stage"] == "running"
        and c["inference_s"] == case["inference_s"]
        and sum(i["cost"]["calls"] for i in log.rows) == 12
        and sum(i.get("agent", {}).get("tokens", 0) for i in log.rows) == 4608,
        "lost or duplicated ranking",
    )
    return digest(case)


def block_plan(header, freeze):
    return {
        "controller": header["source"],
        "study": digest(header),
        "freeze": digest(freeze),
        "scheduler": hashlib.sha256(
            Path(__file__).with_name("confirm_blocks.py").read_bytes()
        ).hexdigest(),
        "threads_per_trainer": 1,
        "lanes": [[0, 3], [1, 4], [2, 5]],
    }


def inspect(base, *, record=False, checked=False):
    from readout import commitment, preflight

    plan = read(E / "followup-plan.json")
    primary = read(base / "bytes/study.json")
    match_header(primary, read(base / "followup/study.json"), plan)
    documented_failure(base / "bytes", primary, plan)
    result = {
        "followup_registration": digest(plan),
        "followup_timeout": followup_timeout(base / "followup"),
        "panels": {},
    }
    for name in PANELS:
        root = base / name
        header = read(root / "study.json")
        freeze = read(root / "freeze.json")
        if not checked:
            verify_freeze(root, header, freeze)
        if record:
            check(
                not (root / "decisions.json").exists() and not (root / "blocks.json").exists(),
                "test execution already started",
            )
        for key, _, _ in campaign_names(header):
            log = Ledger(root, key, digest(header))
            seal = freeze["campaigns"][key]
            prefix = log.rows[: seal["count"]]
            check(
                chain(log.origin, prefix) == seal["head"]
                and all(r["phase"] == "search" and r.get("split", "dev") == "dev" for r in prefix),
                "inconsistent development prefix",
            )
            if record:
                check(
                    log.head == seal["head"] and log.recover("checkpoint") is None,
                    "cannot commit a partial or tested prefix",
                )
        result["panels"][name] = {
            "header": digest(header),
            "freeze": digest(freeze),
            "calibration": freeze["calibration"],
            "nominees": {
                arm: {"choice": r["candidate"], "recipe": digest(r["recipe"]), "search": r["head"]}
                for arm, r in freeze["campaigns"].items()
            },
        }
        if name == "bytes":
            result["primary_schedule"] = block_plan(header, freeze)
            if checked or (root / "blocks.json").exists():
                check(
                    read(root / "blocks.json") == result["primary_schedule"], "changed concurrency"
                )
    auxiliary = E / "readout"
    preflight(base / "bytes", auxiliary, checked=True)
    result["readout"] = commitment(auxiliary)
    if record:
        check(
            not (auxiliary / "decisions.json").exists() and not (auxiliary / "traces").exists(),
            "diagnostic already scored",
        )
        check(not TARGET.exists(), "keep the published registration intact")
        atomic(TARGET, result)
    check(read(TARGET) == result, "a shared-holdout commitment changed")
    print("Verified all three text study freezes", digest(result), flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path, nargs="?", default=E)
    parser.add_argument("--record", action="store_true", help="write the study-wide seal once")
    args = parser.parse_args()
    with ExitStack() as stack:
        if args.record:
            check(
                all((args.base / name / "freeze.json").is_file() for name in PANELS),
                "a search is still in progress",
            )
            for key in PANELS:
                stack.enter_context(exclusive(args.base / key))
        inspect(args.base, record=args.record)
