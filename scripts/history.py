"""Read upstream validation history without turning it into confirmation or a prior."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/karpathy/autoresearch.git"
TIP = "6c087cb5e2185879fc7fe0426336b95e5fb65275"
BASE = "500114a035cb63a4fc1829036e064b22870c61b4"
WINNER = "438a26e2c330743b9418bb5a861ff9af2f18fc89"
LOG = "24013753d7f6d7570791e2c1a1fb1828f45a008018e9dbd456ea8002a3d4f1a4"
PUBLISHED = ROOT / "evidence" / "upstream-history.json"
HEADER = "commit\tval_bpb\tmemory_gb\tstatus\tdescription"


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def parse(data):
    """The five columns are unquoted. Never execute or export the description."""
    lines = data.decode("utf-8-sig").splitlines()
    require(len(lines) >= 2 and lines[0] == HEADER, "expected the results.tsv header and baseline")
    rows = []
    for index, line in enumerate(lines[1:]):
        where = f"invalid upstream record on line {index + 2}"
        values = line.split("\t")
        require(len(values) == 5, where)
        commit, loss, memory, status, _ = values
        require(
            (index == 0 and commit == "baseline") or re.fullmatch("[0-9a-f]{7,40}", commit),
            where,
        )
        require(index != 0 or status == "keep", "first entry must be a kept baseline")
        require(status in ("keep", "discard", "crash"), where)
        for field in (loss, memory):
            require(
                re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", field) and math.isfinite(float(field)), where
            )
        score = float(loss)
        require((score == 0) == (status == "crash"), where)
        rows.append((commit, score, float(memory), status))
    return rows


def summarize(raw):
    rows = parse(raw)
    base = rows[0][1]
    last = base
    best, best_at = base, 0
    n_keep = n_discard = n_crash = 0
    better_discard = equal_or_worse_keep = 0
    for index, (_, loss, _, status) in enumerate(rows[1:], 1):
        if status == "crash":
            n_crash += 1
            continue
        if loss < best:
            best, best_at = loss, index
        if status == "keep":
            n_keep += 1
            equal_or_worse_keep += loss >= last
            last = loss
        else:
            n_discard += 1
            better_discard += loss < last
    return {
        "usage": "validation only",
        "sha256": hashlib.sha256(raw).hexdigest(),
        "baseline_val_bpb": base,
        "attempts_after_baseline": len(rows) - 1,
        "kept": n_keep,
        "discarded": n_discard,
        "crashed": n_crash,
        "discarded_below_incumbent": better_discard,
        "kept_at_or_above_incumbent": equal_or_worse_keep,
        "best_val_bpb": best,
        "best_attempt": best_at,
        "last_kept_val_bpb": last,
        "max_reported_memory_gb": max(r[2] for r in rows),
        "confirmed_gain": None,
        "time_to_confirmed_target": None,
        "total_cost": None,
    }


def git(repo, *args):
    return subprocess.check_output(["git", "--no-replace-objects", "-C", repo, *args])


def obtain():
    dest = ROOT / "work" / "autoresearch"
    if not dest.exists():
        subprocess.run(["git", "init", "-q", dest], check=True)
    if subprocess.run(
        ["git", "-C", dest, "cat-file", "-e", TIP + "~25^{commit}"], stderr=subprocess.DEVNULL
    ).returncode:
        git(dest, "fetch", "--depth=32", REPO, TIP)
    return dest


def audit(repo):
    data = git(repo, "cat-file", "blob", TIP + ":results.tsv")
    require(hashlib.sha256(data).hexdigest() == LOG, "different source log")
    kept = [key for key, _, _, status in parse(data)[1:] if status == "keep"]
    # Check the surviving path. Discarded experiments need not exist as Git ancestors.
    commits = git(repo, "rev-list", "--first-parent", "--reverse", BASE + ".." + WINNER)
    hashes = commits.decode("ascii").splitlines()
    require([c[:7] for c in hashes] == kept and hashes[-1] == WINNER, "different kept sequence")
    prev = BASE
    for commit in hashes:
        parents = git(repo, "show", "-s", "--format=%P", commit).decode().strip()
        require(parents == prev, "unreconciled parent")
        names = git(repo, "diff-tree", "-r", "--name-only", "--no-commit-id", prev, commit)
        require(names == b"train.py\n", "change outside the training file")
        prev = commit
    at_tip = git(repo, "diff-tree", "-r", "--name-only", "--no-commit-id", WINNER, TIP)
    require(at_tip == b"results.tsv\n", "log tip differs from last kept trainer")
    return {
        "ref": TIP,
        "parent_before_first_keep": BASE,
        "last_keep": WINNER,
        "kept_train_only_commits": hashes,
        "validation": summarize(data),
    }


def main():
    args = argparse.ArgumentParser(description=__doc__)
    group = args.add_mutually_exclusive_group()
    group.add_argument("--results", type=Path, help="inspect a local log without network access")
    group.add_argument("--repo", type=Path, help="verify from a local copy of the pinned branch")
    options = args.parse_args()
    if options.results:
        result = summarize(options.results.read_bytes())
    else:
        result = audit(options.repo or obtain())
        require(result == json.loads(PUBLISHED.read_bytes()), "published history mismatch")
        print("Verified the published H100 log against the retained Git history.")
        result = result["validation"]
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
