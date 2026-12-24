"""Generate numeric tables from public receipts, including intervals crossing zero."""

import argparse
import csv
import gzip
import json
from pathlib import Path
from statistics import fmean

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / "study/results"


def read(name):
    raw = (RESULTS / name).read_bytes()
    return json.loads(gzip.decompress(raw) if name.endswith(".gz") else raw)


def table(name):
    with (RESULTS / name).open(newline="") as f:
        return list(csv.DictReader(f))


def contrast_plot(panels, labels, unit=93, center=170, ticks=(-0.5, 0, 0.5, 1.0)):
    """Typeset an interval plot on one numerical axis with no graphics dependency."""

    def pos(x):
        return center + unit * x

    def put(x, y, item, align="l"):
        return rf"\put({x:.2f},{y:.2f}){{\makebox(0,0)[{align}]{{{item}}}}}"

    def number(v):
        return f"{v:+.3f}" if v else "0"

    h = 18 + sum(22 + 15 * len(items) for title, items in panels)
    lines = [r"\setlength{\unitlength}{1pt}", rf"\begin{{picture}}(430,{h})"]
    for tick in ticks:
        lines.append(
            rf"\put({pos(tick):.1f},15){{\color{{{'neutral' if not tick else 'rulegrey'}}}\rule{{0.45pt}}{{{h - 32}pt}}}}"
        )
        lines.append(put(pos(tick), 5, rf"\scriptsize ${tick:g}$", "c"))
    y = h - 9
    for j, (title, items) in enumerate(panels):
        lines.append(put(0, y, r"\bfseries " + title))
        if j == 0:
            lines.append(put(430, y, r"\footnotesize Difference and band", "r"))
        for label, row in items.items():
            y -= 15
            a, b = row["simultaneous"]
            d = row["delta"]
            left, right = pos(a), pos(b)
            assert 103 < left < right < 320 and a <= d <= b
            color = "positive" if a > 0 else "negative" if b < 0 else "ink"
            lines.append(put(0, y, r"\footnotesize " + labels[label]))
            lines.append(
                rf"\put({left:.2f},{y - 0.44:.2f}){{\color{{{color}}}\rule{{{right - left:.2f}pt}}{{.88pt}}}}"
            )
            for x in (left, right):
                lines.append(
                    rf"\put({x:.2f},{y - 1.9:.2f}){{\color{{{color}}}\rule{{.65pt}}{{3.8pt}}}}"
                )
            lines.append(
                rf"\put({pos(d) - 2.3:.2f},{y - 2.3:.2f}){{\color{{{color}}}\rule{{4.6pt}}{{4.6pt}}}}"
            )
            lines.append(put(345, y, rf"\footnotesize ${number(d)}$", "r"))
            lines.append(put(430, y, rf"\footnotesize $[{number(a)}, {number(b)}]$", "r"))
        y -= 22
    return "\n".join([*lines, r"\end{picture}"])


CONTROLS = {
    "exchange": "Exchange",
    "fixed-3": "Fixed, three",
    "fixed-4": "Fixed, four",
    "fixed-5": "Fixed, five",
    "fixed-6": "Fixed, six",
    "fixed-7": "Fixed, seven",
    "mix": "Depth mixture",
    "no-reentry": "No reentry",
    "no-turnover": "No turnover",
    "random-audit": "Random challenge",
    "halving": "Halving",
    "tuned": "Tuned halving",
    "narrow": "Narrow screen",
    "one-epoch": "One epoch",
    "three-epoch": "Three epochs",
    "early-six": "Early six",
    "point-3": "Current, three",
    "point-4": "Current, four",
    "point-5": "Current, five",
    "point-6": "Current, six",
    "slope": "Extrapolation",
    "trees-3": "Trees, three",
    "trees-4": "Trees, four",
    "trees-5": "Trees, five",
    "trees-6": "Trees, six",
    "trees-7": "Trees, seven",
    "curves": "Curves alone",
    "best": "Best-arm model",
    "priced": "Price adjustment",
    "wide": "Wide screen",
}


def matrix(rows):
    return (" " + r"\\" + "\n").join(" & ".join(row) for row in rows)


def primary():
    data = read("statistics.json")
    chart = []
    for panel, title, names in [
        (
            "lc",
            "LCBench",
            ("halving", "tuned", "point-6", "curves", "fixed-6", "trees-6", "no-reentry", "mix"),
        ),
        (
            "fresh",
            "Fresh classifiers",
            ("halving", "point-6", "fixed-5", "no-turnover", "random-audit", "mix"),
        ),
    ]:
        chart.append((title, {k: data[panel]["comparisons"][k] for k in names}))
    order = ["lc", "nas", "fresh"]
    assert set(CONTROLS) == set.union(*(set(data[p]["means"]) for p in order))
    rows = []
    for arm, label in CONTROLS.items():
        row = [label]
        for p in order:
            d = data[p]["means"].get(arm)
            row += (
                ["--", "--"]
                if not d
                else [f"{d['hits']:.3f}", f"{100 * d['any']:.1f}" if "any" in d else "--"]
            )
        rows.append(row)
    return {"contrasts.tex": contrast_plot(chart, CONTROLS), "controls.tex": matrix(rows)}


ORDER = ("lc", "nas", "fresh")
PANEL = {"lc": "LCBench", "nas": "Architecture", "fresh": "Classifiers"}


def diagnostics():
    opportunity = table("opportunity.csv")
    rev = read("reversals.json")
    audit = read("census-results.json")
    stopping = read("continuation-results.json")
    costs = table("methods.csv")
    deadlines = read("deadlines.json")
    assert audit["census"] == rev["fresh"]
    gaps = []
    reversal = []
    option = []
    for p in ORDER:
        taskwise = [r for r in opportunity if r["panel"] == p]
        values = [
            fmean(float(r[f]) for r in taskwise)
            for f in ("available", "above_capacity", "ranking_gap", "timing_gap", "found")
        ]
        assert abs(values[0] - sum(values[1:])) < 1e-7
        gaps.append([PANEL[p], *(f"{x:.3f}" for x in values)])
        g = rev[p]["total"]
        comparable = g["pairs"] - g["tied"]
        reversal.append(
            [
                PANEL[p],
                f"{comparable:,}",
                f"{100 * g['reversed'] / comparable:.1f}",
                f"{g['hit_pairs']:,}",
                f"{100 * g['discordant_hits'] / g['hit_pairs']:.1f}",
                f"{g['eligible']:,}",
                f"{g['unseen_by_all']:,}",
            ]
        )
        y = stopping[p]
        option.append(
            [
                PANEL[p],
                *[
                    f"{y['means'][k]:.3f}"
                    for k in ("exchange", "one-step", "least-squares", "backward")
                ],
                str(y["changed"]),
            ]
        )
    risk = []
    for n, label in (
        ("keep", "Retain"),
        ("uniform", "Uniform"),
        ("entropy", "Softmax"),
        ("constrained", "Constrained"),
    ):
        t = audit["means"][n]
        risk.append(
            [
                label,
                f"{100 * t['audit_chance']:.1f}",
                *(f"{t[f]:.3f}" for f in ("rescued", "displaced", "expected", "realized")),
                f"{t['variance']:.3f}" if "variance" in t else "--",
            ]
        )
    clock = []
    new = []
    for k in (
        "exchange",
        "halving",
        "fixed-5",
        "fixed-6",
        "trees-6",
        "trees-7",
        "no-reentry",
        "priced",
        "point-6",
    ):
        data = {r["panel"]: r for r in costs if r["method"] == k}
        if "lc" in data:
            lc = data["lc"]
            times = [deadlines["profiles"][scale][k]["hits"] for scale in ("0.5", "1.0", "2.0")]
            clock.append(
                [
                    CONTROLS[k],
                    f"{float(lc['hits_per_logged_hour']):.2f}",
                    f"{float(lc['logged_restricted_s']):,.0f}",
                    *(f"{x:.3f}" for x in times),
                ]
            )
        if "fresh" in data:
            c = data["fresh"]
            new.append(
                [
                    CONTROLS[k],
                    f"{float(c['retained_loss']):.3f}",
                    f"{100 * float(c['relative_gain']):.1f}",
                    *(
                        f"{float(c[name]):.2f}"
                        for name in ("cpu_s", "wall_s", "restricted_wall_s", "hits_per_cpu_s")
                    ),
                ]
            )
    return {
        name + ".tex": matrix(rows)
        for name, rows in (
            ("reversals", reversal),
            ("opportunity", gaps),
            ("backward", option),
            ("sampling", risk),
            ("deadlines", clock),
            ("timing", new),
        )
    }


# The text files include only generated tables and ordinary TeX commands.
def followup():
    results = read("refill/results.json")
    secondary = read("refill/sensitivity.json")
    methods = results["means"]
    assert (
        results["both"] == secondary["both"]
        and results["long_pass"] == secondary["both"] + secondary["long_only"]
    )
    assert len(results["comparisons"]) == 16
    assert all(
        c["simultaneous"][0] <= 0 <= c["simultaneous"][1] for c in results["comparisons"].values()
    )
    rows = []
    keys = ("complete", "reclaim", "two", "random")
    for name, label in CONTROLS.items():
        if name not in methods:
            continue
        d = methods[name]
        rows.append(
            [
                label,
                *[f"{d[m]['hits']:.3f}" for m in keys],
                str(d["complete"]["pooled_hits"]),
                str(d["reclaim"]["pooled_hits"]),
                f"{100 * d['reclaim']['any']:.1f}",
            ]
        )
    m = {
        key: {x: fmean(d[key][x] for d in methods.values()) for x in methods["exchange"][key]}
        for key in keys
    }
    assert abs(results["primary"]["delta"] - (m["reclaim"]["hits"] - m["complete"]["hits"])) < 1e-12
    rows.append(
        [
            r"\midrule Mean",
            *[f"{m[k]['hits']:.3f}" for k in keys],
            "--",
            "--",
            f"{100 * m['reclaim']['any']:.1f}",
        ]
    )
    changes = []
    for key, title in (
        ("conditional-minus-fixed_reserve", "Conditional vs. fixed reserve"),
        ("reversed-minus-conditional", "Reversed vs. conditional"),
        ("direct-minus-conditional", "Direct vs. conditional, late only"),
    ):
        diff = secondary["differences"][key]
        a, b = diff["simultaneous"]
        changes.append([title, f"${diff['delta']:+.3f}$", f"$[{a:+.3f}, {b:+.3f}]$"])
    v = results["primary"]
    delta = v["delta"]
    q = v["ci"]
    quantities = {
        "CompleteHits": m["complete"]["hits"],
        "ReassignedHits": m["reclaim"]["hits"],
        "QueueEffect": delta,
        "QueueLower": q[0],
        "QueueUpper": q[1],
        "ConditionalHits": secondary["means"]["conditional"],
        "DirectHits": secondary["means"]["direct"],
        "DirectComplete": secondary["means"]["direct_complete"],
        "DirectEarly": secondary["means"]["failed_early"],
    }
    return {"refill.tex": matrix(rows), "reserves.tex": matrix(changes)}, quantities


def applications():
    x = read("decoders/summary.json")
    labs = {
        k: CONTROLS[k]
        for k in ("exchange", "fixed-3", "fixed-4", "fixed-5", "fixed-6", "halving", "point-5")
    }
    labs["longer-5"] = "Double length, five"
    rows = []
    for k, title in labs.items():
        text = x["nanochat"]["policies"][k]
        circuit = x["rtl"]["policies"][k]
        assert text["work"] == circuit["work"] == 3542 and not circuit["hits"] and text["target"]
        rows.append(
            [
                title,
                str(len(text["hits"])),
                f"{text['quality']:.4f}",
                *(f"{text[f]:,.0f}" for f in ("restricted_s", "worker_and_controller_s")),
                "0",
                f"{circuit['worker_and_controller_s']:,.0f}",
            ]
        )
    return {"applications.tex": matrix(rows)}


def actual_costs():
    phases = read("repeat.json")

    def measured(consumption):
        def meter_value(x):
            return (x["wall_ns"] / 1e9, (x["cpu_ns"] + x["subprocess_cpu_ns"]) / 1e9)

        def total(a):
            return tuple(map(sum, zip(*a)))

        primary = consumption["primary"]
        decoder = consumption["decoder"]
        return [
            total(meter_value(x) for x in primary["phases"]),
            meter_value(primary["census"]),
            total(meter_value(x["timing"]["measured"]) for x in consumption["regression"].values()),
            *[
                (decoder[t]["wall_s"], decoder[t]["controller_s"] + decoder[t]["child_s"])
                for t in ("training", "confirmation")
            ],
            (decoder["audit"]["wall_s"], decoder["audit"]["cpu_s"]),
        ]

    labels = [
        "Primary, including calibration",
        "Classifier census",
        "Regression, three phases",
        "Decoder development",
        "Decoder confirmation",
        "Decoder consistency check",
    ]
    rows = []
    for label, a, b in zip(
        labels, measured(phases["original"]), measured(phases["repeat"]), strict=True
    ):
        rows.append([label, *(f"{v:,.1f}" for v in [*a, *b])])
    return {"physical.tex": matrix(rows)}


def values(extra):
    macros = [rf"\newcommand{{\{k}}}{{{v:.3f}}}" for k, v in extra.items()]
    s = read("statistics.json")
    lc, cl = s["lc"]["comparisons"]["halving"], s["fresh"]["comparisons"]["halving"]
    assert lc["simultaneous"][0] > 0 and cl["simultaneous"][0] < 0 < cl["simultaneous"][1]
    macros.extend(
        [
            rf"\newcommand{{\ArchiveEffect}}{{{lc['delta']:.2f}}}",
            rf"\newcommand{{\TrainingEffect}}{{{abs(cl['delta']):.2f}}}",
        ]
    )
    return "\n".join(macros)


BOUNDARY = {
    "veto": "Mandatory signal",
    "value": "Optional signal",
    "no-preview": "Never buy signal",
    "ranked": "Learned queue",
    "complete": "Complete tests",
    "probability": "Success probability",
    "current": "Current loss",
    "halving": "Halving",
    "random": "Random order",
    "early": "Early audit",
    "early-reuse": "Early with reuse",
    "uniform": "Uniform delayed",
    "unpriced": "Ignore fallback",
    "deferred": "Delayed audit",
}


def common_goal():
    data = read("boundary/results.json")
    other = read("boundary/opponents.json.gz")["data"]
    measured = read("boundary/repeat.json")
    forecasts = read("boundary/brier.json")
    policy = data["overall"]
    assert set(policy) == set(BOUNDARY) and data["bill"] == 2608
    assert len(data["secondary"]) == 23 and len(other["comparisons"]) == 36
    assert all(a <= 0 <= b for a, b in (v["simultaneous"] for v in other["comparisons"].values()))
    n = data["totals"]["cases"]
    assert n == 120 and data["logical"] == len(BOUNDARY) * n * data["bill"]
    rows = []
    for method, label in BOUNDARY.items():
        row = policy[method]
        if method in {"ranked", "early"}:
            label = r"\midrule " + label
        rows.append(
            [
                label,
                f"{row['hits']:.3f}",
                str(round(n * row["realized"])),
                f"{100 * row['any']:.1f}",
                f"{row['probes']:.2f}" if row["probes"] else "--",
                f"{row['occupied']:,.0f}",
                f"{row['restricted']:,.0f}",
                f"{100 * row['relative_gain']:.1f}",
                f"{row['cpu_s']:.3f}",
                f"{row['measured_s']:.2f}",
            ]
        )
    additional = []
    for name, label in (
        ("sample", "Sample"),
        ("greedy", "Greedy"),
        ("openevolve", "OpenEvolve"),
        ("tpe", "Tuned Parzen"),
    ):
        for close in ("current", "learned"):
            arm = name + "-" + close
            r = other["overall"][arm]
            difference = other["comparisons"]["value vs " + arm]
            a, b = difference["simultaneous"]
            assert abs(difference["delta"] - (policy["value"]["hits"] - r["hits"])) < 1e-12
            additional.append(
                [
                    label,
                    close,
                    f"{r['hits']:.3f}",
                    f"{100 * r['any']:.1f}",
                    f"{r['restricted']:,.0f}",
                    f"{100 * r['gain']:.1f}",
                    f"{r['measured_s']:.2f}",
                    f"${difference['delta']:+.3f}$",
                    f"$[{a:+.3f},{b:+.3f}]$",
                ]
            )
    brier = []
    for key, title in (("tables", "Tables"), ("series", "Series"), ("all", "Combined")):
        row = forecasts[key]
        brier.append(
            [
                title,
                f"{row['n']:,}",
                *[f"{row['brier'][k]:.4f}" for k in ("base", "sign", "prefix", "updated")],
            ]
        )

    def execution(which):
        r = measured[which]
        assert r["training_units"] == 2569056
        totals = r["elapsed"].values()
        x = [
            (v["wall_ns"] / 1e9, (v["cpu_ns"] + v["subprocess_cpu_ns"]) / 1e9)
            for v in (r["phases"][k] for k in ("history", "screen", "exam", "choices", "opponents"))
        ]
        x.append(
            (sum(v["wall_s"] for v in totals), sum(v["user_s"] + v["system_s"] for v in totals))
        )
        return x

    resources = []
    for label, a, b in zip(
        (
            "Historical bank",
            "Opening and planning",
            "Long assessment",
            "Sequential selection",
            "Selector scoring",
            r"\midrule Commands, end to end",
        ),
        execution("original"),
        execution("repeat"),
        strict=True,
    ):
        resources.append([label, *[f"{v:,.1f}" for v in (*a, *b)]])
    signal = data["primary"]["value vs veto"]
    audit = data["primary"]["deferred vs early-reuse"]
    assert signal["simultaneous"][0] > 0 and audit["simultaneous"][0] < 0 < audit["simultaneous"][1]
    macros = {
        "OptionalHits": policy["value"]["hits"],
        "MandatoryHits": policy["veto"]["hits"],
        "SignalDelta": signal["delta"],
        "SignalLow": signal["simultaneous"][0],
        "SignalHigh": signal["simultaneous"][1],
        "DelayDelta": audit["delta"],
        "DelayLow": audit["simultaneous"][0],
        "DelayHigh": audit["simultaneous"][1],
    }
    return {
        k + ".tex": matrix(x)
        for k, x in (
            ("signals", rows),
            ("selectors", additional),
            ("forecast", brier),
            ("execution", resources),
        )
    }, macros


WRITTEN = (
    "main",
    "decision",
    "theory",
    "implementation",
    "audit",
    "design",
    "findings",
    "replication",
    "assessment",
    "sequential",
    "outcomes",
    "models",
    "resources",
    "conclusion",
    "references",
)
GENERATED = (
    "values",
    "controls",
    "contrasts",
    "reversals",
    "opportunity",
    "backward",
    "sampling",
    "deadlines",
    "timing",
    "refill",
    "reserves",
    "applications",
    "physical",
    "signals",
    "selectors",
    "forecast",
    "execution",
)
ARTICLES = tuple(name + ".tex" for name in WRITTEN + GENERATED)


def generate(*, verify=False):
    regression, macros = followup()
    new, more = common_goal()
    items = {
        **primary(),
        **diagnostics(),
        **regression,
        **applications(),
        **actual_costs(),
        **new,
        "values.tex": values({**macros, **more}),
    }
    if set(items) != {k + ".tex" for k in GENERATED}:
        raise ValueError("unexpected generated input")
    for name, content in items.items():
        body = content.strip() + "\n"
        target = HERE / name
        if verify:
            if target.read_text() != body:
                raise ValueError("table differs from released measurements: " + name)
        else:
            target.write_text(body)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    generate(verify=parser.parse_args().verify)
