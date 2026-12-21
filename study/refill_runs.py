"""Run, resume, and independently verify the three registered regression stages."""

import argparse
import gzip
import json
import math
import time

from arx.exchange import digest
from arx.study import exclusive
from study.check import require
from study.experiment import env, meter
from study.neural import BASE
from study.records import bundle, encode, load, write
from study.refill import (
    CASES,
    LOCAL,
    METHODS,
    MODES,
    PUBLIC,
    assess,
    binding,
    check_search,
    long_runs,
    search,
    summary,
)
from study.regression import Regressor, data, prepare
from study.sources import sha

STAGES = {
    "search": ("seal", 1, 3080, ["dev"]),
    "confirm": ("gate", 3, 23520, ["original", "expanded"]),
    "long": ("complete", 4, 14112, ["long"]),
}
BILL = 3542 + 7 * 3 * 96


def total(row, phase):
    if phase == "search":
        return 8 + sum(sum(map(len, lane["quality"])) for lane in row["starts"])
    if phase == "confirm":
        return len(row["fits"]) * 48
    return sum(map(len, row["fits"].values())) * 96


def account(phase, context, rows, intents):
    """Every receipt must settle a matching intent. Unsettled intents pay in full."""
    _, _, allow, kinds = STAGES[phase]
    used = set()
    for token, intent in intents.items():
        require(
            token.isdigit()
            and intent["key"] in CASES
            and intent == dict(context=context, key=intent["key"], phase=phase, units=allow),
            "wrong charge or binding",
        )
    completed = 0
    for key, row in rows.items():
        token = row["attempt"]
        require(
            token not in used and token in intents and intents[token]["key"] == key,
            "missing or mismatched authorization",
        )
        used.add(token)
        units = total(row, phase)
        require(
            0 < units <= allow and (phase == "search" or units == allow), "wrong completed work"
        )
        require(
            len(row["scales"]) == len(kinds)
            and all(math.isfinite(v) and v > 0 for v in row["scales"]),
            "incorrect scales",
        )
        completed += units
    retries = allow * (len(intents) - len(used))
    return dict(
        completed_units=completed,
        retry_units=retries,
        charged_units=completed + retries,
        interrupted=sorted(set(intents) - used),
    )


def attempts(folder, phase):
    return {
        p.stem: json.loads(p.read_bytes())
        for p in sorted((folder / "attempts" / phase).glob("*.start"))
    }


def check_time(r):
    require(
        set(r) == {"wall_ns", "cpu_ns", "subprocess_cpu_ns", "rss_high_water"}
        and all(type(t) is int and t >= 0 for t in r.values()),
        "invalid meter",
    )


def readback(folder, through):
    """Validate chained phase receipts before an evaluator can read the next partition."""
    context = digest(binding())
    stages = {}
    records = {}
    for phase, (filename, _, _, _) in STAGES.items():
        raw = (folder / (filename + ".json")).read_bytes()
        meta = json.loads(raw)
        require(
            meta.pop("checksum") == digest(meta) and meta["context"] == context,
            "phase seal changed",
        )
        if phase == "search":
            require(meta["binding"] == binding(), "changed study sources")
        else:
            require(meta["environment"] == records["search"]["environment"], "environment changed")
        rows = dict(load(folder, phase, meta["archive"], context))
        require(tuple(rows) == CASES, "incomplete slate roster")
        require(
            meta["bill"] == account(phase, context, rows, meta["intents"]), "wrong physical bill"
        )
        if (folder / "attempts").exists():
            require(attempts(folder, phase) == meta["intents"], "altered intent journal")
        require(
            set(meta["preprocessing"]) == {k.split("/")[0] for k in CASES}, "missing data charges"
        )
        for timer in [meta["setup"], meta["phase_cost"], *meta["preprocessing"].values()]:
            check_time(timer)
        for key, row in rows.items():
            check_time(row["meter"])
            if phase == "search":
                check_search(key, row)
                continue
            case = stages["search"][key]
            require(case["splits"] == row["splits"], "changed partition counts")
            if phase == "confirm":
                require(case["scales"][0] == row["scales"][0], "changed training scale")
                assess(case, recorded=row)
            else:
                initial = stages["confirm"][key]
                require(initial["scales"][1] == row["scales"][0], "changed expanded scale")
                long_runs(case, initial, recorded=row)
        context = sha(raw)
        stages[phase], records[phase] = rows, meta
        if phase == through:
            return context, stages, records
    raise ValueError("unknown stage")


def stage(phase, folder):
    filename, through, allow, kinds = STAGES[phase]
    target = folder / (filename + ".json")
    if target.exists():
        return
    config = binding()
    environment = env()
    if phase == "search":
        require(
            not any((folder / (n + ".start")).exists() for n in ("confirm", "long")),
            "assessment already started",
        )
        context, stages = digest(config), {}
    else:
        context, stages, records = readback(folder, "search" if phase == "confirm" else "confirm")
        require(environment == records["search"]["environment"], "different environment")
    write(folder / f"{phase}.start", encode(dict(context=context, environment=environment)))
    invocation = str(time.time_ns())
    index = folder / "attempts" / phase
    preprocessing = {}
    rows = {}

    def perform():
        _, setup = meter(prepare)
        batch = []
        previous = None
        for key in CASES:
            name, block = key.split("/")
            if name != previous:

                def process():
                    src = data(name, through=through)
                    return [Regressor(src, k) for k in kinds], src[-1]

                (nets, sizes), preprocessing[name] = meter(process)
                previous = name
            dest = folder / "parts" / phase / (key + ".json.gz")
            if not dest.exists():
                token = str(time.time_ns())
                write(
                    index / (token + ".start"),
                    encode(dict(key=key, context=context, units=allow, phase=phase)),
                )
                if phase == "search":
                    payload, cost = meter(lambda: search(nets[0], name, int(block)))
                else:
                    case = stages["search"][key]
                    require(sizes == case["splits"], "partitions changed")
                    if phase == "confirm":
                        payload, cost = meter(lambda: assess(case, networks=nets))
                    else:
                        payload, cost = meter(
                            lambda: long_runs(case, stages["confirm"][key], network=nets[0])
                        )
                payload.update(
                    attempt=token,
                    invocation=invocation,
                    meter=cost,
                    splits=sizes,
                    scales=[n.scale for n in nets],
                )
                row = dict(context=context, key=key, data=payload, sha=digest(payload))
                write(dest, gzip.compress(encode(row), mtime=0))
            row = json.loads(gzip.decompress(dest.read_bytes()))
            require(
                row["context"] == context
                and row["key"] == key
                and row["sha"] == digest(row["data"]),
                "corrupt follow-up receipt",
            )
            rows[key] = row["data"]
            batch.append(row)
            if len(batch) % 4 == 0:
                print(phase, len(batch), name, flush=True)
        require(binding() == config, "follow-up source drift")
        intents = attempts(folder, phase)
        bill = account(phase, context, rows, intents)
        return dict(
            setup=setup,
            invocation=invocation,
            preprocessing=preprocessing,
            environment=environment,
            context=context,
            intents=intents,
            bill=bill,
            archive=bundle(folder, phase, batch),
        )

    receipt, cost = meter(perform)
    if phase == "search":
        receipt["binding"] = config
    receipt["phase_cost"] = cost
    receipt["checksum"] = digest(receipt)
    write(target, encode(receipt))


def recovered_cost(meta, rows):
    """Only earlier settled rows are additive to the final invocation's meter."""
    prior = [r["meter"] for r in rows.values() if r["invocation"] != meta["invocation"]]
    last = meta["phase_cost"]
    sums = {}
    for field in last:
        values = [r[field] for r in prior]
        sums[field] = (
            max([last[field], *values]) if field == "rss_high_water" else last[field] + sum(values)
        )
    return {
        "measured": sums,
        "last_invocation": last,
        "earlier_rows": len(prior),
        "earlier_intervals_unknown": bool(prior or meta["bill"]["interrupted"]),
    }


def report(stages, records):
    result = summary(stages["search"], stages["confirm"], stages["long"])
    for phase, meta in records.items():
        require(
            meta["bill"]["completed_units"] == sum(total(x, phase) for x in stages[phase].values()),
            "inconsistent physical total",
        )
    result["bill"] = {
        "per_policy_slate": BILL,
        "all_consumers": BILL * len(CASES) * len(METHODS) * len(MODES),
        "phases": {p: meta["bill"] for p, meta in records.items()},
        "physical_units": sum(meta["bill"]["charged_units"] for meta in records.values()),
        "phase_costs": {p: recovered_cost(meta, stages[p]) for p, meta in records.items()},
    }
    return result


def sampled(stages):
    """Check a predetermined slate and trial per dataset, irrespective of success."""
    result = {}
    prepare()
    for key, case in stages["search"].items():
        name, block = key.split("/")
        if block != "0":
            continue
        i = case["arms"]["exchange"]["order"][0]
        src = data(name, through=4)
        small, large, extended = [Regressor(src, k) for k in ("original", "expanded", "long")]
        gate = stages["confirm"][key]
        end = stages["long"][key]
        require(
            gate["scales"] == [small.scale, large.scale] and end["scales"] == [extended.scale],
            "recomputed target scale changed",
        )
        hashes = []
        for trial in (-1, i):
            recipe = BASE if trial == -1 else case["starts"][0]["recipes"][trial]
            for j, seed in enumerate(case["seeds"] + case["extra"]):
                if j < 10:
                    net = (small, large)[j % 2]
                    old = gate["fits"][f"{trial}/{j}"]
                else:
                    net = extended
                    old = end["fits"][str(trial)][j - 10]
                receipt, _ = net.confirm(recipe, seed)
                require(
                    old["state"] == receipt["state"]
                    and all(abs(old[k] - receipt[k]) < 1e-9 for k in ("score", "reference")),
                    "refit changed",
                )
                hashes.append(receipt["state"])
        result[key] = {"trial": i, "states": digest(hashes), "pairs": len(hashes) // 2}
        print(key, i, "matched", len(hashes), "states", flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=(*STAGES, "verify", "refit"))
    phase = parser.parse_args().phase
    if phase in ("verify", "refit"):
        _, stages, records = readback(PUBLIC, "long")
        table = report(stages, records)
        require(encode(table) == (PUBLIC / "results.json").read_bytes(), "analysis mismatch")
        if phase == "refit":
            sample, cost = meter(lambda: sampled(stages))
            print("refit", len(sample) * 1536, "units", digest(sample), cost)
        print("replayed", table["bill"], "primary", table["primary"])
        return
    with exclusive(LOCAL):
        stage(phase, LOCAL)
        seal, stages, records = readback(LOCAL, phase)
        print("verified", phase, seal, records[phase]["bill"], flush=True)
        if phase == "long":
            table = report(stages, records)
            write(LOCAL / "results.json", encode(table))
            print("primary", table["primary"], flush=True)


if __name__ == "__main__":
    main()
