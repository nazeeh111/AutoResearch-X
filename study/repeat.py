"""Match funded decisions and measurements across runs, keeping their costs separate."""

import argparse
import gzip
import json
import sys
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


def principal(folder, *, check_reports=False):
    gate.barrier(folder)
    if check_reports:
        from study.tables import checks

        for name, expected in checks(folder).items():
            verify_result(folder, name, expected)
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


def regression(folder, *, check_reports=False):
    _, parts, receipts = readback(folder, "long")
    if check_reports:
        from study.refill_runs import report
        from study.reservations import analyze

        verify_result(folder, "results.json", encode(report(parts, receipts)))
        verify_result(folder, "sensitivity.json", encode(analyze(parts)))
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


def verify_result(folder, name, expected):
    require((folder / name).read_bytes() == expected, "changed derived result " + name)


def proxy_panel(folder):
    """Replay the sequential selectors and reconcile their decisions at the trial level."""
    from study import openers
    from study.boundary_report import report
    from study.boundary_runs import PUBLIC, chain

    openers.run(folder, "verify" if folder == PUBLIC else "compare")
    stages, charges = chain(folder)
    result = report(stages, charges)
    verify_result(folder, "results.json", encode(result))
    layers = {}
    for phase, rows in stages.items():
        layers[phase] = fingerprint(
            {
                k: {f: v for f, v in row.items() if f not in ("planning", "assessment")}
                for k, row in rows.items()
            }
        )

    def load_policy(name):
        saved = json.loads(gzip.decompress((folder / (name + ".json.gz")).read_bytes()))
        charges[name] = saved["times"]["launch"]
        return saved["data"]

    choices, scores = load_policy("choices"), load_policy("opponents")
    layers["grid"] = {"calibration": digest(choices["grid"])}
    layers["selectors"] = {k: digest(v) for k, v in choices["proposals"].items()}
    layers["selection paths"] = {k: digest(v) for k, v in scores["traces"].items()}
    layers["selector contrasts"] = {k: digest(v) for k, v in scores["comparisons"].items()}
    layers["registered contrasts"] = {
        k: digest(v) for field in ("primary", "secondary") for k, v in result[field].items()
    }
    return layers, charges


def collect(base=None, *, complete=False):
    public = STUDY / "results"
    data = {}
    costs = {}

    def add(label, panel):
        records, costs[label] = panel
        require(data.keys().isdisjoint(records), "duplicate comparison layer")
        data.update(records)
        print(label, "checked", flush=True)

    root = base or public
    add("primary", principal(base / "run" if base else public, check_reports=complete))
    add("regression", regression(root / "refill", check_reports=complete))
    add("decoder", language(root / "decoders"))
    if complete:
        add("boundary", proxy_panel(root / "boundary"))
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


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    prog = "./reproduce compare" if "--complete" in argv else "./reproduce exchange --compare"
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("--work", type=Path, default=WORK, help="fresh run's work/v2 folder")
    parser.add_argument("--out", type=Path, help="optional new file for matched digests and costs")
    parser.add_argument("--complete", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if not (args.work / "decoders" / "confirm.json.gz").is_file() or (
        args.complete and not (args.work / "boundary" / "opponents.json.gz").is_file()
    ):
        parser.error(f"incomplete run at {args.work}. Finish ./reproduce all or set --work PATH")
    # Identical archives indicate reuse of the same timed receipts. Distinct
    # hashes can rule out a simple copy but cannot prove independent execution.
    public = STUDY / "results"
    seals = [("run", "freeze.json"), ("refill", "seal.json"), ("decoders", "search.json.gz")]
    if args.complete:
        seals.extend(("boundary", n + ".json") for n in ("history", "screen", "exam"))
    for src, name in seals:
        original = public if src == "run" else public / src
        require(
            (original / name).read_bytes() != (args.work / src / name).read_bytes(),
            "same timed receipts",
        )
    if args.complete:
        from scripts.prepare import archive

        archive()
    a, physical = collect(complete=args.complete)
    b, costs = collect(args.work, complete=args.complete)
    matches = reconcile(a, b)
    if args.complete:
        released_layers = {
            **read(public / "repeat.json")["matches"],
            **read(public / "boundary/repeat.json")["matches"],
        }
        require(matches == released_layers, "repeat differs from the published digest manifests")
    if args.out:
        write(args.out, encode({"matches": matches, "original": physical, "repeat": costs}))
    print(f"All {len(matches)} groups of records match. Host times are reported separately.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as error:
        raise SystemExit(f"Comparison failed. {error}") from error
