"""Rebuild the paper's numerical tables from frozen evidence and the audit solver."""

import argparse
import csv
from pathlib import Path

from arx import RescueDesign, SequentialAudit
from arx.common import read
from study.rescue_report import table

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "study/results/rescue"
ARTICLES = (
    "main.tex",
    "theorem.tex",
    "results.tex",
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
    put("Projected", f"{sum(v['units'] for v in d['ledger']['stages'].values()):,}")
    put("PriorBill", f"{sum(v['attempted'] for v in d['ledger']['prior'].values()):,}")
    put("ModelCPU", f"{d['ledger']['stages']['screen']['fit']['cpu_ns'] / 1e9:.2f}")
    put("OrderCPU", f"{d['ledger']['planning']['cpu_ns'] / 1e9:.2f}")
    rare = read(DATA / "rare/results.json")["report"]
    contrast("Rare", True)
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
