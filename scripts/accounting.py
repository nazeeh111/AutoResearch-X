"""One charge per observed job. Standalone policy comparisons use a different denominator."""

from __future__ import annotations

import argparse
import csv
import io
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.common import atomic, check, digest, encode, number, read  # noqa: E402
from arx.metrics import recovery_overhead, spend  # noqa: E402

E = ROOT / "evidence"
PANELS = ("bytes", "rtl", "compression", "routing", "packing", "dispatch", "repair", "simulator")


def line(group, label, path, *, seconds=None, rows=None, extra_selection=0.0, partial_tokens=0):
    check((seconds is None) != (rows is None), "one source of elapsed time")
    traced = rows is not None
    cost = spend(rows or [])
    if seconds is None:
        seconds = cost["wall_s"] + extra_selection
    gap = recovery_overhead(rows or [])
    check(
        number(seconds, 0) and 0 <= gap <= seconds and cost["usd"] == 0,
        "expected local zero-price work",
    )
    return {
        "group": group,
        "label": label,
        "source": path,
        "ledger_s": seconds,
        "recovered_overhead_s": gap,
        "estimated_active_s": seconds - gap,
        "training_s": cost["training_s"] if traced else None,
        "evaluation_s": cost["evaluation_s"] if traced else None,
        "inference_s": cost["inference_s"] if traced else None,
        "selection_s": cost["memory_s"] + extra_selection if traced else None,
        "worker_overhead_excluding_recovery_s": max(0.0, cost["overhead_s"] - gap)
        if traced
        else None,
        "unsplit_s": 0.0 if traced else seconds,
        "charged_proposals": int(cost["calls"]) if traced else None,
        "known_proposal_tokens": cost["model_tokens"] if traced else None,
        "known_training_tokens": cost["train_tokens"] + partial_tokens if traced else None,
        "of_which_partial_tokens": partial_tokens if traced else None,
        "worker_peak_bytes": cost["peak_worker_bytes"] or None,
        "external_usd": cost["usd"],
    }


def campaign(group, label, panel, *, expected=None):
    root = E / panel
    rows = []
    for file in sorted((root / "traces").glob("*.json")):
        rows.extend(read(file)["rows"])
    extra = 0.0
    if (root / "calibration.json").is_file():
        extra = read(root / "calibration.json")["seconds"]
    elif label == "readout":
        extra = math.fsum(read(root / "timing.json")["reranking_s"].values())
    partial = sum(
        read(file)["completed_training_tokens"]
        for file in (E / "partial-work" / label).glob("*/progress.json")
    )
    row = line(
        group, label, panel + "/traces/", rows=rows, extra_selection=extra, partial_tokens=partial
    )
    if expected is not None:
        check(
            math.isclose(row["ledger_s"], expected, abs_tol=1e-6),
            "repeated or missing work in " + label,
        )
    return row


def aggregate(rows):
    peak = max([item["worker_peak_bytes"] or 0 for item in rows], default=0)
    sums = {
        k: math.fsum(r[k] or 0.0 for r in rows)
        for k in rows[0]
        if k not in ("group", "label", "source", "worker_peak_bytes")
    }
    sums["max_recorded_worker_peak_bytes"] = peak or None
    check(
        abs(sums["ledger_s"] - sums["recovered_overhead_s"] - sums["estimated_active_s"]) < 1e-6,
        "timing drift",
    )
    return sums


def inventory():
    out = []
    for name in (*PANELS, "followup"):
        d = read(E / "analysis" / (name + ".json"))
        row = campaign(
            "scheduled" if name in PANELS else "supplement",
            name,
            name,
            expected=d["including_prior_s"],
        )
        check(
            abs(row["recovered_overhead_s"] - d.get("recovered_job_overhead_s", 0)) < 1e-6,
            "gap drift",
        )
        out.append(row)
    selection = read(E / "analysis/readout.json")
    out.append(
        campaign(
            "supplement",
            "readout",
            "readout",
            expected=selection["additional_worker_and_selection_s"],
        )
    )
    out.append(
        campaign(
            "supplement",
            "outage",
            "outage",
            expected=read(E / "outage/summary.json")["additional_s"],
        )
    )
    stress = read(E / "novel/fits.json")
    novel = line(
        "supplement", "novel", "novel/fits.json", seconds=math.fsum(r["active_s"] for r in stress)
    )
    train = math.fsum(r["train_s"] for r in stress)
    score = math.fsum(r["evaluation_s"] for r in stress)
    novel.update(
        training_s=train,
        evaluation_s=score,
        inference_s=0.0,
        selection_s=0.0,
        worker_overhead_excluding_recovery_s=novel["ledger_s"] - train - score,
        unsplit_s=0.0,
        charged_proposals=0,
        known_proposal_tokens=0,
        known_training_tokens=sum(r["step"] * 256 for r in stress),
        of_which_partial_tokens=0,
    )
    check(novel["worker_overhead_excluding_recovery_s"] >= 0, "stress time overlap")
    out.append(novel)
    for name, time in sorted(
        read(E / "reproduction/comparison.json")["additional_active_s"].items()
    ):
        out.append(campaign("repeatability", name, "reproduction/" + name, expected=time))
    for path in sorted((E / "rechecks").glob("*/*/readback.json")):
        data = read(path)
        label = path.parent.parent.name + "-" + path.parent.name
        rows = read(path.parent / "traces" / (path.parent.name + ".json"))["rows"]
        check(len(rows) == data["checked"] and spend(rows) == data["cost"], "different cold work")
        out.append(line("cold", label, str(path.relative_to(E)), rows=rows))
    interrupted = read(E / "interrupted-recheck/record.json")
    out.append(
        line(
            "cold",
            "interrupted followup",
            "interrupted-recheck/record.json",
            rows=read(E / "interrupted-recheck/traces/r000-memory.json")["rows"],
            partial_tokens=interrupted["partial_training_tokens"],
        )
    )
    extras = [
        ("analysis", "movement bounds", "analysis/actions.json", "audit_s"),
        ("analysis", "single-step replay", "readout/timing.json", "ablation_s"),
        ("analysis", "compression controls", "analysis/compression-reference.json", "audit_s"),
        ("simulation", "intervention paths", "interventions/runtime.json", "generation"),
        (
            "simulation",
            "intervention rederivation",
            "interventions/runtime.json",
            "independent_process_replay",
        ),
        ("eligibility", "unchanged environment", "karpathy.json", "wall_s"),
    ]
    for name in ("rtl", "bytes", "followup", "readout", "novel", "outage"):
        extras.append(("weight_audit", name, "weights/" + name + ".json", "audit_s"))
        extras.append(("independent_model", name, "reference/" + name + ".json", "audit_s"))
    for group, label, path, key in extras:
        out.append(line(group, label, path, seconds=read(E / path)[key]))
    return out


def generate(*, verify=False):
    rows = inventory()
    check(len(set((r["group"], r["label"]) for r in rows)) == len(rows), "duplicate charge")
    groups = {
        k: aggregate([r for r in rows if r["group"] == k])
        for k in sorted({r["group"] for r in rows})
    }
    data = {
        "scope": "Reported campaign and diagnostic timers. Overlap possible. No estimate for external host activity or unmeasured work.",
        "records_sha256": digest(rows),
        "groups": groups,
        "totals": aggregate(rows),
    }
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    for path, raw in (
        (E / "analysis/accounting.json", (encode(data) + "\n").encode()),
        (E / "accounting.csv", stream.getvalue().encode()),
    ):
        if not verify and not path.exists():
            atomic(path, raw)
        check(path.read_bytes() == raw, "accounting drift " + path.name)
    print(
        "Verified",
        len(rows),
        "cost records",
        round(data["totals"]["estimated_active_s"] / 3600, 3),
        "summed active hours",
    )
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--verify", action="store_true")
    generate(verify=p.parse_args().verify)
