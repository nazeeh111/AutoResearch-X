"""Descriptive costs, first qualifying recipe and all task-level contrasts."""

import argparse
import csv
import io
import json
import math
from collections import Counter, defaultdict
from statistics import fmean

from study.calibrate import read
from study.check import assess, require
from study.misses import population
from study.records import RUN, encode, load, released, write
from study.sources import STUDY
from study.statistics import metrics, summarize
from study.workloads import divided


def historical():
    """The custodian reads aggregate costs after the global lock."""
    result = {}
    for stage, field in (("dev", 3), ("final", 2)):
        for name, _, data in read(stage):
            terminal = data[:, -1, field].tolist()
            refs, _ = divided(name, len(terminal))
            result[name] = dict(
                epochs=len(terminal) * 50,
                logged=math.fsum(terminal),
                reference=0 if stage == "dev" else math.fsum(terminal[i] for i in refs),
                stage=stage,
            )
    return result


def resource_totals(folder, cases, outcomes):
    phases = []
    for start in sorted((folder / "costs").glob("*.start")):
        receipt = start.with_suffix(".json")
        item = json.loads(start.read_bytes())
        item.update(
            json.loads(receipt.read_bytes())
            if receipt.exists()
            else {"error": "missing_time_receipt"}
        )
        phases.append(item)
    c = Counter()
    high = 0
    for key, case in cases.items():
        arms = case["arms"]
        panel = key.split("/")[0]
        c[panel + "_allocations"] += len(arms)
        c[panel + "_cpu_policy_ns"] += sum(a["ledger"]["cpu_ns"] for a in arms.values())
        c[panel + "_wall_policy_ns"] += sum(a["ledger"]["wall_ns"] for a in arms.values())
        if panel != "fresh":
            continue
        live = case["live"]
        high = max(high, live["working_state_bytes"])
        c["search_units"] += sum(map(len, live["quality"]))
        c["baseline_check_units"] += 4
        c["baseline_check_wall_ns"] += live["baseline"]["wall_ns"]
        c["baseline_check_cpu_ns"] += live["baseline"]["cpu_ns"]
        for field in ("training_ns", "evaluation_ns", "wall_ns", "cpu_ns"):
            c["search_" + field] += sum(map(sum, live[field]))
        for rows in outcomes[key]["fits"].values():
            for row in rows:
                c["confirmation_fits"] += 1
                for field in (
                    "fit_and_score_ns",
                    "cpu_ns",
                    "training_ns",
                    "evaluation_ns",
                    "reference_ns",
                    "reference_cpu_ns",
                ):
                    c["confirmation_" + field] += row[field]
    c["confirmation_units"] = 48 * c["confirmation_fits"]
    c["largest_live_state_bytes"] = high
    return {"phases": phases, "physical": dict(c)}


def first_hit(case, outcome, arm, hits):
    """Serial nominee-order counterfactual. The original bill charges every fit."""
    fits = outcome["fits"]
    ids = arm["selected"]
    won = next((i for i in ids if i in hits), -1)
    reference = -fmean(r["reference"] for r in fits["-1"])
    delivered = -fmean(r["reference"] for r in fits[str(won)])
    measured = metrics(case, outcome, arm, hits)
    after = ids[ids.index(won) + 1 :] if won != -1 else []
    saved = math.fsum(
        r["fit_and_score_ns"] + r["reference_ns"] for i in after for r in fits[str(i)]
    )
    restricted = measured["wall_s"] - saved / 1e9
    require(restricted > 0, "negative time to discovery")
    return {
        "retained_loss": delivered,
        "retained_gain": reference - delivered,
        "relative_gain": (reference - delivered) / reference,
        "restricted_wall_s": restricted,
        "caught": int(won != -1),
    }


def tabulate(cases, outcomes, stats):
    counters = defaultdict(list)
    for key, c in cases.items():
        if key.startswith("fresh/"):
            y = outcomes[key]
            good = assess(c, y)
            for label, arm in c["arms"].items():
                counters[label].append(first_hit(c, y, arm, good))
    rows = []
    for panel, item in stats.items():
        for label, info in item["means"].items():
            row = {"panel": panel, "method": label, **info}
            if panel == "fresh" and label != "mix":
                data = counters[label]
                for k in ("retained_loss", "retained_gain", "relative_gain", "restricted_wall_s"):
                    row[k] = fmean(v[k] for v in data)
                successes = [v["restricted_wall_s"] for v in data if v["caught"]]
                row["hit_wall_s"] = fmean(successes) if successes else None
                row["hits_per_cpu_s"] = row["hits"] / row["cpu_s"]
                row["hits_per_wall_s"] = row["hits"] / row["wall_s"]
            if panel == "lc" and label != "mix":
                row["hits_per_logged_hour"] = 3600 * info["hits"] / info["logged_s"]
            if panel == "nas":
                # Accuracy and negative perplexity cannot be averaged as a common score.
                for k in ("quality", "top_quality"):
                    row.pop(k, None)
            if label != "exchange":
                delta = item["comparisons"][label]
                row.update(
                    delta=delta["delta"],
                    paired_low=delta["ci"][0],
                    paired_high=delta["ci"][1],
                    simul_low=delta["simultaneous"][0],
                    simul_high=delta["simultaneous"][1],
                    better_tasks=delta["better_tasks"],
                    worse_tasks=delta["worse_tasks"],
                )
            rows.append(row)
    return rows


def opportunity(cases, outcomes, full):
    """Outcome-aware upper bounds. The oracle is never a decision rule."""
    tasks = defaultdict(list)
    for key, c in cases.items():
        suite, task, _ = key.split("/")
        arms = c["arms"]
        y = full[key] if suite == "fresh" else outcomes[key]
        hits = assess(c, y)
        front = {
            int(n[6:]): len(set(a["selected"]) & hits)
            for n, a in arms.items()
            if n.startswith("fixed-")
        }
        current = len(set(arms["exchange"]["selected"]) & hits)
        ceiling = min(len(hits), max(front))
        require(current <= max(front.values()) <= ceiling, "impossible depth comparison")
        tasks[suite, task].append(
            {
                "available": len(hits),
                "above_capacity": len(hits) - ceiling,
                "ranking_gap": ceiling - max(front.values()),
                "timing_gap": max(front.values()) - current,
                "found": current,
            }
        )
    result = []
    for (suite, name), rows in sorted(tasks.items()):
        result.append(
            {"panel": suite, "task": name, **{k: fmean(r[k] for r in rows) for k in rows[0]}}
        )
    return result


def sheet(rows):
    text = io.StringIO()
    cols = list(dict.fromkeys(k for row in rows for k in row))
    writer = csv.DictWriter(text, fieldnames=cols, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: format(v, ".10g") if type(v) is float else v for k, v in row.items()})
    return text.getvalue().encode()


def checks(folder):
    cases, outcomes = released(folder)
    stats = summarize(cases, outcomes)
    stored = (folder / "statistics.json").read_bytes()
    require(encode(stats) == stored, "primary inference mismatch")
    diagnostics = {}
    for panel in ("lc", "nas"):
        subset = {k: c for k, c in cases.items() if k.startswith(panel + "/")}
        diagnostics[panel] = population(subset, outcomes)
    census = json.loads((folder / "census-results.json").read_bytes())
    diagnostics["fresh"] = census["census"]
    info = json.loads((folder / "census.json").read_bytes())
    full = dict(load(folder, "census", info["archive"], info["context"]))
    taskrows = []
    for suite, summary in stats.items():
        for task, rows in summary["tasks"].items():
            for name, row in rows.items():
                taskrows.append({"panel": suite, "task": task, "method": name, **row})
    return {
        "opportunity.csv": sheet(opportunity(cases, outcomes, full)),
        "methods.csv": sheet(tabulate(cases, outcomes, stats)),
        "tasks.csv": sheet(taskrows),
        "resources.json": encode(resource_totals(folder, cases, outcomes)),
        "reversals.json": encode(diagnostics),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--local", action="store_true")
    g.add_argument("--verify", action="store_true")
    args = p.parse_args()
    folder = RUN if args.local else STUDY / "results"
    material = checks(folder)
    if args.local:
        material["historical.json"] = encode(historical())
    else:
        from study.option import analyze

        material["continuation-results.json"] = encode(analyze(folder))
    for name, raw in material.items():
        if args.local:
            write(folder / name, raw)
        else:
            require((folder / name).read_bytes() == raw, "changed derived result " + name)
        print(name, len(raw), flush=True)
