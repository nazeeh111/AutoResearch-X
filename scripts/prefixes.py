"""Verify an intermediate research checkpoint that predates the byte study's final jobs."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.common import atomic, check, digest, read  # noqa: E402
from arx.ledger import Ledger, chain  # noqa: E402
from arx.study import campaign_names  # noqa: E402

DEST = ROOT / "evidence/byte-prefixes.json"


def record(study, *, write=False):
    header = read(study / "study.json")
    check(header["plan"]["evaluator"] == "nanochat" and header["seed"] == 41321, "wrong byte panel")
    registration = digest(header)
    previous = {} if write else read(DEST)["prefixes"]
    check(not write or not DEST.exists(), "commitment already exists")
    prefixes = {}
    count = 0
    for arm, _, _ in campaign_names(header):
        trace = Ledger(study, arm, registration)
        n = len(trace.rows) if write else previous[arm]["count"]
        check(type(n) is int and 0 <= n <= len(trace.rows), "truncated development prefix")
        rows = trace.rows[:n]
        check(
            all(r["phase"] == "search" and r.get("split", "dev") == "dev" for r in rows),
            "non-development observation",
        )
        prefixes[arm] = {"count": n, "head": chain(trace.origin, rows)}
        count += n
    result = {
        "study": registration,
        "base_commit": header["base"]["commit"],
        "seed": header["seed"],
        "plan": header["plan"],
        "history_head": Ledger(study, "history", registration).head,
        "calibration": digest(read(study / "calibration.json")),
        "search_jobs": count,
        "prefixes": prefixes,
    }
    if write:
        check(
            not (study / "freeze.json").exists() and not (study / "decisions.json").exists(),
            "pre-freeze checkpoint only",
        )
        atomic(DEST, result)
    check(read(DEST) == result, "the pre-confirmation checkpoint changed")
    print(f"Verified {count} search jobs against {len(prefixes)} registered campaigns", flush=True)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("study", type=Path)
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    record(args.study, write=args.record)
