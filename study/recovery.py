"""Trace a precommitted backup from the failed comparisons to three new double-length runs."""

import gzip
import json
import math

from arx.confirmation import confirmation_queue
from arx.exchange import digest
from study.check import require
from study.records import identity
from study.sources import ROOT, STUDY, sha

KEY = "197_cpu_act/3"
TRIAL = 7
FILES = (
    "arx/confirmation.py",
    "study/refill.md",
    "study/refill.py",
    "study/refill_runs.py",
    "study/regression.json",
    "study/regression.py",
    "study/regressor.cpp",
)


def read_backup():
    folder = STUDY / "results/refill"
    signature = identity(STUDY / "models")
    signature["additional"] = {n: sha((ROOT / n).read_bytes()) for n in FILES}
    context = digest(signature)
    items = []
    anchors = []
    for name, receipt in [("search", "seal"), ("confirm", "gate"), ("long", "complete")]:
        raw = (folder / (receipt + ".json")).read_bytes()
        meta = json.loads(raw)
        require(
            meta.pop("checksum") == digest(meta) and meta["context"] == context,
            "changed commitment",
        )
        data = (folder / (name + ".jsonl.gz")).read_bytes()
        require(sha(data) == meta["archive"], "changed trial archive")
        rows = [
            json.loads(r)
            for r in gzip.decompress(data).splitlines()
            if b'"key":"197_cpu_act/3"' in r
        ]
        require(len(rows) == 1 and rows[0]["key"] == KEY, "missing or repeated trial")
        r = rows[0]
        require(r["context"] == context and digest(r["data"]) == r["sha"], "changed trial")
        items.append(r["data"])
        context = sha(raw)
        anchors.append(context)
    return items, anchors


def evidence(items):
    screen, gate, long = items
    arm = screen["arms"]["exchange"]
    signals = gate["fits"]

    def win(i, j):
        return signals[f"{i}/{j}"]["reference"] > signals[f"-1/{j}"]["reference"]

    original = arm["selected"]
    path = confirmation_queue(arm["order"], len(original), range(10), win)
    require(
        arm["order"][: len(original)] == original
        and TRIAL not in original
        and digest(path) == gate["policies"]["exchange"]["reclaim"]["trace"]
        and path["survivors"] == [TRIAL],
        "incorrect queue",
    )
    tests = long["strategies"]["exchange"]
    require(
        not tests["complete"]["confirmed"]
        and tests["reclaim"]["confirmed"] == [TRIAL]
        and tests["reclaim"]["tested"][0] == TRIAL,
        "changed result",
    )
    bill = 2 * arm["ledger"]["search"] + 488 + 48 * len(path["jobs"]) + 7 * 3 * 96
    require(bill == 5558, "changed allocation")

    def paired(i):
        return [signals[f"{i}/{j}"] for j in range(10)] + long["fits"][str(i)]

    control, proposal = paired(-1), paired(TRIAL)
    seeds = screen["seeds"] + screen["extra"]
    require(len(seeds) == len(set(seeds)) == 13, "incorrect seeds")
    for seed, a, b in zip(seeds, control, proposal, strict=True):
        require(
            a["seed"] == b["seed"] == seed
            and b["score"] > a["score"]
            and b["reference"] > a["reference"]
            and all(abs(v["score"] - v["reference"]) < 1e-9 for v in (a, b)),
            "lost paired confirmation",
        )
    gains = []
    for indices in (range(0, 10, 2), range(1, 10, 2), range(10, 13)):

        def total(rows):
            return math.fsum(rows[j]["reference"] for j in indices)

        require(
            total(control) < 0 and total(proposal) >= 0.99 * total(control),
            "lost one-percent margin",
        )
        gains.append(1 - total(proposal) / total(control))
    return path, control, proposal, gains


def retrain(items, control, proposal):
    from study.neural import BASE
    from study.regression import Regressor, data, prepare

    prepare()
    source = data(KEY.split("/")[0], through=4)
    nets = [Regressor(source, kind) for kind in ("original", "expanded", "long")]
    same = 0
    for recipe, records in ((BASE, control), (items[0]["starts"][0]["recipes"][TRIAL], proposal)):
        for j, old in enumerate(records):
            net = nets[j % 2 if j < 10 else 2]
            check, _ = net.confirm(recipe, old["seed"])
            require(abs(old["reference"] - check["reference"]) < 1e-9, "changed refit")
            same += check["state"] == old["state"]
    print(f"  Verified 26 new fits at 48 and 96 units, {same}/26 state hashes identical.")


def show(train, trace):
    items, anchors = read_backup()
    path, control, proposal, gains = evidence(items)
    print("\nCPU activity   ·   backup trial 7   ·   13/13 paired wins")
    print(
        f"  Same 5,558 units    Complete 0    Reassign 1    {len(path['started'])} trials checked"
    )
    print(
        f"  Lower error    Original {gains[0]:.2%}    More data {gains[1]:.2%}    Double length {gains[2]:.2%}"
    )
    if trace:
        for title, seal in zip(("Search", "First gate", "Replication"), anchors):
            print(f"  {title:12} {seal}")
        print("  The priority order was sealed before scoring.")
        print("  Queue   " + "  ".join(f"T{i}" for i in path["started"]))
        print("  Setting       Seed     Baseline     Trial 7    Model and optimizer state")
        for j, (a, b) in enumerate(zip(control, proposal, strict=True)):
            goal = ("A 48" if j % 2 == 0 else "B 48") if j < 10 else "C 96"
            print(
                f"  {goal}   {a['seed']:>10}    {-a['reference']:.6f}    {-b['reference']:.6f}    {b['state']}"
            )
    if train:
        retrain(items, control, proposal)
