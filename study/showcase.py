"""Replay a lost winner, a late improvement and a fully replicated backup."""

import argparse
import gzip
import json
from statistics import fmean

from arx.exchange import Observation, digest, race
from study.check import assess, check_case, profile, require
from study.records import identity
from study.sources import STUDY, sha

FOLDER = STUDY / "results"
EXAMPLES = {
    "fresh/balance-scale/000": ("Balance Scale", 36),
    "fresh/analcatdata_authorship/002": ("Authorship", 9),
}


def extract(name, hash_, context):
    """Verify the complete archive. Parse only the two examples for fast startup."""
    raw = (FOLDER / (name + ".jsonl.gz")).read_bytes()
    require(sha(raw) == hash_, f"changed {name} archive")
    picked = {}
    for line in gzip.decompress(raw).splitlines():
        if b'"key":"fresh/' not in line:
            continue
        r = json.loads(line)
        key = r["key"]
        if key in EXAMPLES:
            require(
                r["context"] == context and digest(r["data"]) == r["sha"] and key not in picked,
                "inconsistent receipt",
            )
            picked[key] = r["data"]
    require(set(picked) == set(EXAMPLES), "example not present")
    return picked


def read_examples():
    raw = (FOLDER / "freeze.json").read_bytes()
    lock = json.loads(raw)
    final = json.loads((FOLDER / "complete.json").read_bytes())
    require(
        sha(raw) == final["freeze"] and lock["identity"] == identity(STUDY / "models"),
        "mismatched search or study implementation",
    )
    return (
        extract("search", lock["search"], digest(lock["identity"])),
        extract("outcomes", final["outcomes"], final["freeze"]),
    )


def inspect(key, case, outcome, i):
    actual = check_case(key, case, outcome)
    hits = assess(case, outcome)

    def buy(j, old, t):
        return Observation(tuple(case["live"]["quality"][j][:t]), t)

    paths = []
    for depth in (1, 2):
        path = race(profile("fresh"), buy, freeze_at=depth)
        cut = path["events"][-1]
        reserve = cut["reserve"]
        require(
            digest(path) == case["arms"][f"fixed-{cut['slots']}"]["trace"]
            and reserve + cut["paid"] == 1527,
            "alternate action changed",
        )
        paths.append(
            dict(
                age=cut["at"],
                slots=cut["slots"],
                rank=cut["ranked"].index(i) + 1,
                wins=sorted(set(path["selected"]) & hits),
                trace=path["seal"],
            )
        )
    control = outcome["fits"]["-1"]
    proposal = outcome["fits"][str(i)]
    gain = 1 - fmean(r["reference"] for r in proposal) / fmean(r["reference"] for r in control)
    require(i in hits and (i in paths[0]["wins"]) != (i in paths[1]["wins"]), "no reversal")
    return paths, actual["events"][-1]["at"], gain


def retrain(key, case, outcome, trial):
    from study.sources import fetch
    from study.workloads import confirm, live_networks

    fetch("penn")
    _, name, block = key.split("/")
    fresh = confirm(live_networks(name), name, int(block), {trial})
    same = 0
    for role in ("-1", str(trial)):
        for old, new in zip(outcome["fits"][role], fresh["fits"][role], strict=True):
            require(
                old["seed"] == new["seed"]
                and old["setting"] == new["setting"]
                and all(abs(old[k] - new[k]) < 1e-8 for k in ("score", "reference")),
                "refit mismatch",
            )
            same += old["state"] == new["state"]
    require(trial in assess(case, fresh), "changed paired decision")
    print(f"  Verified 10 long runs from scratch, {same}/10 state hashes identical.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--train", action="store_true")
    p.add_argument(
        "--trace",
        action="store_true",
        help="show all thirteen paired backup measurements and state hashes",
    )
    args = p.parse_args()
    cases, results = read_examples()
    print("Would you spend one of five final tests on more training?")
    print("Each path costs 1,771 units including baseline checks and fresh starts.")
    for key, (title, i) in EXAMPLES.items():
        paths, age, gain = inspect(key, cases[key], results[key], i)
        print(f"\n{title}   ·   trial {i}   ·   {gain:.2%} lower mean loss across five wins")
        for path in paths:
            at = path["age"]
            slots = path["slots"]
            status = "kept" if i in path["wins"] else "dropped"
            actual = "  ← scheduler" if age == at else ""
            print(
                f"  Unit {at:2}    rank {path['rank']:2}    {slots} tests    {status:7}   "
                f"{len(path['wins'])} passed{actual}"
            )
        if args.train:
            retrain(key, cases[key], results[key], i)
    from study.recovery import show

    show(args.train, args.trace)
    print("\nThese cases illustrate both outcomes. They were selected after scoring.")
    print("Explore 100 searches at https://nazeeh111.github.io/AutoResearch-X/")
    if not args.train:
        print(
            "Inspect the 13 pairs with ./reproduce proof --trace or refit all three examples with --train."
        )


if __name__ == "__main__":
    main()
