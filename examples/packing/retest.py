"""Demonstrate a real external evaluator against the public rescue ticket format.

Run with 'python -m examples.packing.retest'. The packer sees generated
streams. Only the trusted assessor sees final answers. The audit can resume.
"""

import argparse
from pathlib import Path

from arx.cli import execute, parser
from arx.common import atomic, check, digest, read, seed_of
from arx.contract import patch, snapshot
from arx.rescue_cli import replay
from arx.study import exclusive
from examples.packing.evaluate import measure
from examples.packing.second_look import HERE, proposals


def run(folder, *, freeze_only=False, verify=False, stop_on_first=False):
    cli = parser()

    def audit(*args):
        return execute(cli.parse_args(["rescue", *map(str, args)]))

    def bind(name, expected, kind=None):
        p = folder / name
        if not verify and not p.exists():
            atomic(p, expected)
        check(digest(read(p)) == digest(expected), "changed " + (kind or name))
        return p

    source = read(HERE / "plan.json")
    original = snapshot(source, HERE.parents[1])
    base = original["recipe"]
    trials = proposals(source, base)[:24]
    labels = [f"{s}-{i}" for i in range(3) for s in ("final", "transfer")]
    test = digest(
        [
            original["blob"],
            trials,
            digest((HERE / "evaluate.py").read_bytes()),
            "packing-retest-v1",
            48,
        ]
    )

    def score(recipe, label, length=48):
        return measure(
            dict(
                recipe=recipe,
                split=label.split("-")[0],
                seed=seed_of(test, label),
                start=0,
                end=length,
            )
        )

    # Two items of evidence per candidate here are two entire development streams.
    dev = [score(base, "dev", 2) for _ in range(2)]
    check(dev[0] == dev[1], "baseline mismatch")
    losses = [score(r, "dev", 2) for r in trials]
    bind("screen.json", dict(loss=losses, baseline=dev, recipes=trials))
    ids = [str(i) for i in sorted(range(24), key=losses.__getitem__)[4:]]
    pool = bind("priority.json", ids)
    rule = dict(checks=labels, direction="min", relative=0.01, test=test)
    spec = bind("test.json", rule)
    store = folder / "audit"
    if not store.exists() and not verify:
        mode = ["--stop-on-first"] if stop_on_first else []
        audit("plan", pool, "--misses", 1, "--rule", spec, "--out", store, *mode)
    report = audit("status", store)
    stored = read(store / "audit.json")
    plan = stored["plan"]
    check(not stop_on_first or plan.get("stop_on_first"), "cannot change a frozen stopping rule")
    check(
        plan["ids"] == ids
        and plan["rule"] == rule
        and plan["design"]["budget"] == 73
        and plan["design"]["misses"] == 1
        and plan["design"]["risk"] == "1/20",
        "unexpected audit",
    )
    bind("freeze.json", {"seal": report["seal"]})
    if freeze_only and not stored["receipts"]:
        return report

    # A cached value can have the right ticket and the wrong score. This
    # local, deterministic example regenerates its evidence before trusting it.
    references = {label: score(base, label) for label in labels}
    bind("baseline.json", references)

    def response(job):
        label = job["check"]
        return dict(
            ticket=job["ticket"],
            baseline=references[label],
            candidate=score(trials[int(job["trial"])], label),
        )

    # Validate the committed prefix on normal resume too. A verification
    # rerun never buys a new ticket or modifies the archived journal.
    journal = dict(plan=plan, receipts=[], head=digest(plan))
    result = replay(journal)
    for entry in stored["receipts"]:
        expected = response(result["next"])
        check(entry == expected, "committed measurement differs")
        result = replay(journal, expected)
    check(result == report, "recomputed verdict differs")
    if freeze_only:
        return report
    if not verify:
        while report["state"] == "waiting":
            job = report["next"]
            receipt = bind(job["ticket"] + ".json", response(job), "receipt for " + job["trial"])
            report = audit("record", store, receipt)
    check(report["state"] in ("complete", "target_met"), "incomplete assessment")
    bind("verdict.json", report)
    for name in report["qualified"]:
        dest = folder / (name + ".patch")
        body = patch(source, original, trials[int(name)]).encode()
        if not verify and not dest.exists():
            atomic(dest, body)
        check(dest.read_bytes() == body, "patch drift")
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/retest"))
    cli.add_argument("--stop-on-first", action="store_true", help="freeze a one-patch search")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--freeze-only", action="store_true")
    mode.add_argument("--verify", action="store_true", help="rerun every measured stream")
    args = cli.parse_args()
    if args.verify:
        result = run(args.out, verify=True, stop_on_first=args.stop_on_first)
    else:
        with exclusive(args.out):
            result = run(args.out, freeze_only=args.freeze_only, stop_on_first=args.stop_on_first)
    print("Seal", result["seal"])
    print("20 rejects · 6 checks each · 73 candidate checks reserved · 5% risk for one winner")
    if not args.freeze_only:
        print("Used", result["used"], "candidate checks. Each checks 48 generated streams.")
        print("Qualified", result["qualified"] or "none, retain first fit")
        if result["state"] == "target_met":
            print("Stopped after one patch. Untested trials", result["unresolved"])
        else:
            print("95% upper bound on unresolved winners", result["remaining_upper"])
