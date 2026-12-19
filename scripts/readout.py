"""Isolate retrieval at final selection. Preserve every observed search job."""

from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx import ablate  # noqa: E402
from arx.audit import check_job, cost_check, verify_freeze  # noqa: E402
from arx.common import atomic, check, digest, number, read, source_id  # noqa: E402
from arx.ledger import Ledger, chain  # noqa: E402
from arx.metrics import spend  # noqa: E402
from arx.policy import winner  # noqa: E402
from arx.provenance import engine  # noqa: E402
from arx.study import decide, exclusive, paired_jobs, prior_rows  # noqa: E402
from arx.worker import Runtime  # noqa: E402

E = ROOT / "evidence"
PRIMARY = "10dbdaf4fe6092e686515f949f461166115ecd486dddc01b1cd4038b0e384241"
ORIGINAL = "a96774cb418f7c387eb727b4b0257fa6fe9b1a223e018fa4e475ef8fa076bc31"


def nominations(source, *, before=False, checked=False):
    header = read(source / "study.json")
    original = read(source / "freeze.json")
    check(
        digest(header) == PRIMARY and digest(original) == ORIGINAL, "use the registered byte search"
    )
    if not checked:
        verify_freeze(source, header, original)
    bank_log = Ledger(source, "history", PRIMARY)
    bank = prior_rows(bank_log)
    share = (bank_log.spent + read(source / "calibration.json")["seconds"]) / header["repeats"]
    if before:
        check(not (source / "decisions.json").exists(), "test already complete")
        check(not (source / "blocks.json").exists(), "workers already allocated")
        for key, seal in original["campaigns"].items():
            log = Ledger(source, key, PRIMARY)
            check(
                log.head == seal["head"] and log.recover("check") is None,
                "not a clean search boundary",
            )
    arms, selection_s = {}, {}
    for block in range(header["repeats"]):
        label = f"r{block:03d}-fixed"
        seal = original["campaigns"][label]
        log = Ledger(source, label, PRIMARY)
        prefix = log.rows[: seal["count"]]
        check(chain(log.origin, prefix) == seal["head"] and seal["candidate"], "incomplete control")
        started = time.monotonic()
        alt = winner(header["plan"], prefix, bank, "memory")
        selection_s[label] = time.monotonic() - started
        arms[label] = {
            "block": block,
            "search": seal["head"],
            "observed": seal["candidate"],
            "candidate": alt["id"],
            "recipe": alt["recipe"],
            "changed": digest(alt["recipe"]) != digest(seal["recipe"]),
            "prior_s": share,
            "search_cost": spend(prefix),
        }
    return {
        "experiment": "readout",
        "study": PRIMARY,
        "primary_freeze": ORIGINAL,
        "controller": source_id(),
        "campaigns": arms,
        "script": digest(Path(__file__).read_bytes()),
    }, selection_s


def lock(source, out):
    """One-time commitment. Refuse to write after the first dispatch of a final role."""
    with exclusive(source), exclusive(out):
        check({p.name for p in out.iterdir()} == {".lock"}, "use an empty output")
        t = time.monotonic()
        choices = ablate(source, details=True)
        elapsed = time.monotonic() - t
        seal, selection_s = nominations(source, before=True, checked=True)
        for name, a in seal["campaigns"].items():
            check(
                choices["controls"]["fixed"]["reranked_only"][name]["reranked"] == a["candidate"],
                "different candidate in one-step diagnostic",
            )
        atomic(out / "study.json", read(source / "study.json"))
        atomic(out / "choices.json", choices)
        atomic(out / "timing.json", {"ablation_s": elapsed, "reranking_s": selection_s})
        atomic(out / "freeze.json", seal)
        print("Frozen terminal choices", digest(seal), flush=True)


def preflight(source, folder, *, checked=False, choices=False):
    header = read(folder / "study.json")
    freeze = read(folder / "freeze.json")
    timing = read(folder / "timing.json")
    check(header == read(source / "study.json"), "changed study")
    expected, _ = nominations(source, checked=checked or choices)
    check(expected == freeze, "changed readout freeze")
    check(
        number(timing["ablation_s"], 0)
        and set(timing["reranking_s"]) == set(freeze["campaigns"])
        and all(number(x, 0) for x in timing["reranking_s"].values()),
        "invalid selection times",
    )
    if choices:
        check(
            ablate(source, details=True) == read(folder / "choices.json"),
            "changed one-step diagnostic",
        )
    return header, freeze, timing


def available(header, arm, reranking):
    return (
        header["plan"]["budget"]["seconds"]
        - arm["prior_s"]
        - arm["search_cost"]["wall_s"]
        - reranking
    )


def validate(header, folder, freeze, timing, name, *, finished=False):
    arm = freeze["campaigns"][name]
    root = digest(freeze)
    log = Ledger(folder, name, root)
    jobs = list(paired_jobs(header, arm["block"], arm["recipe"]))
    cap = available(header, arm, timing["reranking_s"][name])
    check(len(log.rows) <= len(jobs), "extra confirmation")
    used = 0.0
    for i, r in enumerate(log.rows):
        label, role, job = jobs[i]
        check(
            r["id"] == label and r["phase"] == "confirm" and r["cost"]["calls"] == 0,
            "readout order or calls",
        )
        cost_check(r, header["plan"])
        check(
            math.isclose(r["cost"]["authorized_s"], max(0, cap - used), abs_tol=1e-8),
            "readout allowance",
        )
        used += r["cost"]["wall_s"]
        if "error" in r:
            check(i == len(log.rows) - 1, "failure must stop the arm")
        else:
            check_job(r, job)
            check(r["role"] == role and r["seal"] == root and r["start"] == 0, "wrong pairing")
    if finished:
        check(log.failed or len(log.rows) == len(jobs), "incomplete readout")
    return log, jobs[len(log.rows) :], cap


def decisions(header, folder, freeze, timing):
    result = {}
    for name, arm in freeze["campaigns"].items():
        log, _, _ = validate(header, folder, freeze, timing, name, finished=True)
        report = decide(header, {"count": 0, "candidate": arm["candidate"]}, log.rows)
        result[name] = {"head": log.head, **report}
    return result


def train(source, folder, data):
    from confirm_blocks import environment

    with exclusive(folder):
        header, freeze, timing = preflight(source, folder)
        engine(header, cold=True)
        environment(header)
        gate = read(E / "text-freeze.json")
        check(
            gate["panels"]["bytes"]["freeze"] == ORIGINAL and gate["readout"] == commitment(folder),
            "readout does not match joint commitment",
        )
        out = folder / "decisions.json"
        if out.exists():
            check(
                read(out) == decisions(header, folder, freeze, timing),
                "different readout decisions",
            )
            print("Verified completed readout. No jobs repeated.")
            return
        runtime = Runtime("confirm", {"data": data.resolve()})
        try:
            for name in sorted(freeze["campaigns"]):
                log, left, cap = validate(header, folder, freeze, timing, name)
                pending = log.recover(left[0][0] if left else "done")
                if pending:
                    check(left and not log.failed, "unexpected pending job")
                    if "job" in pending:
                        check(
                            pending["job"] == left[0][2]
                            and pending["info"] == {"role": left[0][1], "seal": digest(freeze)},
                            "changed pending assignment",
                        )
                for label, role, job in left:
                    if log.failed:
                        break

                    def build(_):
                        return job, {"role": role, "seal": digest(freeze)}, None

                    log.run(label, build, runtime, cap - log.spent, header["plan"], "confirm")
                print(name, len(log.rows), "jobs", round(log.spent, 2), "seconds", flush=True)
        finally:
            runtime.close()
        atomic(out, decisions(header, folder, freeze, timing))
        check(read(out) == decisions(header, folder, freeze, timing), "readback mismatch")


def commitment(folder):
    return {
        name: digest(read(folder / (name + ".json")))
        for name in ("study", "freeze", "choices", "timing")
    }


def verify_records(folder):
    header, freeze, timing = [
        read(folder / (name + ".json")) for name in ("study", "freeze", "timing")
    ]
    check(
        digest(header) == PRIMARY and commitment(folder) == read(E / "text-freeze.json")["readout"],
        "readout not frozen with the primary search",
    )
    values = decisions(header, folder, freeze, timing)
    check(read(folder / "decisions.json") == values, "changed readout decision")
    return values


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("folder", type=Path)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--freeze-only", action="store_true")
    mode.add_argument("--confirm", action="store_true")
    mode.add_argument("--verify", action="store_true")
    p.add_argument("--data", type=Path, default=ROOT / "work/data")
    args = p.parse_args()
    if args.freeze_only:
        lock(args.source, args.folder)
    elif args.confirm:
        train(args.source, args.folder, args.data)
    else:
        preflight(args.source, args.folder, choices=True)
        print("Replayed", len(verify_records(args.folder)), "readout decisions")
