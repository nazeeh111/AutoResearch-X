"""Advisory disk headroom for the two built-in, checkpointed decoders."""

from __future__ import annotations

import shutil
from pathlib import Path

from .common import check
from .contract import NEURAL

# Observed SafeTensors payload for the pinned width-48 models. This excludes
# allocation blocks, logs, temporary writes, the corpus and all proposal files.
STATE_BYTES = 851_624


def _prediction(states, directory):
    directory = Path(directory)
    check(directory.is_dir(), "choose an existing output volume directory")
    free = shutil.disk_usage(directory).free
    payload = states * STATE_BYTES
    return {
        "states": states,
        "bytes_per_state": STATE_BYTES,
        "estimated_payload_bytes": payload,
        "free_bytes_at_check": free,
        "below_estimate": free < payload,
        "scope": "Checkpoint bytes before deduplication. Allow extra space for data, logs and temporary files.",
    }


def checkpoint_space(plan, campaigns, *, directory=".", units=None):
    """Estimate retained training state before an experiment. Never reserve or delete files."""
    check(type(campaigns) is int and campaigns > 0, "positive campaign count required")
    if plan["evaluator"] not in NEURAL:
        return None
    if units is not None:
        check(type(units) is int and units > 0, "positive checkpoint count required")
        return _prediction(campaigns * units, directory)
    p = plan["protocol"]
    per_arm = 2 + plan["budget"]["search"] + 4 * p["seeds"] * p["long"]
    return _prediction(2 * p["history"] + campaigns * per_arm, directory)


def remaining_space(data, directory):
    """Estimate after committed work. Treat an unfinished job as a whole pending job."""
    plan = data["plan"]
    if data["verified"] or plan["evaluator"] not in NEURAL:
        return None
    p = plan["protocol"]
    states = max(0, 2 * p["history"] - len(data["history"]))
    for arm in data["campaigns"]:
        rows = arm["rows"]
        if arm["decision"] or any("error_type" in row for row in rows):
            continue
        if "nominees" in arm:
            # Every training quantum emits one model and optimizer checkpoint.
            completed = sum((r["end"] - r["start"]) // p["quantum"] for r in rows if "end" in r)
            states += max(0, arm["units"] - completed)
            continue
        if not data["freeze"]:
            states += max(
                0, plan["budget"]["search"] + 2 - sum(row["phase"] == "search" for row in rows)
            )
        if arm["candidate"] or not data["freeze"]:
            states += p["long"] * max(
                0, 4 * p["seeds"] - sum(row["phase"] == "confirm" for row in rows)
            )
    return _prediction(states, directory)


def notice(space):
    if not space:
        return ""
    needed = space["estimated_payload_bytes"] / (1024**2)
    free = space["free_bytes_at_check"] / (1024**2)
    tag = "LOW SPACE" if space["below_estimate"] else "Storage"
    return f"{tag}    {free:,.0f} MiB free    {needed:,.1f} MiB estimated remaining checkpoints"
