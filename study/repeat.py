"""Match funded decisions and measurements across runs, keeping their costs separate."""

import argparse
from pathlib import Path

from arx.common import digest, read
from study import decoders, gate
from study.census import verified
from study.check import require
from study.records import encode, load, released, write
from study.refill_runs import readback, recovered_cost
from study.sources import STUDY, WORK


def scientific(value):
    """Only host meters, invocation metadata and computer-specific prices vary.

    Keep archive time, credits, seed, score, state, action, result and ticket.
    In particular, an event's numeric 'measured' is the price the policy saw.
    """
    if isinstance(value, list):
        return [scientific(v) for v in value]
    if not isinstance(value, dict):
        return value
    out = {}
    for k, v in value.items():
        if k in {
            "meter",
            "attempt",
            "invocation",
            "queue_cost",
            "peak_rss_bytes",
            "wall_s",
        } or k.endswith("_ns"):
            continue
        if k == "measured" and isinstance(v, dict):
            continue
        if k == "cost" and isinstance(v, dict):
            v = {x: v[x] for x in ("usd", "calls", "attempts")}
        out[k] = scientific(v)
    return out


def fingerprint(rows):
    return {k: digest(scientific(v)) for k, v in rows.items()}


def principal(folder):
    gate.barrier(folder)
    decisions, outcomes = released(folder)
    _, draws, census = verified(folder)
    cont = read(folder / "continuation.json")
    extra = dict(load(folder, "continuation", cont["archive"], digest(cont["identity"])))
    require(
        not read(folder / "complete.json")["interrupted"]
        and not read(folder / "census.json")["incomplete"],
        "check interrupted jobs",
    )
    return {
        "primary": fingerprint(decisions),
        "outcomes": fingerprint(outcomes),
        "alternative_stops": fingerprint(extra),
        "audits": fingerprint(draws),
        "census": fingerprint(census),
        "priors": read(folder / "freeze.json")["identity"]["models"],
        "backward": fingerprint(read(folder / "continuation-models.json")),
        "registered": fingerprint(
            {
                n: read(folder / n)
                for n in (
                    "census-results.json",
                    "continuation-results.json",
                    "deadlines.json",
                    "historical.json",
                )
            }
        ),
    }, {
        "phases": read(folder / "resources.json")["phases"],
        "census": read(folder / "census.json")["cost"],
    }


def regression(folder):
    _, parts, receipts = readback(folder, "long")
    return {"regression_" + p: fingerprint(r) for p, r in parts.items()}, {
        p: {"timing": recovered_cost(v, parts[p]), "bill": v["bill"]} for p, v in receipts.items()
    }


def language(folder):
    search, h = decoders.run(folder, "search", True)
    result, _ = decoders.run(folder, "confirm", True)
    replay = read(folder / "replay.json")
    truth = read(folder / "targets.json")
    require(replay["search"] == truth["search"] == h, "unaligned replay")
    require(search["environment"] == result["environment"], "decoder environment drift")
    return {
        "decoder_training": fingerprint({j["id"]: j for j in search["jobs"]}),
        "decoder_confirmation": fingerprint({j["id"]: j for j in result["jobs"]}),
        "decoder_decisions": fingerprint(
            {
                k: [search[k], result[k], replay["replay"][k], truth["targets"][k]]
                for k in decoders.TASKS
            }
        ),
    }, {"training": search["meter"], "confirmation": result["meter"], "audit": replay["cost"]}


def collect(base=None):
    public = STUDY / "results"
    data = {}
    costs = {}
    for label, derive, src in (
        ("primary", principal, "run"),
        ("regression", regression, "refill"),
        ("decoder", language, "decoders"),
    ):
        root = base / src if base else (public if src == "run" else public / src)
        records, bill = derive(root)
        data.update(records)
        costs[label] = bill
        print(label, "checked", flush=True)
    return data, costs


def reconcile(a, b):
    require(set(a) == set(b), "missing comparison layer")
    manifest = {}
    for layer, x in a.items():
        y = b[layer]
        require(x.keys() == y.keys(), "incomplete repeat " + layer)
        mismatches = [k for k in x if x[k] != y[k]]
        require(not mismatches, f"repeat mismatch in {layer}, first IDs {mismatches[:5]}")
        manifest[layer] = {"rows": len(x), "digest": digest(x)}
        print(layer, len(x), manifest[layer]["digest"], flush=True)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=WORK, help="fresh run's work/v2 folder")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    # Identical archives indicate reuse of the same timed receipts. Distinct
    # hashes can rule out a simple copy but cannot prove independent execution.
    public = STUDY / "results"
    for src, name in (
        ("run", "freeze.json"),
        ("refill", "seal.json"),
        ("decoders", "search.json.gz"),
    ):
        original = public if src == "run" else public / src
        require(
            (original / name).read_bytes() != (args.work / src / name).read_bytes(),
            "same timed receipts",
        )
    a, physical = collect()
    b, costs = collect(args.work)
    report = {"matches": reconcile(a, b), "original": physical, "repeat": costs}
    if args.out:
        write(args.out, encode(report))
