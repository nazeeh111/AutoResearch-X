"""Direction-aware tables for the two immutable analysis archives.

The raw bootstrap helper labels positive differences as 'better' for every
endpoint. Recompute directions from individual task scores. Keep all signed
contrasts and distinguish primary intervals from simultaneous bands.
"""

import argparse
import csv
import io
from math import isclose
from statistics import fmean

from arx.common import read
from study.check import require
from study.records import write
from study.sources import STUDY

ROOT = STUDY / "results/rescue"


def comparisons(report, rare=False):
    method = "sequential" if rare else "ranked"
    fields = {"target_units": report["comparisons"]} if rare else report["comparisons"]
    for field, controls in fields.items():
        direction = -1 if field == "target_units" else 1
        for control, values in controls.items():
            deltas = [x[method][field] - x[control][field] for x in report["by_task"].values()]
            require(
                isclose(values["delta"], fmean(deltas), rel_tol=1e-10, abs_tol=1e-10),
                "inconsistent task contrast",
            )
            better = sum(d * direction > 1e-12 for d in deltas)
            worse = sum(d * direction < -1e-12 for d in deltas)
            primary = control == "uniform" and field == ("target_units" if rare else "sample")
            if primary:
                require(
                    values["ci"] == report["primary"]["ci"]
                    and values["delta"] == report["primary"]["delta"],
                    "inconsistent primary",
                )
            yield dict(
                method=method,
                control=control,
                endpoint=field,
                primary=int(primary),
                better="lower" if direction < 0 else "higher",
                delta=values["delta"],
                percentile_low=values["ci"][0],
                percentile_high=values["ci"][1],
                simultaneous_low=values["simultaneous"][0],
                simultaneous_high=values["simultaneous"][1],
                family_size=len(controls),
                better_tasks=better,
                worse_tasks=worse,
                ties=len(deltas) - better - worse,
            )


def table(rare=False):
    path = ROOT / ("rare/results.json" if rare else "analysis.json")
    rows = list(comparisons(read(path)["report"], rare))
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--rare", action="store_true", help="single-winner experiment")
    cli.add_argument("--save", action="store_true", help="create a missing table")
    args = cli.parse_args()
    target = (ROOT / "rare" if args.rare else ROOT) / "comparisons.csv"
    data = table(args.rare)
    if args.save:
        write(target, data)
    require(target.read_bytes() == data, "published comparison table changed")
    print("Verified", target.relative_to(STUDY.parent))
    for r in csv.DictReader(io.StringIO(data.decode())):
        if int(r["primary"]):
            print(r["endpoint"], r["method"], "minus", r["control"], r["delta"])
            print("Primary 95% interval", r["percentile_low"], r["percentile_high"])
            print("Simultaneous 95% band", r["simultaneous_low"], r["simultaneous_high"])
            print(
                "Preferred direction",
                r["better"],
                "· tasks better, worse, tied",
                r["better_tasks"],
                r["worse_tasks"],
                r["ties"],
            )


if __name__ == "__main__":
    main()
