"""Paired campaign statistics. No optional numerical packages or inferred prices."""

from __future__ import annotations

import itertools
import math
import random
import statistics
from collections import Counter
from pathlib import Path

from .audit import replay
from .common import check, digest, read
from .contract import gain
from .ledger import Ledger
from .study import campaign_names

COSTS = (
    "wall_s",
    "training_s",
    "evaluation_s",
    "inference_s",
    "memory_s",
    "overhead_s",
    "usd",
    "calls",
)


def interval(values):
    """Percentile interval over campaign blocks, enumerated exactly up to six blocks."""
    n = len(values)
    if not n:
        return {"n": 0, "mean": None, "lo": None, "hi": None}
    mean = statistics.fmean(values)
    if n == 1:
        return {"n": 1, "mean": mean, "lo": None, "hi": None}
    if n <= 6:
        count = Counter()
        for indices in itertools.combinations_with_replacement(range(n), n):
            multiplicity = math.factorial(n) // math.prod(
                math.factorial(i) for i in Counter(indices).values()
            )
            count[statistics.fmean(values[i] for i in indices)] += multiplicity

        def quantile(p):
            k = math.ceil(n**n * p)
            seen = 0
            for value, weight in sorted(count.items()):
                seen += weight
                if seen >= k:
                    return value
    else:
        gen = random.Random(1024)
        samples = sorted(statistics.fmean(gen.choices(values, k=n)) for _ in range(10000))

        def quantile(p):
            return samples[math.ceil(len(samples) * p) - 1]

    return {"n": n, "mean": mean, "lo": quantile(0.025), "hi": quantile(0.975)}


def recovery_overhead(rows):
    """Upper envelope of time without observations on recovered jobs.

    Include the full overhead on a restarted job. This can include real IPC
    and setup as well as an unobserved interval. Leave booked charges intact.
    """
    return math.fsum(r["cost"]["overhead_s"] for r in rows if r["cost"]["attempts"] > 1)


def spend(rows):
    result = {k: math.fsum(row["cost"][k] for row in rows) for k in COSTS}
    result["model_tokens"] = sum(r.get("agent", {}).get("tokens", 0) for r in rows)
    result["train_tokens"] = sum(r.get("details", {}).get("tokens", 0) for r in rows)
    result["peak_worker_bytes"] = max([r.get("peak_rss_bytes") or 0 for r in rows], default=0)
    result["peak_vram_bytes"] = max(
        [r.get("details", {}).get("peak_vram_bytes", 0) for r in rows], default=0
    )
    return result


def curve_changes(rows, plan):
    """Sign reversals at identical validation inputs on fresh starts. Exact ties are excluded."""
    seen, flips = 0, 0
    by_id = {r["id"]: r for r in rows}
    for row in rows:
        if row["role"] != "candidate" or len(row["curve"]) < 2:
            continue
        reference = by_id[row["id"].replace("candidate", "baseline")]
        early, late = [gain(plan, reference["curve"][i][1], row["curve"][i][1]) for i in (0, -1)]
        if early * late != 0:
            seen += 1
            flips += int(early * late < 0)
    return {"pairs": seen, "flips": flips}


def across_methods(data):
    """Order flips between distinct nominations in the same block and same seed."""
    n = flips = ties = 0
    for a, b in itertools.combinations(data, 2):
        if a["recipe"] == b["recipe"] or a["block"] != b["block"]:
            continue
        for key in a["curves"].keys() & b["curves"].keys():
            x, y = a["curves"][key], b["curves"][key]
            if len(x) < 2 or len(y) < 2:
                continue
            prod = (x[0][1] - y[0][1]) * (x[-1][1] - y[-1][1])
            ties += int(prod == 0)
            n += int(prod != 0)
            flips += int(prod < 0)
    return {"pairs": n, "flips": flips, "ties": ties}


def analyze(directory):
    root = Path(directory)
    reports = replay(root)
    header = read(root / "study.json")
    plan, origin = header["plan"], digest(header)
    seals = read(root / "freeze.json")["campaigns"]
    prior = Ledger(root, "history", origin)
    fixed = spend(prior.rows)
    tuning = read(root / "calibration.json")["seconds"]
    fixed["wall_s"] += tuning
    fixed["memory_s"] += tuning
    rows, curves = [], []
    recovery = {} if header.get("reuse") else {"history": recovery_overhead(prior.rows)}
    for name, block, policy in campaign_names(header):
        trace = Ledger(root, name, origin)
        seal, decision = seals[name], reports[name]
        search, post = trace.rows[: seal["count"]], trace.rows[seal["count"] :]
        totals = spend(trace.rows)
        recovery[name] = recovery_overhead(trace.rows)
        for key, value in fixed.items():
            if key.startswith("peak_"):
                totals[key] = max(totals[key], value)
            else:
                # What one method would pay over the registered repeats.
                totals[key] += value / header["repeats"]
        totals["usd"] += tuning / header["repeats"] * plan["budget"]["hourly_usd"] / 3600
        actions = Counter(r.get("action", "failed") for r in search)
        actions["stop"] = sum(len(r.get("stopped", [])) for r in search)
        row = {
            "campaign": name,
            "block": block,
            "method": policy,
            "verdict": decision["verdict"],
            "cost": totals,
            "active_s": trace.spent,
            "confirmation_s": spend(post)["wall_s"],
            "actions": dict(actions),
            "errors": [r["error_type"] for r in trace.rows if "error" in r],
            "nomination": seal["candidate"],
            "recipe_sha256": digest(seal["recipe"]),
        }
        rows.append(row)
        if "settings" not in decision:
            continue
        settings = decision["settings"]
        main, shift = (settings[s]["mean_gain"] for s in ("final", "transfer"))
        mean_gain = (main + shift) / 2
        chosen_gain = mean_gain if decision["verdict"] == "promote" else 0
        pairs = curve_changes(post, plan)
        row.update(
            quality=decision["selected_mean"],
            gain=chosen_gain,
            raw_gain=mean_gain,
            final_gain=main,
            transfer_gain=shift,
            harmful_transfer=main > 0 and shift < 0,
            weak_transfer=main > plan["objective"]["margin"]
            and shift <= plan["objective"]["margin"],
            time_to_target_s=totals["wall_s"] if decision["target_met"] else None,
            gain_per_hour=3600 * chosen_gain / totals["wall_s"] if totals["wall_s"] else None,
            gain_per_usd=chosen_gain / totals["usd"] if totals["usd"] else None,
            reversals=pairs,
        )
        curves.append(
            {
                "block": block,
                "recipe": row["recipe_sha256"],
                "curves": {r["id"]: r["curve"] for r in post if r["role"] == "candidate"},
            }
        )
    by_method = {}
    for policy in header["policies"]:
        group = [r for r in rows if r["method"] == policy]
        done = [r for r in group if "quality" in r]
        hits = [r["time_to_target_s"] for r in done if r["time_to_target_s"] is not None]
        by_method[policy] = {
            "campaigns": len(group),
            "complete": len(done),
            "failures": len(group) - len(done),
            "promotions": sum(r["verdict"] == "promote" for r in group),
            "harmful": sum(r["harmful_transfer"] for r in done),
            "positive_source": sum(r["final_gain"] > 0 for r in done),
            "hit_target": len(hits),
            "target_time_if_hit": interval(hits),
            "quality": interval([r["quality"] for r in done]),
            "gain": interval([r["gain"] for r in done]),
            "raw_gain": interval([r["raw_gain"] for r in done]),
            "wall": interval([r["cost"]["wall_s"] for r in group]),
            "actions": dict(sum((Counter(r["actions"]) for r in group), Counter())),
            "reversals": dict(sum((Counter(r["reversals"]) for r in done), Counter())),
            "cost": {k: statistics.fmean(r["cost"][k] for r in group) for k in group[0]["cost"]},
        }
    effects = {}
    contrasts = [
        ("arx", "schedule"),
        ("memory", "fixed"),
        ("arx", "memory"),
        ("schedule", "fixed"),
        ("arx", "greedy"),
        ("arx", "openevolve"),
        ("arx", "tpe"),
        ("arx", "fixed"),
    ]
    index = {(r["method"], r["block"]): r for r in rows if "quality" in r}
    for a, b in contrasts:
        if not {a, b} <= set(by_method):
            continue
        matched = [
            (index[a, i], index[b, i])
            for i in range(header["repeats"])
            if (a, i) in index and (b, i) in index
        ]
        effects[f"{a}-{b}"] = {
            key: interval([x[key] - y[key] for x, y in matched])
            for key in ("gain", "raw_gain", "gain_per_hour")
        }
        effects[f"{a}-{b}"].update(
            worse=sum(x["gain"] < y["gain"] for x, y in matched),
            better=sum(x["gain"] > y["gain"] for x, y in matched),
            nominations_changed=sum(x["recipe_sha256"] != y["recipe_sha256"] for x, y in matched),
        )
    complete = [r for r in rows if "quality" in r]
    pairs = [r["reversals"] for r in complete]
    total = sum(r["active_s"] for r in rows) + fixed["wall_s"]
    check(math.isfinite(total), "time")
    gap = math.fsum(recovery.values())
    charged = total - prior.spent if header.get("reuse") else total
    return {
        "campaigns": rows,
        "methods": by_method,
        "effects": effects,
        "calibration": fixed,
        "observed_active_s": charged - gap,
        **(
            {
                "recovered_job_overhead_s": gap,
                "recovered_charges": {k: v for k, v in recovery.items() if v},
                "charged_with_recovery_s": charged,
            }
            if gap
            else {}
        ),
        "including_prior_s": total,
        "prior_sunk_s": prior.spent if header.get("reuse") else 0.0,
        "tuning_s": tuning,
        "pair_order": across_methods(curves),
        "baseline_order": {
            "flips": sum(p["flips"] for p in pairs),
            "pairs": sum(p["pairs"] for p in pairs),
        },
        "beneficial_source": sum(r["final_gain"] > 0 for r in complete),
        "harmful_transfer": sum(r["harmful_transfer"] for r in complete),
        "failures": len(rows) - len(complete),
    }
