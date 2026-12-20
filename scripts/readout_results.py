"""Compare the changed final decisions to the original fixed paths, within block."""

from __future__ import annotations

import argparse
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.audit import replay  # noqa: E402
from arx.common import atomic, check, digest, read  # noqa: E402
from arx.ledger import Ledger  # noqa: E402
from arx.metrics import interval, recovery_overhead, spend  # noqa: E402


def compare(header, before, after, original, reranked, unchanged):
    check(len(before) == len(after) == 20, "expected two sets of twenty jobs")
    repeats = []
    pairs = {"final": [], "transfer": []}
    same_state = 0
    for x, y in zip(before, after, strict=True):
        check(
            all(
                x[k] == y[k]
                for k in (
                    "seed",
                    "start",
                    "end",
                    "role",
                    "split",
                    "id",
                    "task",
                    "threads",
                    "device",
                )
            ),
            "wrong comparison setting",
        )
        same_state += int(x["checkpoint"] == y["checkpoint"])
        if x["role"] == "baseline" or unchanged:
            check(digest(x["recipe"]) == digest(y["recipe"]), "different common input")
            repeats.append(abs(x["score"] - y["score"]))
        if x["role"] == "candidate":
            pairs[x["split"]].append(x["score"] - y["score"])
    check(max(repeats) <= 1e-6, "independent readings of the same input disagree")

    # Use paired, fresh measurements for both raw and gated gains.
    def summarize(rows, report):
        index = {r["id"]: r["score"] for r in rows}
        differences = [
            index[f"{k}-{i:02d}-baseline"] - index[f"{k}-{i:02d}-candidate"]
            for k in ("final", "transfer")
            for i in range(5)
        ]
        passed = min(differences) > header["plan"]["objective"]["margin"]
        check(passed == (report["verdict"] == "promote"), "independent promotion discrepancy")
        gain = math.fsum(differences) / 10
        return {
            "raw_gain": gain,
            "gain": gain if passed else 0,
            "promoted": passed,
            "hit_target": report["target_met"],
            "quality": report["selected_mean"],
        }

    b = summarize(before, original)
    a = summarize(after, reranked)
    return {
        "fixed": b,
        "reranked": a,
        "raw_gain_change": a["raw_gain"] - b["raw_gain"],
        "retained_gain_change": a["gain"] - b["gain"],
        "candidate_improvement": pairs,
        "repeated_roles": len(repeats),
        "exact_scores": sum(x == 0 for x in repeats),
        "matching_checkpoints": same_state,
        "max_repetition_error": max(repeats),
    }


def analyze(base, *, checked=False):
    from readout import preflight, verify_records

    source, folder = base / "bytes", base / "readout"
    header, freeze, timing = preflight(source, folder, choices=True)
    original = read(source / "decisions.json") if checked else replay(source)
    outputs = verify_records(folder)
    results = {}
    elapsed = 0.0
    for name, arm in freeze["campaigns"].items():
        a = original[name]
        b = outputs[name]
        before = [r for r in Ledger(source, name, digest(header)).rows if r["phase"] == "confirm"]
        after = Ledger(folder, name, digest(freeze)).rows
        charged = spend(after)
        selection = timing["reranking_s"][name]
        elapsed += charged["wall_s"] + selection
        shared = arm["prior_s"] + arm["search_cost"]["wall_s"]
        row = {
            "changed": arm["changed"],
            "observed": arm["observed"],
            "alternative": arm["candidate"],
            "completion_cost": charged,
            "recovered_overhead_s": recovery_overhead(after),
            "reranking_s": selection,
            "shared_s": shared,
            "fixed_s": shared + spend(before)["wall_s"],
            "reranked_s": shared + selection + charged["wall_s"],
            "reranked_verdict": b["verdict"],
        }
        results[name] = row
        if "settings" in a and "settings" in b:
            row.update(compare(header, before, after, a, b, not arm["changed"]))
        else:
            row["incomplete"] = True
    matched = [v for v in results.values() if not v.get("incomplete")]
    unobserved = math.fsum(v["recovered_overhead_s"] for v in results.values())
    return {
        "arms": results,
        "scheduled": len(results),
        "complete_pairs": len(matched),
        "different": sum(r["changed"] for r in results.values()),
        "additional_worker_and_selection_s": elapsed,
        "recovered_overhead_s": unobserved,
        "additional_active_s": elapsed - unobserved,
        "ablation_audit_s": timing["ablation_s"],
        "repeated_roles": sum(v["repeated_roles"] for v in matched),
        "exact_scores": sum(v["exact_scores"] for v in matched),
        "mean_raw_change": interval([v["raw_gain_change"] for v in matched]),
        "mean_retained_change": interval([v["retained_gain_change"] for v in matched]),
        "improved": sum(v["retained_gain_change"] > 0 for v in matched),
        "harmed": sum(v["retained_gain_change"] < 0 for v in matched),
    }


def generate(base, *, verify=False, checked=False):
    data = analyze(base, checked=checked)
    folder = base / "readout"
    sub = read(folder / "freeze.json")["campaigns"]
    produced = {}
    for name, r in data["arms"].items():
        if r["reranked_verdict"] == "promote":
            prefix = read(base / "bytes/traces" / (name + ".json"))["rows"]
            item = next(row for row in prefix if row["id"] == sub[name]["candidate"])
            check(item["recipe"] == sub[name]["recipe"] and item["patch"], "no matching edit")
            dest = folder / "patches" / (name + ".patch")
            produced[dest] = item["patch"].encode()
    for dest, raw in produced.items():
        if not verify and not dest.exists():
            atomic(dest, raw)
        check(dest.read_bytes() == raw, "wrong readout edit")
        subprocess.run(["git", "apply", "--check", str(dest.resolve())], cwd=ROOT, check=True)
    check(set((folder / "patches").glob("*.patch")) == set(produced), "unverified readout patch")
    out = base / "analysis/readout.json"
    if not verify and not out.exists():
        atomic(out, data)
    check(read(out) == data, "changed readout analysis")
    print(
        "Readout",
        data["complete_pairs"],
        "matched blocks",
        data["mean_retained_change"],
        flush=True,
    )
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    generate(ROOT / "evidence", verify=args.verify)
