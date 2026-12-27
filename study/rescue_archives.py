"""Descriptive archive replay. Recreate short rankings from pinned metric columns."""

import argparse
import gzip
import json
from collections import defaultdict
from math import comb, fsum
from pathlib import Path
from statistics import fmean

from arx.common import digest, read
from arx.rescue import RescueDesign
from study.check import assess, require
from study.records import encode, frozen, released, write
from study.sequential_metrics import aggregate
from study.sources import STUDY, fetch, sha

SOURCE = STUDY / "results"
OUT = SOURCE / "rescue"
DESIGN = RescueDesign(20, 10, 5)
MIXTURES = {
    "uniform": ((0, 1),),
    "ranked": DESIGN.mixture,
    "fixed": ((3, 1),),
    "greedy": ((10, 1),),
}


def expected(values, mix):
    """Expected sum over a protected prefix plus a uniform sample."""
    return fsum(float(p) * (fsum(values[:h]) + (10 - h) * fmean(values[h:])) for h, p in mix)


def miss(values, mix):
    return fsum(
        float(p) * comb(20 - h - sum(values[h:]), 10 - h) / comb(20 - h, 10 - h)
        for h, p in mix
        if not any(values[:h])
    )


def rankings(scores, start):
    ids = range(start, start + 24)
    current = sorted(ids, key=lambda i: (-scores[i][1], i))[4:]
    slope = sorted(current, key=lambda i: (scores[i][0] - scores[i][1], i))
    return [current, slope]


def orders(row):
    val, slope = row
    return {"current": val, "slope": slope, "reverse": val[::-1]}


def strategies(row):
    yield "uniform", row[0], MIXTURES["uniform"]
    for name, order in orders(row).items():
        for method in ("ranked", "fixed", "greedy"):
            yield method + "-" + name, order, MIXTURES[method]


def project_orders():
    from study.calibrate import read as arrays
    from study.experiment import key, project
    from study.workloads import NAS, architecture, divided

    for source in ("lc", "reader", "nas"):
        fetch(source)
    project("search")
    seal, cases = frozen(SOURCE, STUDY / "models")
    ranks = {}
    # Retain only derived rankings and aggregate charges, never source tables.
    times = defaultdict(list)
    for name, ix, data in arrays("search"):
        for i, ids in enumerate(divided(name, len(data))[1]):
            tag = key("lc", name, i)
            require(cases[tag]["ids"] == [ix["ids"][j] for j in ids], "configuration drift")
            scores = data[ids, :2, 0].tolist()
            elapsed = data[ids, 1, 3].tolist()
            ranks[tag] = [rankings(scores, start) for start in (0, 24)]
            for start, row in zip((0, 24), ranks[tag], strict=True):
                total = fsum(elapsed[start : start + 24])
                times[name].append(
                    {
                        m: total - expected([elapsed[i] for i in order], mix)
                        for m, order, mix in strategies(row)
                    }
                )
    for name in NAS:
        data, _, _ = architecture(name)
        for i, ids in enumerate(divided(name, len(data))[1]):
            tag = key("nas", name, i)
            require(cases[tag]["ids"] == ids, "architecture drift")
            ranks[tag] = [rankings(data[ids, :2].tolist(), start) for start in (0, 24)]
    charges = {
        name: {m: fmean(x[m] for x in rows) for m in rows[0]} for name, rows in times.items()
    }
    return dict(freeze=seal, ranks=ranks, nonfinalist_seconds=charges)


def evaluate(plan):
    cases, terminal = released(SOURCE)
    require(plan["freeze"] == sha((SOURCE / "freeze.json").read_bytes()), "archive changed")
    archive = {k for k in cases if k.startswith(("lc/", "nas/"))}
    require(archive == plan["ranks"].keys() and len(archive) == 1414, "missing archive")
    tasks = {"lc": defaultdict(list), "nas": defaultdict(list)}
    for key in sorted(archive):
        suite, name, _ = key.split("/")
        outcome = terminal[key]
        hits = assess(cases[key], outcome)
        for start, row in zip((0, 24), plan["ranks"][key], strict=True):
            require(
                len(set(row[0])) == len(row[0]) == len(row[1]) == 20
                and set(row[0]) == set(row[1]) <= set(range(start, start + 24)),
                "bad ranking",
            )
            result = {}
            for m, order, mix in strategies(row):
                good = [i in hits for i in order]
                q = [outcome["endpoint"][i] for i in order]
                result[m] = dict(
                    hits=expected(good, mix), miss=miss(good, mix), quality=expected(q, mix) / 10
                )
                if suite == "lc":
                    result[m]["logged_seconds"] = plan["nonfinalist_seconds"][name][m] + expected(
                        [outcome["seconds"][i] for i in order], mix
                    )
            tasks[suite][name].append(result)
    result = {
        s: dict(slates=sum(map(len, rows.values())), **aggregate(rows)) for s, rows in tasks.items()
    }
    # One archive combines different accuracy scales and a negated language-model loss.
    for row in result["nas"]["overall"].values():
        del row["quality"]
    return result


def main():
    from study.experiment import meter

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "phase", choices=("project", "verify", "regenerate"), default="verify", nargs="?"
    )
    cli.add_argument("--out", type=Path, default=OUT)
    args = cli.parse_args()
    file = args.out / "archive-orders.json.gz"
    stats = args.out / "archives.json"
    if args.phase == "project":
        require(
            not args.out.resolve().is_relative_to(SOURCE.resolve()),
            "choose a private output folder",
        )
        require(not file.exists() and not stats.exists(), "projection already present")
        plan, projection = meter(project_orders)
        raw = gzip.compress(encode(plan), mtime=0)
        write(file, raw)
        report, timing = meter(lambda: evaluate(plan))
        write(
            stats,
            encode(dict(orders=sha(raw), projection=projection, replay=timing, report=report)),
        )
    raw = file.read_bytes()
    data = read(stats)
    require(sha(raw) == data["orders"], "changed projection")
    plan = json.loads(gzip.decompress(raw))
    if args.phase == "regenerate":
        require(digest(plan) == digest(project_orders()), "changed validation orders or charges")
    result = evaluate(plan)
    require(digest(result) == digest(data["report"]), "archive analysis changed")
    for suite, panel in result.items():
        print(suite, panel["slates"], len(panel["by_task"]), flush=True)
        for m, vals in panel["overall"].items():
            print(m, {k: round(x, 6) for k, x in vals.items()})


if __name__ == "__main__":
    main()
