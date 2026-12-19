"""Extract only the needed public code from pinned revisions into the private test tree."""

import argparse
import subprocess
from pathlib import Path

from prepare import WORK, blob, fetch, put

REPAIR = "5041efc59f1b28e7fa8a379d1f5d6d25e4e9719c"
FACTOR = "9c2f5c4f9abd347a0f647ebce7bf5388e8bce02e"


def extract(root, revision, output, paths):
    files = subprocess.check_output(
        ["git", "-C", root, "ls-tree", "-r", "--name-only", revision, "--", *paths]
    )
    for item in files.decode().splitlines():
        if item.endswith((".py", ".json")) or item in ("research", "LICENSE"):
            put(output / item, blob(root, revision, item))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--factor", type=Path, help="existing Z-Factor or X-Factor checkout")
    parser.add_argument("--repair", type=Path, help="existing Repair-Loop checkout")
    args = parser.parse_args()
    extract(
        args.repair or fetch("nazeeh111/Repair-Loop", REPAIR),
        REPAIR,
        WORK / "repair",
        ["repair_loop", "LICENSE"],
    )
    extract(
        args.factor or fetch("nazeeh111/Z-Factor", FACTOR),
        FACTOR,
        WORK / "factor",
        ["research", "xfactor.py", "zfactor.py", "research_policy.py", "integrations", "LICENSE"],
    )
    print("Adapters ready for offline use")
