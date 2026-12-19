"""Derive compact comparison tables from public receipts and check resource parity."""

from __future__ import annotations

import argparse
import csv
import io
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.common import atomic, check, digest, encode, read  # noqa: E402
from arx.contract import NEURAL  # noqa: E402
from arx.metrics import analyze  # noqa: E402
from arx.study import campaign_names  # noqa: E402

STUDIES = ("bytes", "rtl", "routing", "dispatch", "repair", "packing", "compression", "simulator")


def work_counts(rows, evaluator):
    neural = evaluator in NEURAL
    valid = [r for r in rows if "error" not in r]
    return {
        "interval_units": sum(r["end"] - r["start"] for r in valid),
        "score_reads": sum(len(r["curve"]) + int(neural) for r in valid),
        "scored_targets": sum(
            # RTL diagnostic batches have 32 traces with eight bit targets each,
            # even when the held-out score at the end reads 40 traces.
            len(r["curve"]) * (256 if evaluator == "trace-rtl" else r["details"].get("targets", 0))
            + r["details"].get("targets", 0)
            for r in valid
        ),
        "examples_or_tokens": sum(r["details"].get("tokens", 0) for r in valid),
        "calls": sum(r["cost"]["calls"] for r in rows),
        "proposal_tokens": sum(r.get("agent", {}).get("tokens", 0) for r in rows),
        "forced_rankings": sum(
            int(bool(r["cost"]["calls"]) and r.get("action") in ("extend", "replicate"))
            for r in rows
        ),
        "restarts": sum(r["cost"]["attempts"] - 1 for r in rows),
        "overrun_s": sum(r["cost"].get("overrun_s", 0) for r in rows),
        "training_s": sum(r["cost"]["training_s"] for r in rows),
        "evaluation_s": sum(r["cost"]["evaluation_s"] for r in rows),
        "inference_s": sum(r["cost"]["inference_s"] for r in rows),
        "memory_s": sum(r["cost"]["memory_s"] for r in rows),
        "overhead_s": sum(r["cost"]["overhead_s"] for r in rows),
        "active_s": sum(r["cost"]["wall_s"] for r in rows),
        "usd": sum(r["cost"]["usd"] for r in rows),
    }


def cost_comparison(root, results):
    header = read(root / "study.json")
    plan = header["plan"]
    p, b = plan["protocol"], plan["budget"]
    expected_units = p["quantum"] * (2 + b["search"] + 4 * p["long"] * p["seeds"])
    history = (
        read(root / "traces/history.json")["rows"]
        if (root / "traces/history.json").is_file()
        else []
    )
    charges = work_counts(history, plan["evaluator"])
    by_campaign = {}
    signatures = defaultdict(set)
    observed = charges["active_s"] + results["tuning_s"]
    for name, block, policy in campaign_names(header):
        rows = read(root / "traces" / (name + ".json"))["rows"]
        usage = work_counts(rows, plan["evaluator"])
        by_campaign[name] = usage
        observed += usage["active_s"]
        if any("error" in r for r in rows):
            continue
        check(usage["interval_units"] == expected_units, "unequal allocation at " + name)
        if len(header["policies"]) > 1:
            check(usage["calls"] == b["search"], "different proposal allowance at " + name)
        if "ranker" in header["runtime"]:
            check(usage["proposal_tokens"] == 384 * usage["calls"], "model token mismatch " + name)
        if plan["evaluator"] == "nanochat":
            check(usage["examples_or_tokens"] == 256 * expected_units, "training token mismatch")
            check(usage["scored_targets"] == 2048 * usage["score_reads"], "scored byte mismatch")
        if plan["evaluator"] == "trace-rtl":
            check(
                usage["examples_or_tokens"] == 16 * 34 * expected_units, "training token mismatch"
            )
            check(
                usage["scored_targets"] == 256 * usage["score_reads"] + 64 * 4 * p["seeds"],
                "scored bit mismatch",
            )
        signatures[block].add(
            tuple(
                usage[k]
                for k in (
                    "interval_units",
                    "score_reads",
                    "scored_targets",
                    "examples_or_tokens",
                    "calls",
                    "proposal_tokens",
                )
            )
        )
    check(abs(observed - results["including_prior_s"]) < 1e-6, "gross time mismatch")
    # Sensitivity curve. At a common deadline a still-unconfirmed choice contributes zero gain.
    by_method = {}
    for method in header["policies"]:
        arm = [r for r in results["campaigns"] if r["method"] == method]
        counts = [by_campaign[r["campaign"]] for r in arm]
        by_method[method] = {
            "counts": {key: sum(c[key] for c in counts) for key in counts[0]},
            "common_deadlines": {},
        }
        for pct in (10, 25, 50, 75, 100):
            seconds = b["seconds"] * pct / 100
            good = [r for r in arm if "quality" in r and r["cost"]["wall_s"] <= seconds]
            by_method[method]["common_deadlines"][str(pct)] = {
                "seconds": seconds,
                "decisions": len(good),
                "target_hits": sum(r["time_to_target_s"] is not None for r in good),
                "mean_deployed_gain": sum(r["gain"] for r in good) / len(arm),
            }
    return {
        "history": charges,
        "by_campaign": by_campaign,
        "by_method": by_method,
        "equal_completed_work": all(len(v) == 1 for v in signatures.values())
        and len(signatures) == header["repeats"],
        "expected_units_without_prior": expected_units,
    }


def summary(folder):
    result = analyze(folder)
    result["resources"] = cost_comparison(folder, result)
    result["manifest_sha256"] = digest(read(folder / "study.json"))
    return result


def csv_bytes(data):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    keys = (
        "campaign",
        "method",
        "block",
        "nomination",
        "verdict",
        "quality",
        "raw_gain",
        "gain",
        "final_gain",
        "transfer_gain",
        "harmful_transfer",
        "time_to_target_s",
        "confirmation_s",
        "gain_per_hour",
        "gain_per_usd",
    )
    costs = (
        "wall_s",
        "training_s",
        "evaluation_s",
        "inference_s",
        "memory_s",
        "overhead_s",
        "usd",
        "calls",
        "model_tokens",
        "train_tokens",
        "peak_worker_bytes",
        "peak_vram_bytes",
    )
    actions = ("explore", "branch", "extend", "replicate", "stop")
    writer.writerow([*keys, *costs, *actions, "failure_types"])
    for row in data["campaigns"]:
        writer.writerow(
            [
                *[row.get(k) for k in keys],
                *[row["cost"][k] for k in costs],
                *[row["actions"].get(k, 0) for k in actions],
                ",".join(row["errors"]),
            ]
        )
    return stream.getvalue().encode()


def generate(evidence, study, *, verify=False):
    name = evidence / study
    data = summary(name)
    text = (encode(data) + "\n").encode()
    csv_data = csv_bytes(data)
    paths = (
        (evidence / "analysis" / (study + ".json"), text),
        (evidence / "analysis" / (study + ".csv"), csv_data),
    )
    for path, raw in paths:
        if verify or path.exists():
            check(path.read_bytes() == raw, "recomputed table differs " + path.name)
        else:
            atomic(path, raw)
    print(
        f"{study}   {len(data['campaigns'])} campaigns   {data['failures']} incomplete   "
        f"{data['observed_active_s']:.3f} active seconds   equal completed work {data['resources']['equal_completed_work']}",
        flush=True,
    )
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("studies", nargs="*")
    parser.add_argument("--verify", action="store_true")
    options = parser.parse_args()
    for key in options.studies or STUDIES:
        check(key in (*STUDIES, "followup"), "unregistered study")
        generate(ROOT / "evidence", key, verify=options.verify)
