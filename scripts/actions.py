"""Separate the next experiment from a change in which branches survive."""

from __future__ import annotations

import argparse
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.bounds import refine_moves  # noqa: E402
from arx.common import atomic, check, digest, number, read  # noqa: E402

E = ROOT / "evidence"


def compare(a, b):
    move = any(a[k] != b[k] for k in ("action", "parent", "recipe"))
    stop = a["stopped"] != b["stopped"]
    return "both" if move and stop else "move_only" if move else "stop_only" if stop else "neither"


def simulated(root):
    data = read(root / "outcomes.json")
    seal = read(root / "freeze.json")
    check(data["seal"] == digest(seal), "changed simulation seal")
    counts = defaultdict(Counter)
    for index, (head, tests) in enumerate(zip(seal["heads"], data["tests"], strict=True)):
        entry = read(root / f"prefixes-{index:03d}.json")
        block = entry["block"]
        check(
            entry["spec"] == digest(seal["spec"])
            and head == entry["digest"] == digest(block)
            and block["block"] == index,
            "simulated prefix changed",
        )
        for position in block["prefixes"]:
            options = position["cases"]
            a = options["recall"]
            for ref in ("hidden", "permuted", "no_stop"):
                if ref not in options:
                    check(ref == "no_stop" and not a["step"]["stopped"], "missing alternative")
                    continue
                b = options[ref]
                case = compare(a["step"], b["step"])
                if ref == "no_stop":
                    check(case == "stop_only", "suppression changed the next experiment")
                change = (
                    tests[digest(a["recipe"])]["selected"] - tests[digest(b["recipe"])]["selected"]
                )
                groups = (
                    (a["step"]["action"], "all")
                    if ref == "hidden"
                    else ("stop" if ref == "no_stop" else "vs_permuted",)
                )
                for key in groups:
                    v = counts[key]
                    v[case] += 1
                    v["nominations_changed"] += a["recipe"] != b["recipe"]
                    v["deployed_better"] += change > 0
                    v["deployed_worse"] += change < 0
                    if case == "stop_only":
                        v["better_after_stop_only"] += change > 0
                        v["worse_after_stop_only"] += change < 0
    summary = data["summary"]["by_action"]
    check(set(counts) == set(summary), "missing action group")
    out = {}
    for key, c in counts.items():
        full = c["move_only"] + c["stop_only"] + c["both"]
        expected = summary[key]
        check(
            full == expected["moves_changed"] and full + c["neither"] == expected["positions"],
            "action total",
        )
        check(
            all(
                c[k] == expected[k]
                for k in ("nominations_changed", "deployed_better", "deployed_worse")
            ),
            "changed outcomes",
        )
        out[key] = {
            **{
                k: c[k]
                for k in (
                    "move_only",
                    "stop_only",
                    "both",
                    "neither",
                    "better_after_stop_only",
                    "worse_after_stop_only",
                )
            },
            "next_move": c["move_only"] + c["both"],
            "joint_decision": full,
        }
    return out


def analyze():
    measured = refine_moves(E / "bytes")
    check(
        measured["historical_choices"] == digest(read(E / "readout/choices.json")),
        "different control paths",
    )
    return {"measured": measured, "simulated": simulated(E / "interventions")}


def generate(*, verify=False):
    dest = E / "analysis/actions.json"
    started = time.monotonic()
    report = analyze()
    elapsed = time.monotonic() - started
    if not verify and not dest.exists():
        atomic(dest, {"report": report, "audit_s": elapsed})
    prior = read(dest)
    check(report == prior["report"] and number(prior["audit_s"], 0), "action analysis differs")
    print("Simulation", report["simulated"]["all"])
    for policy, v in report["measured"]["controls"].items():
        print(policy, v["totals"])
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--verify", action="store_true")
    generate(verify=p.parse_args().verify)
