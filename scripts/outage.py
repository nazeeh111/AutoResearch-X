"""Repeat only frozen confirmations interrupted by the documented host outage.

The original failure is final. These independent measurements test sensitivity
to the four missing endpoints and cannot authorize a deployment.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

from readout import ORIGINAL, PRIMARY, E, commitment, decisions, validate

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.audit import check_job, cost_check, verify_freeze  # noqa: E402
from arx.common import atomic, check, digest, read, source_id  # noqa: E402
from arx.ledger import Ledger, chain  # noqa: E402
from arx.metrics import spend  # noqa: E402
from arx.provenance import engine  # noqa: E402
from arx.study import exclusive, paired_jobs  # noqa: E402
from arx.worker import Runtime  # noqa: E402

CASES = {
    "r000-tpe": ("bytes", "transfer-01-candidate"),
    "r001-arx": ("bytes", "transfer-00-baseline"),
    "r002-tpe": ("bytes", "transfer-01-candidate"),
    "r005-fixed": ("readout", "final-04-baseline"),
}
FILES = ("study.json", "freeze.json", "timing.json")


def historical(source, *, checked=False):
    h = read(source / "study.json")
    frozen = read(source / "freeze.json")
    gate = read(E / "text-freeze.json")
    extra = E / "readout"
    check(
        digest(h) == PRIMARY and digest(frozen) == ORIGINAL == gate["panels"]["bytes"]["freeze"],
        "different byte study",
    )
    check(commitment(extra) == gate["readout"], "different selection study")
    if not checked:
        verify_freeze(source, h, frozen)
    selected = read(extra / "freeze.json")
    prior = (
        Ledger(source, "history", PRIMARY).spent + read(source / "calibration.json")["seconds"]
    ) / h["repeats"]
    arms, previous, timing = {}, {}, {}
    for name, (kind, last) in CASES.items():
        base = frozen["campaigns"][name]
        fixed = Ledger(source, name, PRIMARY)
        prefix = fixed.rows[: base["count"]]
        check(chain(fixed.origin, prefix) == base["head"], "changed search prefix")
        timing[name] = 0.0
        if kind == "bytes":
            raw = base
            head = fixed
            jobs = fixed.rows[base["count"] :]
            bound = ORIGINAL
        else:
            raw = selected["campaigns"][name]
            head = Ledger(extra, name, digest(selected))
            jobs = head.rows
            bound = digest(selected)
            timing[name] = read(extra / "timing.json")["reranking_s"][name]
        check(
            raw["candidate"]
            and head.failed
            and jobs[-1]["id"] == last
            and jobs[-1]["error_type"] == "TimeoutError"
            and jobs[-1]["cost"]["attempts"] == 2,
            "not the interrupted measurement",
        )
        block = int(name[1:4])
        original = list(paired_jobs(h, block, raw["recipe"]))
        for i, row in enumerate(jobs):
            label, role, job = original[i]
            check_job(row, job)
            cost_check(row, h["plan"])
            check(
                row["id"] == label
                and row["role"] == role
                and row["seal"] == bound
                and ("error" not in row or i == len(jobs) - 1),
                "wrong original assignment",
            )
        arms[name] = {
            "block": block,
            "original_panel": kind,
            "previous_ledger": head.head,
            "interrupted_role": last,
            "successful_roles": len(jobs) - 1,
            "candidate": raw["candidate"],
            "recipe": raw["recipe"],
            "prior_s": prior,
            "search_cost": spend(prefix),
        }
        previous[name] = jobs[:-1]
    freeze = {
        "study": PRIMARY,
        "joint_freeze": digest(gate),
        "controller": source_id(),
        "script": digest(Path(__file__).read_bytes()),
        "campaigns": arms,
        "purpose": "Post-outage sensitivity only. Original failures stand. No patch.",
        "order": sorted(arms),
        "workers": 1,
        "starts_per_setting": 5,
        "steps": 192,
    }
    return h, freeze, {"reranking_s": timing}, previous


def record(source):
    out = E / "outage"
    check(not out.exists(), "keep the public plan")
    h, f, t, _ = historical(source)
    for name, value in zip(FILES, (h, f, t), strict=True):
        atomic(out / name, value)
    print("Recorded four frozen nominations for a separate diagnostic", digest(f))


def preflight(source, folder, *, checked=False):
    h, f, t, prior = historical(source, checked=checked)
    for name, data in zip(FILES, (h, f, t), strict=True):
        check(read(E / "outage" / name) == data == read(folder / name), "outage registration drift")
    return h, f, t, prior


def run(source, folder, data):
    from confirm_blocks import environment

    check(folder.resolve() != (E / "outage").resolve(), "use a separate working directory")
    with exclusive(folder):
        for file in FILES:
            if not (folder / file).exists():
                check(not (folder / "traces").exists(), "missing measurement root")
                atomic(folder / file, (E / "outage" / file).read_bytes())
        h, f, t, old = preflight(source, folder)
        engine(h, cold=True)
        environment(h)
        target = folder / "decisions.json"
        if target.exists():
            verify_records(folder)
            print("Verified closed sensitivity study.")
            return
        rt = Runtime("confirm", {"data": data.resolve()})
        try:
            for name in f["order"]:
                log, remaining, authorized = validate(h, folder, f, t, name)
                pending = log.recover(remaining[0][0] if remaining else "closed")
                if pending:
                    check(remaining and not log.failed, "unexpected pending job")
                    if "job" in pending:
                        check(
                            pending["job"] == remaining[0][2]
                            and pending["info"] == {"role": remaining[0][1], "seal": digest(f)},
                            "wrong pending job",
                        )
                for label, role, job in remaining:
                    if log.failed:
                        break

                    def start(_):
                        return job, {"role": role, "seal": digest(f)}, None

                    log.run(label, start, rt, authorized - log.spent, h["plan"], "confirm")
                print(name, len(log.rows), "jobs", round(log.spent, 3), "seconds", flush=True)
        finally:
            rt.close()
        atomic(target, decisions(h, folder, f, t))
        verify_records(folder)
        print("Checked previous measurements", compare(folder, f, old)["matched_roles"])


def verify_records(folder):
    h, f, t = [read(folder / file) for file in FILES]
    check(
        digest(h) == PRIMARY
        and f["study"] == PRIMARY
        and f["joint_freeze"] == digest(read(E / "text-freeze.json"))
        and f["controller"] == source_id()
        and f["script"] == digest(Path(__file__).read_bytes())
        and f["order"] == sorted(CASES),
        "different diagnostic",
    )
    for name in FILES:
        check(read(folder / name) == read(E / "outage" / name), "different measurement root")
    out = decisions(h, folder, f, t)
    check(out == read(folder / "decisions.json"), "wrong independent comparison")
    return out


def compare(folder, freeze, old):
    outcomes = verify_records(folder)
    arms = {}
    elapsed = 0.0
    exact = matched = 0
    for name, report in sorted(outcomes.items()):
        log = Ledger(folder, name, digest(freeze))
        elapsed += log.spent
        whole = [r for r in log.rows if "error" not in r]
        prefix = list(zip(old[name], whole))
        for a, b in prefix:
            check(
                a["id"] == b["id"]
                and a["seed"] == b["seed"]
                and math.isclose(a["score"], b["score"], rel_tol=1e-6, abs_tol=1e-6),
                "new observations contradict an earlier measured score",
            )
        matched += len(prefix)
        exact += sum(x["score"] == y["score"] for x, y in prefix)
        summary = {
            "cost": spend(log.rows),
            "overlap": len(prefix),
            "same_checkpoints": sum(x["checkpoint"] == y["checkpoint"] for x, y in prefix),
            "complete": "settings" in report,
        }
        if summary["complete"]:
            check(len(prefix) == len(old[name]), "missing overlap")
            scores = {r["id"]: r["score"] for r in whole}
            gains = [
                scores[f"{split}-{i:02d}-baseline"] - scores[f"{split}-{i:02d}-candidate"]
                for split in ("final", "transfer")
                for i in range(5)
            ]
            passed = min(gains) > 0.003
            check(passed == (report["verdict"] == "promote"), "diagnostic rule differs")
            summary.update(
                clears_margin=passed,
                selected_mean=report["selected_mean"],
                minimum_gain=min(gains),
                raw_gain=math.fsum(gains) / 10,
                target_met=report["target_met"],
            )
        arms[name] = summary
    return {
        "arms": arms,
        "matched_roles": matched,
        "exact_scores": exact,
        "additional_s": elapsed,
        "overwrites_primary": False,
    }


def audit(source, folder, *, record_summary=False, checked=False):
    _, f, _, old = preflight(source, folder, checked=checked)
    results = compare(folder, f, old)
    report = folder / "summary.json"
    if record_summary and not report.exists():
        atomic(report, results)
    check(read(report) == results, "different diagnostic report")
    print(
        "Four outage cases,",
        results["matched_roles"],
        "common roles,",
        results["exact_scores"],
        "identical scores",
    )
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("--out", type=Path, default=E / "outage")
    p.add_argument("--data", type=Path, default=ROOT / "work/data")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--register", action="store_true")
    mode.add_argument("--confirm", action="store_true")
    mode.add_argument("--record-summary", action="store_true")
    mode.add_argument("--verify", action="store_true")
    args = p.parse_args()
    if args.register:
        record(args.source)
    elif args.confirm:
        run(args.source, args.out, args.data)
    else:
        audit(args.source, args.out, record_summary=args.record_summary)
