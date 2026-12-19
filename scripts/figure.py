"""Render a verified campaign as an accessible static companion to the dashboard."""

from __future__ import annotations

import argparse
import functools
import math
import statistics
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, PngImagePlugin

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.audit import trace  # noqa: E402
from arx.common import check, read  # noqa: E402
from arx.contract import gain  # noqa: E402

W, H = 1680, 724
INK, GRAY, GRID, PAPER = "#142B2A", "#52696A", "#DCE3DF", "#F7F9F6"
TEAL, AMBER, BLUE = "#007364", "#A54825", "#4865A4"
LABELS = {
    "arx": "Search with recall and scheduling",
    "memory": "Recall only",
    "fixed": "Fixed allocation",
    "tpe": "Tuned Parzen search",
    "openevolve": "OpenEvolve archive",
    "greedy": "Greedy control",
    "schedule": "Scheduler only",
}


@functools.lru_cache(None)
def font(size, bold):
    face = Path("/System/Library/Fonts/HelveticaNeue.ttc")
    if face.is_file():
        return ImageFont.truetype(str(face), size, index=int(bold))
    return ImageFont.truetype("DejaVuSans" + ("-Bold" if bold else "") + ".ttf", size)


def scale(values):
    lo, hi = min(*values, 0.0), max(*values, 0.0)
    center = hi - lo or 1
    base = 10 ** math.floor(math.log10(center / 4))
    step = next(u * base for u in (1, 2, 2.5, 5, 10, 20) if u * base >= center / 4)
    ticks = [i * step for i in range(math.floor(lo / step), math.ceil(hi / step) + 1)]
    return ticks if len(ticks) > 1 else [-1, 0, 1]


def axis(values, a, b):
    ticks = scale(values)
    width = ticks[-1] - ticks[0]

    def coord(value):
        return a + (b - a) * (value - ticks[0]) / width

    return ticks, coord


def number(x, d=4, plus=True):
    if abs(x) < 1e-12:
        return "0"
    if abs(x) < 10 ** (-d):
        return f"{x:+.1e}" if plus else f"{x:.1e}"
    return (f"{x:+.{d}f}" if plus else f"{x:.{d}f}").rstrip("0").rstrip(".")


def plot(panel, name, path):
    check(not path.exists() and path.suffix == ".png", "choose a new PNG file")
    proof = trace(panel, name)
    report = proof["decision"]
    check("settings" in report, "no complete pair set")
    plan = read(panel / "study.json")["plan"]
    seal = read(panel / "freeze.json")["campaigns"][name]
    jobs = read(panel / "traces" / (name + ".json"))["rows"]
    dev, post = jobs[: seal["count"]], jobs[seal["count"] :]
    method = name.split("-", 1)[1]
    q = plan["protocol"]["quantum"]
    obj = plan["objective"]
    metric = obj["metric"]
    horizon = q * plan["protocol"]["long"]
    units = {
        "nanochat": "updates",
        "trace-rtl": "updates",
        "compression": "chunks",
        "routing": "tours",
        "simulator": "steps",
    }.get(
        plan["evaluator"],
        {
            "Shop dispatch": "batches",
            "Online bin packing": "streams",
            "Departure lookup": "queries",
        }.get(plan["name"], "units"),
    )
    boundary = obj["margin"]
    promote = report["verdict"] == "promote"
    selected = report["selected_mean"]
    bg = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(bg)

    def text(x, y, content, size=25, color=INK, bold=False, align="la", maxwidth=0):
        f = font(size, bold)
        while maxwidth and f.getlength(content) > maxwidth and size > 20:
            size -= 1
            f = font(size, bold)
        x0, y0, x1, y1 = d.textbbox((x, y), content, font=f, anchor=align)
        check(
            min(x0, y0) >= 0 and x1 < W and y1 < H and (not maxwidth or x1 - x0 <= maxwidth + 2),
            "figure bounds: " + content,
        )
        d.text((x, y), content, font=f, fill=color, anchor=align)

    def point(x, y, r, color):
        d.ellipse((x - r, y - r, x + r, y + r), fill=color, outline=PAPER, width=3)

    def rule(x1, y1, x2, y2, color=GRID, w=2):
        d.line((x1, y1, x2, y2), color, width=w)

    text(
        59,
        35,
        f"{plan['name'].upper()}     /     {name.upper()}     /     {LABELS[method].upper()}",
        23,
        GRAY,
        True,
        maxwidth=1190,
    )
    text(58, 74, f"Does the gain hold at {horizon} {units}?", 48, INK, True, maxwidth=1170)
    accent = TEAL if promote else AMBER
    d.rounded_rectangle((1285, 47, 1624, 122), radius=38, fill=accent)
    text(1454, 84, "Promote edit" if promote else "Keep baseline", 31, "white", True, "mm")
    rule(57, 161, 1624, 161)
    rule(890, 192, 890, 592)
    a, b = 139, 819
    top, bottom = 285, 529
    by_id = {r["id"]: r for r in post}
    cases = [r for r in post if r["role"] == "candidate" and r["split"] == "final"]
    neural = len(cases[0]["curve"]) > 1
    if neural:
        points = []
        for i, (step, _) in enumerate(cases[0]["curve"]):
            deltas = [
                gain(
                    plan,
                    by_id[r["id"].replace("candidate", "baseline")]["curve"][i][1],
                    r["curve"][i][1],
                )
                for r in cases
            ]
            points.append((step, statistics.fmean(deltas)))
        title = "Development gain over the baseline"
        note = f"Mean of {len(cases)} fresh starts in the original setting"
        unit = "Optimizer updates"
    else:
        points = [
            (i + 1, gain(plan, dev[0]["score"], r["score"]))
            for i, r in enumerate(dev)
            if r["end"] == q and r["start"] == 0
        ]
        title = "Short trials against the baseline"
        note = "Development gain from the first score, excluding extensions"
        unit = "Trial ID"
    text(59, 190, title, 32, INK, True, maxwidth=785)
    text(59, 237, note, 24, GRAY, maxwidth=772)
    ticks, y = axis([v for _, v in points], bottom, top)

    def x(n):
        return a + (n - points[0][0]) / (points[-1][0] - points[0][0] or 1) * (b - a)

    for tick in ticks:
        rule(a, y(tick), b, y(tick), GRID if tick else "#91A4A1", 2 if tick else 3)
        text(a - 17, y(tick), number(tick, 4, False), 22, GRAY, False, "rm", 108)
    if neural:
        d.line([(x(n), y(v)) for n, v in points], fill=TEAL, width=5, joint="curve")
    stride = math.ceil(len(points) / 10)
    for i, (n, v) in enumerate(points):
        if not neural and dev[n - 1]["id"] == seal["candidate"]:
            px, py = x(n), y(v)
            d.ellipse((px - 15, py - 15, px + 15, py + 15), outline=INK, width=3)
        point(x(n), y(v), 10, TEAL if v >= 0 else AMBER)
        if i % stride == 0:
            text(
                x(n), bottom + 15, str(n) if neural else dev[n - 1]["id"], 21, GRAY, False, "ma", 76
            )
    text((a + b) / 2, 578, unit, 22, GRAY, False, "ma")
    text(939, 190, "Held-out gain by seed", 32, INK, True)
    text(
        939,
        237,
        f"Required gain above {number(boundary, 6, False)} {metric}",
        24,
        GRAY,
        maxwidth=695,
    )
    groups = [
        ("Original", report["settings"]["final"], TEAL),
        ("Shifted", report["settings"]["transfer"], BLUE),
    ]
    gain_ticks, dx = axis([v for _, s, _ in groups for v in s["gains"]] + [boundary], 1097, 1584)
    for tick in gain_ticks:
        rule(dx(tick), top, dx(tick), bottom)
        text(dx(tick), bottom + 15, number(tick, 4, False), 21, GRAY, False, "ma", 85)
    for sy in range(top, bottom, 15):
        rule(dx(boundary), sy, dx(boundary), sy + 9, AMBER, 3)
    for group, (label, s, color) in enumerate(groups):
        center = 343 + group * 124
        text(940, center - 34, label, 25, color, True)
        text(940, center + 4, number(s["mean_gain"], 4), 22, INK, False, "la", 141)
        for i, v in enumerate(s["gains"]):
            point(dx(v), center + 86 * (i / (len(s["gains"]) - 1) - 0.5), 10, color)
    text(1340, 578, "Paired gain  /  higher is better", 22, GRAY, False, "ma")
    rule(57, 621, 1624, 621)
    text(
        59,
        653,
        f"Trial {seal['candidate']}    /    {q} to {horizon} {units}",
        26,
        INK,
        True,
        maxwidth=495,
    )
    text(610, 654, f"Selected mean   {number(selected, 5, False)} {metric}", 24, INK, maxwidth=585)
    text(
        1622,
        654,
        f"Target {obj['target']:g}  ·  " + ("met" if report["target_met"] else "missed"),
        25,
        TEAL if report["target_met"] else AMBER,
        True,
        "ra",
        390,
    )
    meta = PngImagePlugin.PngInfo()
    desc = (
        f"{plan['name']} campaign {name}. {report['verdict']}. "
        f"Original mean gain {groups[0][1]['mean_gain']:.6g}, shifted mean gain "
        f"{groups[1][1]['mean_gain']:.6g}. Freeze SHA-256 {proof['freeze_sha256']}."
    )
    meta.add_text("Description", desc)
    path.parent.mkdir(parents=True, exist_ok=True)
    bg.save(path, pnginfo=meta)
    print(desc)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("panel", type=Path)
    parser.add_argument("campaign")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    plot(args.panel, args.campaign, args.out)
