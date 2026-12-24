"""Animated evidence walkthrough. Draw marks directly from recorded ranks and losses."""

import argparse
import json
import math
import os
import subprocess
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from arx.exchange import Observation, race
from study.check import profile, require
from study.showcase import EXAMPLES, FOLDER, inspect, read_examples

W, H, FPS = 1440, 810, 24
BASE = "#0A2725"
DARK = "#031F1D"
MINT = "#86EAC3"
ICE = "#E6F6F0"
SLATE = "#A7BDB7"
GRID = "#3D5A56"
PAPER = "#FAFBF7"
INK = "#123430"
SUB = "#46635D"
TEAL = "#006753"
LINE = "#C9DAD2"
HOT = "#F9B18C"
WARM = "#9C411E"


def ease(t):
    x = max(0.0, min(1.0, t))
    return x * x * (3.0 - 2.0 * x)


@lru_cache(None)
def font(size, style):
    folder = Path("/System/Library/Fonts")
    name, index = {
        "normal": ("HelveticaNeue.ttc", 0),
        "bold": ("HelveticaNeue.ttc", 1),
        "medium": ("HelveticaNeue.ttc", 10),
        "mono": ("Menlo.ttc", 0),
    }[style]
    if (folder / name).exists():
        return ImageFont.truetype(str(folder / name), size, index=index)
    return ImageFont.truetype(
        "DejaVuSans"
        + ("Mono" if style == "mono" else "")
        + ("-Bold" if style == "bold" else "")
        + ".ttf",
        size,
    )


class Page:
    def __init__(self, dark=False, scale=1):
        self.scale = scale
        self.background = BASE if dark else PAPER
        self.ink, self.sub, self.accent = (ICE, SLATE, MINT) if dark else (INK, SUB, TEAL)
        self.rule = GRID if dark else LINE
        self.image = Image.new("RGB", (W * scale, H * scale), self.background)
        self.draw = ImageDraw.Draw(self.image)

    def text(self, x, y, s, size=26, color=None, style="normal", anchor="lm", width=0):
        s = str(s)
        xy = x * self.scale, y * self.scale
        face = font(size * self.scale, style)
        if width:
            while self.draw.textlength(s, font=face) > width * self.scale and size > 16:
                size -= 1
                face = font(size * self.scale, style)
        left, t, r, b = self.draw.textbbox(xy, s, font=face, anchor=anchor)
        require(
            0 <= left < r < W * self.scale
            and 0 <= t < b < H * self.scale
            and (not width or (r - left) <= self.scale * (width + 4)),
            f"label outside frame: {s}",
        )
        self.draw.text(xy, s, font=face, anchor=anchor, fill=color or self.ink)

    def line(self, points, color=None, width=2):
        self.draw.line(
            [(x * self.scale, y * self.scale) for x, y in points],
            fill=color or self.rule,
            width=round(width * self.scale),
            joint="curve",
        )

    def dot(self, x, y, r, color):
        self.draw.ellipse(
            tuple(round(a * self.scale) for a in (x - r, y - r, x + r, y + r)), fill=color
        )

    def header(self, title, idx):
        self.line([(68, 38), (80, 38), (99, 67), (111, 67)], self.sub, 4)
        self.line([(68, 67), (80, 67), (99, 38), (111, 38)], self.accent, 5)
        self.dot(112, 38, 6, self.accent)
        self.text(134, 52, "AutoResearch-X", 30, style="bold")
        self.text(1372, 52, f"{idx:02}    /    {title}", 22, self.sub, "mono", "rm")
        self.line([(68, 104), (1372, 104)])

    def caption(self, s):
        self.line([(68, 700), (1372, 700)])
        self.text(68, 751, s, 28, self.ink, "medium", width=1304)

    def pair(self, x, y, big, small, accent=None):
        self.text(x, y, big, 55, accent or self.accent, "bold", width=286)
        self.text(x, y + 60, small, 23, self.sub, "medium", width=286)


def cases():
    c, y = read_examples()
    for key, (name, i) in EXAMPLES.items():
        case = c[key]
        paths, age, gain = inspect(key, case, y[key], i)

        def buy(j, a, t):
            return Observation(tuple(case["live"]["quality"][j][:t]), t)

        decisions = race(profile("fresh"), buy, freeze_at=2)["events"]
        baseline = y[key]["fits"]["-1"]
        trial = y[key]["fits"][str(i)]
        differences = [
            r["reference"] - q["reference"] for r, q in zip(trial, baseline, strict=True)
        ]
        before, after = decisions[-2:]
        yield dict(
            name=name,
            trial=i,
            prior=before,
            next=after,
            paths=paths,
            gain=gain,
            deltas=differences,
            curves=case["live"]["quality"],
            chosen=age,
        )


def slope(p, c, t):
    """Two measured ranks connected by interpolation solely to guide the eye."""
    lose = c["name"] == "Authorship"
    highlight = HOT if lose else MINT
    idx = c["trial"]
    a, b = c["prior"], c["next"]
    x0, x1 = 824, 1244

    def y(r):
        return 235 + (r - 1) * 54

    limit = 7 if lose else 8
    p.text(x0 - 54, 160, f"UNIT {a['at']}", 24, SLATE, "mono", "mm")
    p.text(x1 + 54, 160, f"UNIT {b['at']}", 24, SLATE, "mono", "mm")
    left = a["ranked"][:limit]
    right = b["ranked"][:limit]
    require(set(left) == set(right), "different plotted trials")
    # Boundary between the last affordable trial and the first untested one.
    for x in range(x0 - 120, x1 + 120, 16):

        def line(xx):
            return y(5.5 - max(0, min(1, (xx - x0) / (x1 - x0))))

        p.line([(x, line(x)), (x + 7, line(x + 7))], SLATE, 2)
    amount = ease((t - 0.6) / 2.9)
    for i in sorted(left, key=lambda k: k == idx):
        rank = left.index(i) + 1
        new = right.index(i) + 1
        first, last = y(rank), y(new)
        key = i == idx
        color = highlight if key else GRID
        if key:
            p.line(
                [(x0, first), (x0 + (x1 - x0) * amount, first + (last - first) * amount)], BASE, 19
            )
        p.line(
            [(x0, first), (x0 + (x1 - x0) * amount, first + (last - first) * amount)],
            color,
            8 if key else 3,
        )
        p.dot(x0, first, 10 if key else 6, color)
        p.text(x0 - 25, first, f"T{i}", 27, highlight if key else SLATE, "mono", "rm")
        p.text(x0 - 107, first, rank, 21, highlight if key else SLATE, "mono", "mm")
        if amount == 1:
            p.text(x1 + 25, last, f"T{i}", 27, highlight if key else SLATE, "mono")
            p.text(x1 + 107, last, new, 21, highlight if key else SLATE, "mono", "mm")
        p.dot(x0 + (x1 - x0) * amount, first + (last - first) * amount, 10 if key else 6, color)


def opening(p, c, t, cover=False):
    lost = c["name"] == "Authorship"
    p.header("AUTHORSHIP" if lost else "BALANCE SCALE", 5 if lost else 1)
    h1, h2 = ("One more round", "can cost a win.") if lost else ("Would you", "keep training?")
    p.text(66, 219, h1, 78, ICE, "bold", width=585)
    p.text(66, 310, h2, 78, HOT if lost else MINT, "bold", width=585)
    if lost:
        body = [
            "Trial 9 passed every final check.",
            "It dropped from third to fifth",
            "as the shortlist shrank to four.",
        ]
    elif cover:
        body = [
            "Trial 36 was outside the shortlist.",
            "Ten more units of training moved",
            "it from eighth place to second.",
        ]
    else:
        body = [
            "Trial 36 ranks eighth.",
            "You can test five recipes now",
            "or train longer and test four.",
        ]
    for j, part in enumerate(body):
        p.text(69, 406 + 43 * j, part, 32, ICE if not j else SLATE, width=560)
    if t > 3.5 or cover:
        if lost:
            p.pair(69, 584, "3 to 2", "confirmed recipes", HOT)
        elif cover:
            p.pair(69, 584, "5 / 5", "fresh wins")
            p.pair(355, 584, f"{c['gain']:.2%}", "lower mean loss")
        else:
            p.pair(69, 584, "8th to 2nd", "Trial 36 enters the shortlist")
    slope(p, c, t)


def budget(p, c, t):
    p.header("THE BUDGET", 2)
    p.text(68, 187, "What does another round cost?", 60, style="bold", width=1304)
    p.text(
        69,
        265,
        "Each test needs 5 fresh starts of 48 units. Trading one buys 240 units of search.",
        30,
        SUB,
        width=1290,
    )
    for j, v in enumerate([c["prior"], c["next"]]):
        y = 346 + 153 * j
        p.text(70, y + 27, "Unit " + str(v["at"]), 28, style="medium")
        pos = 255
        width = 1110 / 1527
        item = v["paid"] * width
        p.line([(pos, y + 25), (pos + item, y + 25)], INK, 60)
        p.text(pos + item / 2, y + 25, str(v["paid"]), 26, ICE, "bold", "mm")
        pos += item
        for k in range(v["slots"]):
            if t > 0.4 + j * 1.8 + k * 0.21:
                p.line([(pos + 4, y + 25), (pos + 240 * width, y + 25)], "#B6EBD7", 60)
                p.text(pos + 120 * width, y + 25, "Test " + str(k + 1), 24, INK, "medium", "mm")
            pos += 240 * width
        p.text(
            255,
            y + 92,
            f"{v['paid']} spent on search     +     {v['reserve']:,} reserved     =     1,527 units",
            25,
            SUB,
            "mono",
            width=1110,
        )


def learning(p, c, t):
    p.header("THE OBSERVED CURVES", 3)
    p.text(68, 186, "The gap closes.", 60, style="bold")
    p.text(70, 253, "Validation loss in nats per example. Lower is better.", 28, SUB)

    def x(j):
        return 178 + (j - 10) * 78

    def y(v):
        return 605 - (v - 0.25) * 1400

    for i in range(5):
        q = 0.25 + i * 0.05
        p.line([(178, y(q)), (958, y(q))])
        p.text(143, y(q), f"{q:.2f}", 22, SUB, "mono", "rm")
    for j in range(10, 21, 2):
        p.text(x(j), 653, j, 22, SUB, "mono", "mm")
    now = 10 + ease((t - 0.4) / 4) * 10
    for label in [i for i in c["prior"]["ranked"][:8] if i != 36] + [36]:
        marked = label in (36, 32)
        shade = TEAL if label == 36 else INK if label == 32 else "#AABDB6"
        points = [(x(j), y(-c["curves"][label][j - 1])) for j in range(10, 21)]
        n = int(now) - 10
        path = points[: n + 1]
        if n < 10:
            path.append(
                tuple(a + (b - a) * (now - int(now)) for a, b in zip(points[n], points[n + 1]))
            )
        p.line(path, shade, 7 if marked else 2)
        if marked:
            p.dot(*path[-1], 9, shade)
    for j, trial in enumerate([36, 32]):
        y0 = 342 + 168 * j
        loss = -c["curves"][trial][int(now) - 1]
        p.text(1062, y0, f"T{trial}", 30, TEAL if j == 0 else INK, "bold")
        p.text(1062, y0 + 65, f"{loss:.3f}", 58, TEAL if j == 0 else INK, "bold")
    p.text(1062, 654, f"Training unit {int(now)}", 25, SUB)


def pairs(p, c, t):
    p.header("FRESH STARTS", 4)
    p.text(68, 187, "Does the improvement hold?", 60, style="bold", width=1304)
    p.text(69, 255, "Loss reduction against the original recipe, in nats per example", 28, SUB)
    for j, v in enumerate(c["deltas"]):
        y = 333 + 67 * j
        p.text(72, y, ("Original" if j < 3 else "More data") + f"  /  {j + 1}", 23, SUB, "mono")
        end = 326 + v * 21500 * ease((t - j * 0.62) / 1.1)
        p.line([(326, y), (837, y)], LINE, 2)
        p.line([(326, y), (end, y)], TEAL, 24)
        if t > j * 0.62 + 1:
            p.text(890, y, f"+{v:.4f}", 25, TEAL, "mono")
    p.line([(1042, 300), (1042, 642)])
    if t > 3.5:
        p.pair(1104, 365, "5 / 5", "pairs improved")
        p.pair(1104, 536, f"{c['gain']:.2%}", "lower mean loss")


@lru_cache(None)
def _load_figure(name):
    return json.loads((FOLDER / name).read_bytes())


def census(p, _, t):
    p.header("THE REJECTION AUDIT", 6)
    y = _load_figure("census-results.json")["census"]
    total = y["total"]
    hidden = total["unseen_by_all"]
    hits = total["eligible"]
    missed = y["methods"]["exchange"]["missed"]
    p.text(68, 182, "What did all 13 policies miss?", 56, style="bold", width=1298)
    p.text(
        69, 253, "Every dot is a qualifying recipe among 4,800 actual classifier trials.", 29, SUB
    )
    for j in range(hits):
        if j > hits * ease(t / 3):
            break
        shade = TEAL if j < hits - missed else "#638B84" if j < hits - hidden else WARM
        p.dot(86 + 25 * (j % 32), 331 + 33 * (j // 32), 10, shade)
    for j, (n, color, name) in enumerate(
        [
            (hits - missed, TEAL, "found by exchange"),
            (missed - hidden, "#456E64", "only by other policies"),
            (hidden, WARM, "missed by all 13 policies"),
        ]
    ):
        y = 328 + 119 * j
        p.text(963, y, n, 53, color, "bold")
        p.text(963, y + 49, name, 24, SUB, "medium", width=370)


def front(p, _, t):
    p.header("MATCHED TRAINING WORK", 7)
    stats = _load_figure("statistics.json")
    p.text(68, 185, "The ranking depends on the workload.", 56, style="bold", width=1304)
    for j, (key, title, control, name) in enumerate(
        [
            ("lc", "Archived LCBench", "trees-6", "Trees, six tests"),
            ("fresh", "New CPU training", "fixed-5", "Fixed, five tests"),
        ]
    ):
        x = 70 + 684 * j
        p.text(x, 288, title, 37, style="bold")
        for k, (tag, label) in enumerate(
            [("exchange", "Exchange"), ("halving", "Halving"), (control, name)]
        ):
            metric = stats[key]["means"][tag]["hits"]
            y = 362 + k * 98
            color = TEAL if tag == "exchange" else SUB
            p.text(x, y, label, 27, color, "medium")
            p.line([(x, y + 39), (x + 458, y + 39)], LINE, 18)
            p.line(
                [(x, y + 39), (x + 150 * metric * ease((t - 0.3 * k - j * 0.6) / 1.6), y + 39)],
                color,
                18,
            )
            p.text(x + 590, y + 31, f"{metric:.3f}", 33, color, "mono", "rm")
        p.text(x, 648, "Above threshold per search" if not j else "Confirmed per search", 24, SUB)


@lru_cache(None)
def recovery():
    from study.recovery import evidence, read_backup

    items, _ = read_backup()
    path, _, _, deltas = evidence(items)
    detail = []
    for trial in path["started"]:
        row = []
        for i, _, won in path["jobs"]:
            if i == trial:
                row.append(won)
                if not won:
                    break
        detail.append((trial, row))
    require(detail[5] == (7, [True] * 10) and len(detail) == 10, "backup order changed")
    return detail, deltas


def backups(p, _, t):
    p.header("A NEW SEARCH   /   CPU ACTIVITY", 8)
    detail, deltas = recovery()
    p.text(68, 181, "A failed test can fund another trial.", 55, style="bold")
    p.text(70, 247, "The priority list is frozen. One lost pair rules out a candidate.", 30, SLATE)
    p.text(70, 320, "Trial", 23, SLATE, "mono")
    p.text(272, 320, "10 pairs at 48 units", 23, SLATE, "mono")
    p.text(795, 320, "3 at 96", 23, SLATE, "mono")
    pos = 0
    for n, (trial, bits) in enumerate(detail[:6]):
        y = 373 + n * 55
        color = MINT if trial == 7 else ICE
        p.text(71, y, f"T{trial}" + ("  +" if n > 3 else ""), 25, color, "bold")
        for k in range(13):
            x = 205 + 51 * k + (53 if k >= 10 else 0)
            shade = GRID
            if k < len(bits) or (k >= 10 and trial == 7):
                visible = t > 0.6 + pos * 0.163
                pos += 1
                if visible:
                    shade = HOT if k < 10 and not bits[k] else MINT
            p.line([(x - 19, y), (x + 19, y)], shade, 30)
            if shade != GRID:
                if shade == MINT:
                    p.line([(x - 9, y), (x - 3, y + 7), (x + 10, y - 7)], DARK, 4)
                else:
                    p.line([(x - 7, y - 7), (x + 7, y + 7)], DARK, 4)
                    p.line([(x + 7, y - 7), (x - 7, y + 7)], DARK, 4)
        if n == 3:
            p.line([(70, y + 27), (955, y + 27)])
    p.line([(1000, 300), (1000, 664)])
    if t < 3.4:
        p.pair(1056, 378, "4", "original nominees", ICE)
        p.pair(1056, 535, "5,558", "total units")
    elif t < 5.5:
        p.pair(1056, 378, "0", "originals passed", HOT)
        p.pair(1056, 535, "6", "backups funded")
    else:
        p.pair(1056, 378, "13 / 13", "trial 7 wins")
        p.pair(1056, 535, f"{deltas[2]:.2%}", "less error at 96 units")


@lru_cache(None)
def study_gain():
    from statistics import fmean

    r = json.loads((FOLDER / "refill/results.json").read_bytes())
    means = r["means"]
    lo, hi = [fmean(a[m]["hits"] for a in means.values()) for m in ("complete", "reclaim")]
    d = r["primary"]
    require(math.isclose(hi - lo, d["delta"]), "changed comparison")
    return lo, hi, d


def evidence_panel(p, _, t):
    p.header("18 REGRESSION DATASETS", 9)
    lo, hi, q = study_gain()
    p.text(68, 178, "How often did that help?", 56, style="bold")
    p.text(
        69,
        249,
        "Average replicated recipes per search, equally weighting 12 dataset families",
        28,
        SUB,
        width=1300,
    )
    for j, (label, x) in enumerate([("Finish all tests", lo), ("Reassign after failure", hi)]):
        y = 360 + 110 * j
        p.text(69, y, label, 29, INK, "medium")
        p.line([(404, y), (1177, y)], LINE, 48)
        p.line([(404, y), (404 + x * 2360 * ease((t - 0.5 * j) / 2), y)], TEAL if j else SUB, 48)
        p.text(1372, y, f"{x:.3f}", 43, TEAL if j else INK, "mono", "rm")
    p.line([(68, 543), (1372, 543)])
    if t > 2.55:
        p.text(66, 611, f"+{q['delta']:.3f}", 58, TEAL, "bold")
        p.text(303, 592, "additional discoveries per search", 27, style="medium")
        p.text(
            303,
            639,
            f"95% family bootstrap interval     +{q['ci'][0]:.3f}  to  +{q['ci'][1]:.3f}",
            24,
            SUB,
        )
        p.text(
            1372,
            611,
            f"{q['better_families']} improved, {12 - q['better_families']} tied",
            27,
            INK,
            "medium",
            "rm",
        )


@lru_cache(None)
def packing():
    data = json.loads((FOLDER / "packing/verdict.json").read_bytes())
    require(
        data["selected"] == 0 and not data["outcomes"]["0"]["target_met"],
        "packing decision changed",
    )
    return data["outcomes"]["0"]["settings"]


def domain(p, _, t):
    p.header("A REAL GIT EDIT", 10)
    result = packing()
    p.text(68, 179, "From a training run to a packing rule.", 55, style="bold", width=1290)
    p.text(
        69,
        249,
        "Online bin packing    /    Extra bins above the lower bound    /    Lower is better",
        27,
        SUB,
    )
    p.text(70, 361, "First fit", 25, SUB, "medium")
    p.text(69, 414, "(0 − index) + (0 + 0)", 28, INK, "mono")
    if t > 1.0:
        p.text(70, 518, "Trial 0", 25, TEAL, "bold")
        p.text(69, 571, "(size − free) + max(index, count)", 29, TEAL, "mono", width=607)
    p.line([(742, 302), (742, 628)])
    for j, (k, name) in enumerate([("final", "Original streams"), ("transfer", "Shifted sizes")]):
        row = result[k]
        y = 359 + j * 157
        p.text(800, y, name, 26, SUB, "medium")
        p.text(800, y + 58, f"{row['baseline']:.3f}", 45, INK, "mono")
        if t > 1.7 + j * 1.1:
            p.line([(1003, y + 58), (1060, y + 58)], TEAL, 4)
            p.line([(1044, y + 43), (1060, y + 58), (1044, y + 73)], TEAL, 4)
            p.text(1118, y + 58, f"{row['candidate']:.3f}", 45, TEAL, "mono")
    if t > 3.4:
        p.text(799, 641, "10 wins. Shifted target missed.", 25, WARM, "medium")


def close(p, _, t):
    p.header("REPRODUCE THE DECISION", 11)
    p.text(68, 194, "Which trial would you keep?", 61, style="bold", width=1304)
    p.text(71, 282, "Inspect the three cases offline from a Git checkout.", 31, SLATE)
    p.line([(68, 356), (1372, 356)], GRID, 2)
    p.text(68, 427, "$", 37, SLATE, "mono")
    cmd = "./reproduce proof --trace"
    length = int(len(cmd) * ease(t / 2))
    if length:
        p.text(126, 427, cmd[:length], 36, MINT, "mono")
    if t > 2.3:
        p.text(68, 500, "$", 37, SLATE, "mono")
        p.text(126, 500, "./reproduce proof --train", 36, ICE, "mono")
    p.line([(68, 557), (1372, 557)], GRID, 2)
    p.text(68, 638, "nazeeh111.github.io/AutoResearch-X/", 38, ICE, "medium")


def program():
    a, b = cases()
    return [
        (
            opening,
            a,
            True,
            8,
            "The dashed line is the cutoff. The scheduler stopped at unit 10 and missed trial 36.",
        ),
        (
            budget,
            a,
            False,
            8,
            "Baseline checks add 244 units. Each path costs 1,771 in total.",
        ),
        (
            learning,
            a,
            False,
            8,
            "Trial 36 closes the validation gap. Its rank also uses the shape of its curve.",
        ),
        (
            pairs,
            a,
            False,
            8,
            "The four-test alternative included trial 36. Fresh starts confirmed all five wins.",
        ),
        (
            opening,
            b,
            True,
            8,
            "On Authorship, training longer pushed a genuine winner below the cutoff.",
        ),
        (
            census,
            None,
            False,
            8,
            "Training every reject revealed 41 winners that no policy had nominated.",
        ),
        (
            front,
            None,
            False,
            9,
            "Exchange beat halving on LCBench. On new tasks, halving found more on average.",
        ),
        (
            backups,
            None,
            True,
            10,
            "Two of six backups are shown. Trial 7 also wins three longer runs on a new split.",
        ),
        (
            evidence_panel,
            None,
            False,
            10,
            "We averaged 13 schedulers. Two families accounted for most of the gain.",
        ),
        (
            domain,
            None,
            False,
            9,
            "A patch can beat the original rule and still miss a fixed quality target.",
        ),
        (
            close,
            None,
            True,
            9,
            "Use --train to refit all 46 models. Try the decisions in your browser.",
        ),
    ]


def clock(seconds):
    return f"{seconds // 3600:02}:{(seconds // 60) % 60:02}:{seconds % 60:02}.000"


def draw(scene, time, scale=1):
    painter, case, dark, _, caption = scene
    p = Page(dark, scale)
    painter(p, case, time)
    p.caption(caption)
    if scale == 1:
        return p.image
    return p.image.resize((W, H), Image.Resampling.LANCZOS)


def build(folder, preview):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    scenes = program()
    start = 0
    cues = ["WEBVTT", ""]
    for k, scene in enumerate(scenes, 1):
        end = start + scene[3]
        cues.extend([f"{clock(start)} --> {clock(end)}", scene[-1], ""])
        start = end
        if preview:
            draw(scene, scene[3] - 0.25, 2).resize((960, 540), Image.Resampling.LANCZOS).save(
                folder / f"test{k}.png"
            )
            # Check the reveal points, not only the final layout.
            for t in (0.0, 1.0, 2.5, 4.25):
                draw(scene, t)
    (folder / "decision.vtt").write_text("\n".join(cues))
    p = Page(True, 2)
    opening(p, scenes[0][1], 6, True)
    p.caption(
        "One of 100 real classifier searches. The dashed line marks the last affordable test."
    )
    p.image.resize((W, H), Image.Resampling.LANCZOS).save(folder / "decision.png")
    print(len(scenes), "scenes", start, "seconds", flush=True)
    if preview:
        return
    target = folder / "decision.mp4"
    cmd = [
        os.environ.get("FFMPEG", "ffmpeg"),
        "-nostdin",
        "-hide_banner",
        "-v",
        "error",
        "-n",
        "-f",
        "rawvideo",
        "-pixel_format",
        "rgb24",
        "-video_size",
        f"{W}x{H}",
        "-framerate",
        str(FPS),
        "-i",
        "pipe:0",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-tune",
        "animation",
        "-crf",
        "17",
        "-pix_fmt",
        "yuv420p",
        "-threads",
        "1",
        "-movflags",
        "+faststart",
        str(target),
    ]
    # Only the measured visualization changes. Reuse the frame during reading pauses.
    dynamic = [3.7, 3.9, 4.55, 4.0, 3.7, 3.2, 3.1, 5.7, 2.85, 3.6, 2.5]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as stream:
        for k, (scene, stop) in enumerate(zip(scenes, dynamic, strict=True), 1):
            stop = math.ceil(stop * FPS)
            for i in range(FPS * scene[3]):
                if i <= stop:
                    raw = draw(scene, i / FPS).tobytes()
                stream.stdin.write(raw)
            print("rendered", k, flush=True)
        stream.stdin.close()
        require(stream.wait() == 0, "encoder failed")
    subprocess.run(
        [
            cmd[0],
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-threads",
            "1",
            "-i",
            str(target),
            "-f",
            "null",
            "-",
        ],
        check=True,
    )
    print(start * FPS, "frames verified", target.stat().st_size, "bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--preview", action="store_true")
    a = parser.parse_args()
    build(a.out, a.preview)
