#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Audit an autoresearch results.tsv log for keep and discard decisions.

Each run of karpathy/autoresearch appends a row to results.tsv with the short
commit, validation bits per byte, peak memory, status (keep, discard, or crash),
and description. Normally, a lower score than the incumbent is kept. Two cases
break that pattern: a discard whose score beats the incumbent, and a keep whose
score does not improve on it. Because the log records the decision without the
reason, this script lists those rows for review rather than judging them.

Summary counts come from scripts/history.py, which checks the five-column format
and totals both cases. This script adds attempt numbers, the incumbent each
decision faced, and the spread of validation drops between neighboring kept runs
compared against the margin of each flagged decision.

The bundled log is synthetic. It matches the native five-column format and the
shape of a short campaign, not the published H100 log. Pass a file path to audit
your own run.

Run from the repository root:

    python3 examples/results_tsv_audit.py
    python3 examples/results_tsv_audit.py path/to/results.tsv

The log holds one adaptive validation series. It cannot establish a confirmed
gain on fresh seeds or say anything about a held-out test set.
"""

import importlib.util
import statistics
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SAMPLE_LOG = """\
commit\tval_bpb\tmemory_gb\tstatus\tdescription
baseline\t0.997900\t44.2\tkeep\tbaseline trainer
3f9a1c2\t0.991240\t44.2\tkeep\tincrease matrix learning rate
8b07d4e\t0.993870\t44.2\tdiscard\tswitch activation to relu squared
a41c9f0\t0.000000\t0.0\tcrash\tdouble model depth
5d2e7b1\t0.986410\t51.7\tkeep\tincrease depth and width
c90f3a6\t0.984950\t51.7\tdiscard\thalve the batch size
17e8b2d\t0.986900\t51.7\tkeep\tadd residual value embeddings
6a3c0e9\t0.981770\t51.7\tkeep\tlonger warmdown
f04d8c3\t0.983310\t51.7\tdiscard\tweight decay to zero
2c7b5a8\t0.979460\t60.3\tkeep\tmuon momentum schedule
b1e6f40\t0.978930\t60.3\tkeep\tlower embedding learning rate
9d0a7e5\t0.980120\t60.3\tdiscard\tshorter context
4f8c2b7\t0.976380\t60.3\tkeep\tfinal learning rate fraction 0.0
"""


def load_reader():
    path = ROOT / "scripts" / "history.py"
    spec = importlib.util.spec_from_file_location("arx_history", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def decisions(rows):
    """Walk the kept chain and return each row with the incumbent it faced."""
    incumbent = rows[0][1]
    out = []
    for index, (commit, loss, _, status) in enumerate(rows[1:], 1):
        out.append((index, commit, loss, status, incumbent))
        if status == "keep":
            incumbent = loss
    return out


def kept_steps(rows):
    """Validation improvements between consecutive kept runs, skipping non-improving keeps."""
    kept = [loss for _, loss, _, status in rows if status == "keep"]
    return [a - b for a, b in zip(kept, kept[1:]) if b < a]


def audit(path):
    reader = load_reader()
    raw = path.read_bytes()
    summary = reader.summarize(raw)
    rows = reader.parse(raw)
    table = decisions(rows)

    print(f"log: {path.name}")
    print(f"sha256: {summary['sha256']}")
    print(
        f"baseline val_bpb {summary['baseline_val_bpb']:.6f}, "
        f"{summary['attempts_after_baseline']} attempts after baseline: "
        f"{summary['kept']} kept, {summary['discarded']} discarded, "
        f"{summary['crashed']} crashed"
    )
    print(
        f"best val_bpb {summary['best_val_bpb']:.6f} at attempt {summary['best_attempt']}, "
        f"last kept val_bpb {summary['last_kept_val_bpb']:.6f}"
    )

    lost = [d for d in table if d[3] == "discard" and d[2] < d[4]]
    flat = [d for d in table if d[3] == "keep" and d[2] >= d[4]]
    if len(lost) != summary["discarded_below_incumbent"]:
        raise SystemExit("discard count disagrees with scripts/history.py")
    if len(flat) != summary["kept_at_or_above_incumbent"]:
        raise SystemExit("keep count disagrees with scripts/history.py")

    print(f"\ndiscarded below the incumbent: {len(lost)}")
    for index, commit, loss, _, incumbent in lost:
        print(
            f"  attempt {index} ({commit}): {loss:.6f} against incumbent "
            f"{incumbent:.6f}, lower by {incumbent - loss:.6f}"
        )
    print(f"kept without a lower score: {len(flat)}")
    for index, commit, loss, _, incumbent in flat:
        print(
            f"  attempt {index} ({commit}): {loss:.6f} against incumbent "
            f"{incumbent:.6f}, higher by {loss - incumbent:.6f}"
        )

    steps = kept_steps(rows)
    if not steps:
        print("\nNo improving keeps to estimate a typical step.")
        print(f"confirmed gain: unknown ({summary['usage']})")
        return 0
    typical = statistics.median(steps)
    print(
        f"\nkept chain: {len(steps)} steps, median improvement {typical:.6f}, "
        f"smallest {min(steps):.6f}"
    )
    for label, group in (("discard", lost), ("keep", flat)):
        for index, _, loss, _, incumbent in group:
            margin = abs(loss - incumbent)
            relation = "below" if margin < typical else "at or above"
            print(
                f"  {label} at attempt {index}: margin {margin:.6f} is {relation} "
                f"the median kept step"
            )
    print(
        "\nA margin below the typical step between kept runs is within the size of "
        "ordinary improvements.\nThe log alone does not say whether such a decision came "
        "from noise, run time or simplicity."
    )
    gain = summary["confirmed_gain"]
    print(f"confirmed gain: {'unknown' if gain is None else gain} ({summary['usage']})")
    return 0


def main(argv):
    if len(argv) > 2:
        print("usage: python3 examples/results_tsv_audit.py [results.tsv]")
        return 2
    if len(argv) == 2:
        return audit(Path(argv[1]))
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "results.tsv"
        path.write_text(SAMPLE_LOG, encoding="utf-8")
        return audit(path)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
