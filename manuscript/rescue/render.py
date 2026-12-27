"""Rebuild the paper's numerical tables from frozen evidence and the audit solver."""

import argparse
import csv
import gzip
from pathlib import Path

from arx import RescueDesign, SequentialAudit
from arx.common import decode, read
from study.rescue_report import table

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "study/results/rescue"
ARTICLES = (
    "main.tex",
    "theorem.tex",
    "results.tex",
    "parallel.tex",
    "appendix.tex",
    "numbers.tex",
    "references.tex",
)


def rows(records):
    return "\n".join(" & ".join(map(str, r)) + r" \\" for r in records)


def differences(stats):
    """Task effect plot using standard LaTeX picture commands."""
    x = 182
    lines = [r"\setlength{\unitlength}{1pt}", r"\begin{picture}(428,244)"]

    def label(x, y, align, text):
        lines.append(rf"\put({x},{y}){{\makebox(0,0)[{align}]{{{text}}}}}")

    def rule(x, y, w, h, color):
        lines.append(rf"\put({x:.2f},{y:.2f}){{\color{{{color}}}\rule{{{w:.2f}pt}}{{{h:.2f}pt}}}}")

    label(2, 235, "l", r"\textbf{Table}")
    label(424, 235, "r", r"\textbf{Change}")
    for tick in (-1, 0, 1, 2, 3, 4):
        a = x + tick * 44
        label(a, 235, "", rf"${tick / 10:.1f}$")
        rule(a, 7, 0.6, 220, "neutral" if tick == 0 else "grid")
    for i, (key, r) in enumerate(stats["by_task"].items()):
        change = r["ranked"]["sample"] - r["uniform"]["sample"]
        y = 219 - 13 * i
        label(2, y, "l", key.replace("analcatdata_", "").replace("_", r"\_"))
        dx = change * 440
        if abs(dx) > 1e-9:
            rule(min(x, x + dx), y - 2.6, abs(dx), 5.2, "up" if dx > 0 else "down")
        else:
            rule(x - 1.5, y - 1.5, 3, 3, "neutral")
        label(424, y, "r", f"${change:+.3f}$" if abs(dx) > 1e-9 else "$0.000$")
    lines.append(r"\end{picture}")
    return "\n".join(lines)


def worker_plot(study):
    """Pair observed elapsed and process costs within table and method."""
    from collections import Counter
    from math import ceil, log2
    from statistics import median

    times = Counter()
    for row in study["rows"]:
        name = row["spec"]["key"].split("/")[0]
        for arm in ("fifo", "sync-fifo"):
            for field in ("wall_ns", "cpu_ns"):
                times[name, arm, field] += row["arms"][arm]["timer"][field]
    names = {x[0] for x in times}
    pairs = []
    for name in names:
        wall, cpu = [
            times[name, "fifo", key] / times[name, "sync-fifo", key]
            for key in ("wall_ns", "cpu_ns")
        ]
        pairs.append((wall, cpu, name))
    pairs.sort()
    if len(names) != 27 or median(p[0] for p in pairs) != study["summary"]["primary"]["median"]:
        raise ValueError("missing table or inconsistent worker ratio")
    radius = max(1, ceil(max(abs(log2(x)) for p in pairs for x in p[:2])))
    lines = [r"\setlength{\unitlength}{1pt}", r"\begin{picture}(428,306)"]

    def label(x, y, align, text):
        lines.append(rf"\put({x:.2f},{y:.2f}){{\makebox(0,0)[{align}]{{{text}}}}}")

    def mark(x, y, w, h, color):
        lines.append(rf"\put({x:.2f},{y:.2f}){{\color{{{color}}}\rule{{{w:.2f}pt}}{{{h:.2f}pt}}}}")

    label(2, 299, "l", r"\textbf{Table}")
    label(372, 299, "r", r"\textbf{Elapsed}")
    label(425, 299, "r", r"\textbf{CPU}")
    mid, scale = 221, 99 / radius
    for exp in range(-radius, radius + 1):
        x = mid + scale * exp
        label(x, 299, "", rf"${2**exp:g}\times$")
        mark(x, 6, 0.6, 284, "grid" if exp else "neutral")
    for j, (wall, cpu, name) in enumerate(pairs):
        y = 282 - 10.4 * j
        label(2, y, "l", name.removeprefix("analcatdata_").replace("_", r"\_"))
        a, b = mid + log2(wall) * scale, mid + log2(cpu) * scale
        mark(min(a, b), y - 0.4, abs(a - b), 0.8, "neutral")
        mark(a - 2.1, y - 2.1, 4.2, 4.2, "up" if wall < 1 else "down")
        mark(b - 0.7, y - 3.4, 1.4, 6.8, "ink")
        label(372, y, "r", f"${wall:.3f}$")
        label(425, y, "r", f"${cpu:.3f}$")
    lines.append(r"\end{picture}")
    return "\n".join(lines)


def values():
    out = []

    def put(key, v):
        out.append(r"\newcommand{\%s}{%s}" % (key, v))

    def contrast(prefix, rare=False):
        path = DATA / ("rare/comparisons.csv" if rare else "comparisons.csv")
        if path.read_bytes() != table(rare):
            raise ValueError("comparison table changed")
        with path.open() as f:
            records = list(csv.DictReader(f))
        row = next(r for r in records if int(r["primary"]))
        digits = 1 if rare else 3
        for title, key in (
            ("Effect", "delta"),
            ("Low", "percentile_low"),
            ("High", "percentile_high"),
            ("FamilyLow", "simultaneous_low"),
            ("FamilyHigh", "simultaneous_high"),
        ):
            put(prefix + title, f"{float(row[key]):.{digits}f}")
        return records

    def price(n, m):
        q = SequentialAudit(n, 6, m)
        b = RescueDesign(n, n, m)
        return (n, m, b.minimum * 6, q.minimum, q.protected, f"${float(q.lower_tail(m, 0)):.4f}$")

    put("Prices", rows(price(n, m) for n, m in ((20, 1), (20, 2), (20, 5), (102, 1), (102, 25))))
    stats = read(DATA / "analysis.json")["report"]
    d = read(DATA / "diagnostics.json")["report"]
    a = read(DATA / "archives.json")["report"]
    contrast("Batch")
    put("DifferencePlot", differences(stats))
    counts = stats["counts"]
    for name, key in (
        ("Accepted", "qualified"),
        ("Missed", "missed"),
        ("Transfers", "lost_transfer"),
        ("Ordinary", "ordinary"),
        ("Harmed", "worse_on_transfer_mean"),
        ("Reversed", "reversed"),
        ("Comparable", "pairs"),
    ):
        put(name, f"{counts[key]:,}")
    put("CrossRate", f"{counts['reversed'] / counts['pairs']:.1%}".replace("%", r"\%"))
    put(
        "NoWinner",
        len(stats["traces"]) - sum(row["n"] for row in d["diagnostics"]["nonempty"].values()),
    )
    methods = {
        "ranked": "Ranked history",
        "uniform": "Uniform",
        "fixed": "Protect three",
        "either": "Greedy or uniform",
        "current": "Validation",
        "slope": "Slope",
        "retest": "Second screen",
        "greedy": "Greedy history",
        "greedy-current": "Greedy validation",
        "greedy-slope": "Greedy slope",
        "greedy-retest": "Greedy second screen",
    }

    def batch():
        for k, label in methods.items():
            v = stats["overall"][k]
            yield (
                label,
                *(f"{v[x]:.3f}" for x in ("sample", "hits", "any")),
                f"{v['target_units']:,.0f}",
            )

    put("BatchRows", rows(batch()))

    def seq():
        for b in ("33", "36", "48", "54", "60"):
            r = d["sequential"][b]
            o = r["overall"]
            yield (
                b,
                r["design"]["protected"],
                f"{r['bill']:,}",
                *(
                    f"{o[m]['hits']:.3f}"
                    for m in ("sequential", "uniform", "reverse", "greedy", "fixed")
                ),
            )

    put("SequenceRows", rows(seq()))

    def archived():
        for k, label in (
            ("uniform", "Uniform"),
            ("ranked-current", "Ranked validation"),
            ("ranked-slope", "Ranked slope"),
            ("greedy-current", "Greedy validation"),
            ("greedy-slope", "Greedy slope"),
            ("ranked-reverse", "Ranked reverse"),
            ("greedy-reverse", "Greedy reverse"),
        ):
            lc, na = (a[s]["overall"][k] for s in ("lc", "nas"))
            yield (label, f"{lc['hits']:.3f}", f"{lc['logged_seconds']:,.0f}", f"{na['hits']:.3f}")

    put("ArchiveRows", rows(archived()))
    funding = read(DATA / "funded.json")
    for label, key in (("First", "first"), ("Second", "second")):
        m = funding[key]["overall"]
        put(label + "Delay", f"{m['history'] - m['draw']:+.3f}")
        put(label + "Steps", f"{m['barrier_4']:.2f} to {m['async_4']:.2f}")
    pilot = decode(gzip.decompress((DATA / "workers.json.gz").read_bytes()))["summary"]
    put("PilotChecks", pilot["candidate_checks_per_arm"])
    w = pilot["wall_s"]
    put("PilotTimes", f"{w['barrier']:.2f}, {w['fifo']:.2f} and {w['priority']:.2f}")
    worker = decode(gzip.decompress((DATA / "worker-repeat.json.gz").read_bytes()))
    results = worker["summary"]
    put("WorkerPlot", worker_plot(worker))
    for key, macro in [
        ("primary", "WallRatio"),
        ("cpu_ratio", "CpuRatio"),
        ("priority_vs_fifo", "PriorityRatio"),
    ]:
        data = results[key]
        put(macro, f"{data['median']:.3f}")
        put(macro + "Low", f"{data['interval'][0]:.3f}")
        put(macro + "High", f"{data['interval'][1]:.3f}")
    put("FasterTables", results["primary"]["faster"])
    put("WorkerChecks", f"{results['candidate_checks_per_arm']:,}")
    put("WorkerUnits", f"{results['candidate_units_per_arm']:,}")
    put("WorkerHits", f"{results['hits']:,}")
    put("WorkerRefs", f"{results['reference_units']:,}")
    put("WorkerSuccess", results["successful"])
    put(
        "WorkerRows",
        rows(
            (
                title,
                f"{results['wall_s'][arm]:,.1f}",
                f"{results['cpu_s'][arm]:.2f}",
                f"{results['mean_first_s'][arm]:.2f}",
            )
            for arm, title in [
                ("sync-fifo", "FIFO, batches"),
                ("fifo", "FIFO, immediate"),
                ("barrier", "Priority, batches"),
                ("priority", "Priority, immediate"),
            ]
        ),
    )
    charges = read(DATA / "repeat.json")
    put("SecondBill", f"{charges['rare']['original']['units']:,}")
    put("RepeatBill", f"{sum(x['repeat']['units'] for x in charges.values()):,}")
    put("Projected", f"{sum(v['units'] for v in d['ledger']['stages'].values()):,}")
    put("PriorBill", f"{sum(v['attempted'] for v in d['ledger']['prior'].values()):,}")
    put("ModelCPU", f"{d['ledger']['stages']['screen']['fit']['cpu_ns'] / 1e9:.2f}")
    put("OrderCPU", f"{d['ledger']['planning']['cpu_ns'] / 1e9:.2f}")
    rare = read(DATA / "rare/results.json")["report"]
    rate = [
        f"{rare['overall'][m]['hits'] * 1e6 / rare['overall'][m]['paid_units']:.1f}"
        for m in ("sequential", "uniform", "fixed", "full")
    ]
    put("Rates", ", ".join(rate[:3]) + " and " + rate[3])
    contrast("Rare", True)
    extra = read(DATA / "sensitivity.json")
    reduced = extra["sensitivity"]
    put("ReducedWork", f"{reduced['delta']:+.1f}")
    put("ReducedLow", f"{reduced['interval'][0]:.1f}")
    put("ReducedHigh", f"{reduced['interval'][1]:.1f}")
    put("ReducedFaster", reduced["faster"])
    put("ReducedTime", f"{reduced['time_ratio']:.3f}")
    first = extra["first"]
    for key, stat in (
        ("HardOne", first["groups"]["backache/5"]["sequential"]),
        ("HardTwo", first["groups"]["backache/7"]["sequential"]),
        ("HardAvg", first["mean"]["sequential"]),
        ("HardUniform", first["mean"]["uniform"]),
        ("HardFixed", first["mean"]["fixed"]),
    ):
        put(key, rf"{stat * 100:.2f}\%")
    for key, folder in (("FirstRefit", DATA), ("SecondRefit", DATA / "rare")):
        put(key, f"{read(folder / 'exam.json')['fit']['cpu_ns'] / 1e9:.2f}")
    put("RarePositive", rare["counts"]["winners"])
    put("RareNonempty", rare["counts"]["nonempty"])
    put("RareSingle", rare["counts"]["single"])
    put("LateReversals", f"{rare['reversals'][0]:,}")
    put("LatePairs", f"{rare['reversals'][1]:,}")

    def survivors():
        labels = {
            "sequential": "History first",
            "uniform": "Uniform",
            "current": "Validation first",
            "slope": "Slope first",
            "reverse": "Reverse priority",
            "fixed": "Fixed checks",
            "greedy": "Greedy history",
            "greedy-fixed": "Greedy history, fixed",
            "greedy-slope": "Greedy slope",
            "greedy-slope-fixed": "Greedy slope, fixed",
            "full": "Full tests, 12 seats",
            "full-19": "Full tests, 19 seats",
        }
        for label, display in labels.items():
            r = rare["overall"][label]
            yield (
                display,
                f"{r['hits']:.3f}",
                f"{r['target_units']:,.0f}",
                f"{r['used']:.1f}",
                f"{r['paid_units']:,.0f}",
                f"{r['candidate_cpu_s']:.3f}",
            )

    put("RareRows", rows(survivors()))

    def costs():
        for p, name in ((DATA, "First"), (DATA / "rare", "Second")):
            for key, group in (("screen", "screen"), ("exam", "long fits")):
                info = read(p / (key + ".json"))
                timer = info["elapsed"]
                count = len(info["attempts"])
                bill = (
                    (784 if key == "screen" else 14400)
                    if p == DATA
                    else (208 if key == "screen" else 28800)
                )
                yield (
                    name + " " + group,
                    count,
                    f"{count * bill:,}",
                    f"{timer['cpu_ns'] / 1e9:.2f}",
                    f"{timer['subprocess_cpu_ns'] / 1e9:.2f}",
                    f"{timer['wall_ns'] / 1e9:,.1f}",
                    f"{timer['rss_high_water'] / 2**20:.1f}",
                )

    put("Clocks", rows(costs()))
    put("SecondFit", f"{read(DATA / 'rare/screen.json')['fit']['cpu_ns'] / 1e9:.2f}")
    return out


def generate(*, verify=False):
    body = "\n".join(values()) + "\n"
    target = HERE / "numbers.tex"
    if verify:
        if target.read_text() != body:
            raise ValueError("regenerate the tables")
    else:
        target.write_text(body)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    generate(verify=parser.parse_args().verify)
