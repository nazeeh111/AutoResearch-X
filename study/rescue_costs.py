"""Check the acquisition bills and compare a fresh repeat without equating its clocks."""

import argparse
from pathlib import Path

from arx.common import digest, read
from study.check import require
from study.rare import anchor
from study.records import load
from study.rescue_study import PUBLIC, fingerprint, identity

METRICS = ("training_ns", "evaluation_ns", "reference_ns", "cpu_ns", "reference_cpu_ns")
PANELS = {"rescue": (136, 96), "rare": (80, 192)}


def totals(rows, fields):
    return {k: sum(r[k] for r in rows) for k in fields}


def _charges(meta, rows, price, folder):
    """Match completed groups to their charges and price every remaining intent in full."""
    charges = dict(meta["attempts"])
    if folder is not None:
        require(folder.is_dir(), "missing charge journal")
        saved = {f.name: read(f) for f in folder.iterdir() if not f.name.startswith(".")}
        require(charges == saved, "changed charge journal")
    for key, row in rows.items():
        expected = [meta["context"], key, price]
        require(charges.pop(row["attempt"], None) == expected, "incorrect unit charge")
    if charges:
        require(folder is not None, "extra charges must be reported separately")
        valid = [[meta["context"], key, price] for key in rows]
        require(
            all(token.isdecimal() and value in valid for token, value in charges.items()),
            "invalid interrupted charge",
        )
    return len(charges) * price


def measure(name, path, *, local=False):
    groups, horizon = PANELS[name]
    extra = name == "rescue"
    filename = "analysis.json" if extra else "results.json"
    analysis = read(path / filename)
    report = analysis["report"]
    marks = report["fingerprints"]
    prices = {"screen": 26 * 8 + (24 * 24 if extra else 0), "exam": 25 * 6 * horizon}
    stages = {}
    interrupted = {}
    for j, stage in enumerate(("screen", "exam")):
        meta = read(path / (stage + ".json"))
        rows = dict(load(path, stage, meta["archive"], meta["context"]))
        require(len(rows) == groups, "missing groups")
        if j == 0:
            require(meta["context"] == (digest(identity()) if extra else anchor()), "protocol seal")
            screen = meta
            environment = meta["environment"]
        else:
            require(meta["environment"] == environment, "cross-environment repeat")
            context = (
                digest({"freeze": digest(screen), "source": identity()})
                if extra
                else digest(screen)
            )
            require(
                meta["context"] == context and analysis["exam"] == digest(meta), "assessment seal"
            )
        directory = path / ("attempts" if extra else "intents") / stage
        interrupted[stage] = _charges(meta, rows, prices[stage], directory if local else None)
        mark = fingerprint(rows)
        require(mark == marks[stage if extra else j], "changed measurements")
        stages[stage] = {
            "archive": meta["archive"],
            "fingerprint": mark,
            "charged_units": len(rows) * prices[stage],
            "attempts": len(rows),
            **{k: meta[k] for k in ("fit", "setup", "elapsed")},
        }
        if interrupted[stage]:
            # The outer timers restart on resume. Only the completed group meters span entries.
            stages[stage]["last_invocation"] = {
                k: stages[stage].pop(k) for k in ("fit", "setup", "elapsed")
            }
            stages[stage]["completed_groups"] = totals(
                [r["meter"] for r in rows.values()], ("wall_ns", "cpu_ns", "subprocess_cpu_ns")
            )
        if j == 0:
            clocks = [r["screen"]["timing"] if extra else r["timing"] for r in rows.values()]
            stages[stage]["training_and_validation"] = totals(clocks, METRICS[:2])
            stages[stage]["planning"] = totals(
                [r["planning"] for r in rows.values()], ("wall_ns", "cpu_ns")
            )
            if extra:
                retests = [v for r in rows.values() for v in r["screen"]["retest"]]
                require(len(retests) == 24 * groups, "missing second screens")
                stages[stage]["second_screen"] = totals(retests, METRICS)
        else:
            fits = [v for r in rows.values() for t in r["exam"] for v in t]
            require(len(fits) == 150 * groups, "incomplete long fits")
            stages[stage]["long_fits"] = totals(fits, METRICS)
    if not extra:
        # Per-policy estimates use the measured per-cell clocks of this specific run.
        for summary in [report["overall"], *report["by_task"].values()]:
            for method in summary.values():
                method.pop("candidate_cpu_s")
    result = dict(
        environment=environment,
        analysis=analysis["analysis"],
        stages=stages,
        report_sha256=digest(report),
        units=sum(v["charged_units"] for v in stages.values()),
    )
    if local:
        # "units" compares the same completed groups as the published bill.
        result.update(
            interrupted=interrupted, total_units=result["units"] + sum(interrupted.values())
        )
    return result


def compare(a, b):
    for key in ("environment", "report_sha256", "units"):
        require(a[key] == b[key], f"repeat changed {key}")
    for phase in ("screen", "exam"):
        x, y = a["stages"][phase], b["stages"][phase]
        require(x["archive"] != y["archive"], "identical timed archive")
        for key in ("fingerprint", "charged_units", "attempts"):
            require(x[key] == y[key], f"repeat changed {phase} {key}")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--local", type=Path, help="also compare freshly trained work/v3 folders")
    cli.add_argument("--panel", choices=PANELS, help="check only one training study")
    args = cli.parse_args()
    bills = read(PUBLIC / "repeat.json")
    for name in [args.panel] if args.panel else PANELS:
        public = measure(name, PUBLIC if name == "rescue" else PUBLIC / "rare")
        require(public == bills[name]["original"], "reported acquisition bill changed")
        compare(public, bills[name]["repeat"])
        print(name, public["units"], "published training units per run", public["report_sha256"])
        if args.local:
            repeat = measure(name, args.local / name, local=True)
            compare(public, repeat)
            print(
                name,
                repeat["total_units"],
                "local units charged including interrupted work",
                repeat["interrupted"],
            )
            if any(repeat["interrupted"].values()):
                print("Interrupted work is charged in full. Total elapsed time is unavailable.")


if __name__ == "__main__":
    main()
