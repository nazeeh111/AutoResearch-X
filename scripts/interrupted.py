"""Audit the interrupted first clean rerun separately from the complete recheck."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.audit import check_job, cost_check  # noqa: E402
from arx.common import atomic, check, digest, read  # noqa: E402
from arx.ledger import Ledger  # noqa: E402
from arx.metrics import recovery_overhead, spend  # noqa: E402
from arx.study import paired_jobs  # noqa: E402
from scripts.checkpoints import tensors  # noqa: E402

STUDY = ROOT / "evidence/followup"
TARGET = ROOT / "evidence/interrupted-recheck"
ARM = "r000-memory"
REVISION = "247d75c11234f44e2eb83d7e1a30d66bca4ff176"
HEAD = "791b9e166eab6eeb8d3bdaf035e5ef9d99211ed21f40d5c5dd48e8a23371776b"


def check_attempt(folder, *, record=False):
    header = read(STUDY / "study.json")
    freeze = read(STUDY / "freeze.json")
    individual = freeze["campaigns"][ARM]
    first = Ledger(STUDY, ARM, digest(header))
    original = first.rows[individual["count"] :]
    attempt = Ledger(folder, ARM, digest([first.head, digest(freeze)]))
    check(
        attempt.failed and attempt.head == HEAD and len(attempt.rows) == 19,
        "different failed verification",
    )
    pair = list(paired_jobs(header, 0, individual["recipe"]))
    for i, row in enumerate(attempt.rows):
        label, role, job = pair[i]
        check(
            row["id"] == label
            and row["role"] == role
            and row["start"] == 0
            and row["phase"] == "confirm"
            and row["seal"] == digest(freeze)
            and row["cost"]["calls"] == 0,
            "unexpected assignment",
        )
        check_job(row, job)
        cost_check(row, header["plan"])
        if i == 18:
            check(
                row["error_type"] == "TimeoutError"
                and row["cost"]["attempts"] == 2
                and "score" not in row,
                "missing timeout",
            )
        else:
            check(
                all(row[k] == original[i][k] for k in ("curve", "score", "checkpoint")),
                "preceding measurement differs",
            )
    if record:
        check(not TARGET.exists(), "already published")
        check(attempt.recover("closed") is None, "unresolved job")
        partial = read(attempt.pending)["state"]["partial"]
        raw = attempt.blob(partial["checkpoint"])
    else:
        partial = read(folder / "record.json")["partial"]
        raw = (folder / "partial.safetensors").read_bytes()
    check(
        set(partial) == {"step", "curve", "training_s", "evaluation_s", "checkpoint"}
        and partial["step"] == 128
        and partial["checkpoint"] == digest(raw)
        and partial["curve"] == original[18]["curve"][:4]
        and all(partial[k] == attempt.rows[-1]["cost"][k] for k in ("training_s", "evaluation_s")),
        "unverified partial checkpoint",
    )
    tensors(raw, 128)
    totals = spend(attempt.rows)
    gap = recovery_overhead(attempt.rows)
    data = {
        "head": HEAD,
        "checkout": REVISION,
        "study": digest(header),
        "campaign": ARM,
        "completed": 18,
        "required": 20,
        "exact_scores": 18,
        "exact_states": 18,
        "cost": totals,
        "recovered_overhead_s": gap,
        "observed_active_s": totals["wall_s"] - gap,
        "partial": partial,
        "partial_training_tokens": 128 * 256,
        "status": "Incomplete verification. No independent verdict.",
    }
    if record:
        atomic(TARGET / "traces" / (ARM + ".json"), attempt.path.read_bytes())
        atomic(TARGET / "partial.safetensors", raw)
        atomic(TARGET / "record.json", data)
        return check_attempt(TARGET)
    check(read(folder / "record.json") == data, "changed interrupted verification")
    print("Verified the 18 completed roles and the last partial state of the interrupted check.")
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--record-from", type=Path)
    args = p.parse_args()
    check_attempt(args.record_from or TARGET, record=bool(args.record_from))
