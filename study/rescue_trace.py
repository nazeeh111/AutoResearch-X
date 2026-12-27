"""Replay a published audit with the standard library. Use --verify for full recomputation."""

import argparse
import gzip
import io
import json
from pathlib import Path
from random import Random
from statistics import fmean

from arx.common import digest, read
from arx.rescue import RescueDesign, _assess
from study.check import require
from study.rescue_metrics import BUDGET, HORIZON, MISSES, SLOTS, K, N

ROOT = Path(__file__).resolve().parent / "results/rescue"


def record(stage, key, folder):
    meta = read(folder / (stage + ".json"))
    raw = (folder / (stage + ".jsonl.gz")).read_bytes()
    require(digest(raw) == meta["archive"], "archive digest mismatch")
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
        for line in f:
            r = json.loads(line)
            if r["key"] == key:
                require(
                    r["context"] == meta["context"] and digest(r["data"]) == r["sha"],
                    "altered trial",
                )
                return r["data"], meta
    raise ValueError("missing study record")


def replay(key, folder=ROOT):
    results = read(folder / "analysis.json")
    traces = results["report"]["traces"]
    require(key in traces, "unknown slate")
    screen, seal = record("screen", key, folder)
    exam, receipt = record("exam", key, folder)
    require(
        receipt["environment"] == seal["environment"] and results["exam"] == digest(receipt),
        "unbound result",
    )
    truth = exam["exam"]
    ids = screen["plan"]["orders"]["history"]
    curves = screen["screen"]["curves"]
    ranks = sorted(range(24), key=lambda i: (-curves[i][7], i))
    require(len(ids) == N and set(ids) == set(ranks[4:]), "changed reject pool")
    d = RescueDesign(N, SLOTS, MISSES)
    seed = int(digest(("exchange/v1/audit trace/" + key).encode())[:8], 16)
    sample = d.draw(Random(seed).randrange)
    require(sample == screen["sample"], "draw mismatch")
    jobs = []
    evidence = []

    def checked(r, j):
        require(
            r["seed"] == screen["seeds"][j + 2]
            and r["score"] <= 0
            and r["reference"] <= 0
            and abs(r["score"] - r["reference"]) < 1e-9,
            "unverified paired score",
        )

    def passes(i, j):
        trial = ids[i]
        a, b = truth[trial][j], truth[-1][j]
        checked(a, j)
        checked(b, j)
        ok = a["reference"] > 0.99 * b["reference"]
        require(ok == (a["score"] > 0.99 * b["score"]), "independent decision differs")
        jobs.append([trial, j, ok])
        evidence.append(
            dict(
                trial=trial,
                check=j,
                seed=a["seed"],
                setting=("transfer" if j % 2 else "original"),
                candidate=-a["reference"],
                baseline=-b["reference"],
                passed=ok,
                state=a["state"],
                reference_state=b["state"],
            )
        )
        return ok

    result = _assess(d, sample, K, passes)
    expected = {
        **result,
        "jobs": jobs,
        "trial_ids": [ids[i] for i in result["qualified"]],
        "sampled_ids": [ids[i] for i in sample],
    }
    require(digest(expected) == digest(traces[key]), "decision changed")
    # Post-audit census for explanation only. It cannot influence the replay.
    losses = [fmean(-pair["reference"] for pair in trial) for trial in truth[:24]]
    return dict(
        census_order=sorted(range(24), key=lambda i: (losses[i], i)),
        slate=key,
        ranking=ranks,
        priority=ids,
        decision=expected,
        curves=curves,
        baseline=screen["screen"]["base"],
        pairs=evidence,
        recipes=screen["recipes"],
        search=seal["archive"],
        exam=receipt["archive"],
    )


def show(row):
    key = row["slate"]
    r = row["decision"]
    print(f"Rejection audit  ·  {key}  ·  recorded draw")
    print(f"20 rejects · 10 seats · 6 necessary checks · {BUDGET:,} training units reserved")
    print(f"Used {r['used']}/{r['budget']} paired checks. {len(r['trial_ids'])} qualified.")
    if r["trial_ids"]:
        trial = max(r["trial_ids"], key=row["ranking"].index)
        rank = row["ranking"].index(trial) + 1
        late = row["census_order"].index(trial) + 1
        print(f"Trial {trial} moved from {rank}/24 at unit 8 to {late}/24 by mean long loss.")
        print(
            f"Loss at unit 8    {-row['curves'][trial][-1]:.5f}   baseline {-row['baseline'][-1]:.5f}"
        )
        print(f"Fresh starts at {HORIZON} units. Each must reduce loss by more than 1%.")
        print("Setting            seed     baseline    candidate    model SHA-256")
        for pair in row["pairs"]:
            if pair["trial"] == trial:
                print(
                    f"{pair['setting']:<10}   {pair['seed']:10d}    {pair['baseline']:9.5f}    "
                    f"{pair['candidate']:9.5f}    {pair['state'][:12]}"
                )
    else:
        print("Keep the baseline. No audited reject passed all six checks.")
        lead = row["ranking"][0]
        late = row["census_order"].index(lead) + 1
        print(f"In the separate full census, early leader {lead} finished {late}/24.")
    print("Confirmation archive", row["exam"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slate", help="dataset and slate, e.g. spect/2")
    parser.add_argument(
        "--json", action="store_true", help="show every requested pair and full digest"
    )
    args = parser.parse_args()
    if args.slate:
        keys = [args.slate]
    else:
        # These illustrations were chosen after scoring. Neither is an estimate.
        keys = ["mux6/7", "appendicitis/1"]
    rows = [replay(k) for k in keys]
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        if not args.slate:
            print(
                "Two examples chosen after assessment. Run ./reproduce rescue --verify for the full comparison.\n"
            )
        for item in rows:
            show(item)
            print()
