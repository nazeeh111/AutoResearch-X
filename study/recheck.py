"""Independently rescore every terminal checkpoint of a local decoder search."""

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path

from arx.campaign import replay_exchange
from arx.common import check, digest, read
from arx.contract import gain
from scripts.reference_forward import evaluate, source_text
from study.sources import ROOT


def compare(rows, plan, order):
    """Require the reference forward pass to preserve every individual decision."""
    baseline = {}
    winners = defaultdict(list)
    k = plan["protocol"]["seeds"]
    margin = plan["objective"]["margin"]
    for r in rows:
        key = (r["split"], r["seed"])
        i = r["trial"]
        if i == -1:
            check(key not in baseline, "duplicate baseline")
            baseline[key] = r
            continue
        old = baseline[key]
        test = gain(plan, old["score"], r["score"]) > margin
        ref = gain(plan, old["reference"], r["reference"]) > margin
        check(test == ref, "reversed paired verdict")
        winners[i].append((key, ref))
    check(
        all(sum(s == name for s, _ in baseline) == k for name in ("final", "transfer")),
        "incomplete baseline",
    )
    passed = []
    for i in order:
        jobs = winners[i]
        keys = {key for key, _ in jobs}
        check(jobs and len(keys) == len(jobs), "missing or duplicate pair")
        if all(win for _, win in jobs):
            check(keys == set(baseline), "success needs all pairs")
            passed.append(i)
    check(set(order) == set(winners), "unexpected trial")
    return passed


def verify(root):
    from study.decoder_artifacts import spent

    since, cpu = time.monotonic(), time.process_time()
    header = read(root / "exchange.json")
    plan = header["plan"]
    name = plan["evaluator"]
    check(name in ("nanochat", "trace-rtl"), "expected a decoder")
    verdict = replay_exchange(root)
    check("promoted" in verdict, "unfinished search")
    rows = [r for f in (root / "traces").glob("*.json") for r in read(f)["rows"]]
    rows.sort(key=lambda r: int(r["id"][1:]))
    check(digest(rows) == verdict["head"], "changed ledger")
    task = "rtl" if name == "trace-rtl" else name
    text = source_text(task, ROOT / "work")
    checks, bill = [], {}
    for phase in ("search", "confirm"):
        batch = [r for r in rows if r["phase"] == phase]
        bill[phase] = spent(batch, plan["protocol"]["quantum"])
    for row in rows:
        if row["phase"] != "confirm":
            continue
        state = root / "private" / f"confirm-{row['trial']}" / (row["checkpoint"] + ".safetensors")
        raw = state.read_bytes()
        check(digest(raw) == row["checkpoint"] and row["start"] == 0, "wrong state or prefix")
        value = evaluate(raw, task, row["seed"], row["split"], row["recipe"]["activation"], text)
        check(value["targets"] == row["details"]["targets"], "different evaluation set")
        check(abs(value["loss"] - row["score"]) < 2e-5, "different reference loss")
        record = {k: row[k] for k in ("trial", "split", "seed", "score", "checkpoint", "end")}
        checks.append(dict(record, reference=value["loss"], targets=value["targets"]))
    selected = compare(checks, plan, verdict["queue"]["started"])
    check(selected == verdict["promoted"], "different promotions")
    check(sum(m["training_units"] for m in bill.values()) == verdict["units"], "wrong bill")
    return dict(
        verdict=verdict,
        costs=bill,
        checkpoints=checks,
        max_error=max(abs(r["score"] - r["reference"]) for r in checks),
        recheck_s=time.monotonic() - since,
        recheck_cpu_s=time.process_time() - cpu,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.study), indent=2, sort_keys=True, allow_nan=False))
