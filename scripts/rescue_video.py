"""Create a silent data animation from measured ranks, paired losses and the ticket journal."""

import argparse
import math
import os
import shlex
import subprocess
from pathlib import Path

from PIL import Image

from arx import RescueDesign, SequentialAudit
from arx.common import digest, read
from arx.rescue_cli import replay as next_ticket
from scripts.decision_video import FPS, HOT, WARM, H, Page, W, clock, ease
from study.rescue_trace import ROOT, replay

# Duration, active movement, caption. Timing is in seconds.
BEFORE = {
    0: "The screen kept four of 24 trials on a synthetic task. Would you retest the last one?",
    2: "On a different table, trial 19 led the same eight-unit screen.",
}
CUES = [
    (8, 5, "Six fresh starts at twelve times the training length moved trial 5 into third place."),
    (
        9,
        5,
        "Each check had to reduce loss by more than 1%. The transfer checks used a different test group.",
    ),
    (7, 4, "The early leader here fell to last place. No rejected recipe passed all six checks."),
    (9, 6, "A separate packing audit resolved every reject with 32 checks. Two recipes qualified."),
    (
        8,
        4,
        "These are reserves. The guarantee assumes fixed outcomes, equal prices and one independent draw.",
    ),
    (
        10,
        4,
        "Ranking beat uniform sampling initially. Greedy slope had the highest mean, without a risk limit.",
    ),
    (6, 1, "Replay both decisions in a clean checkout. The examples were chosen after scoring."),
]


def packing():
    saved = read(ROOT / "packing/audit/audit.json")
    state = dict(plan=saved["plan"], head=digest(saved["plan"]), receipts=[])
    job = next_ticket(state)
    checks = []
    for row in saved["receipts"]:
        checks.append((job["next"]["trial"], row["candidate"] < 0.99 * row["baseline"]))
        job = next_ticket(state, row)
    if job != read(ROOT / "packing/verdict.json") or job["unresolved"]:
        raise ValueError("different journal")
    return job, checks


def rank(p, t, row, trial, up):
    early, late = row["ranking"], row["census_order"]
    a, b = early.index(trial) + 1, late.index(trial) + 1
    if (a, b) != ((24, 3) if up else (1, 24)):
        raise ValueError("rank changed")
    f = ease((t - 1.8) / 2.1)
    color = p.accent if up else HOT
    p.header(row["slate"] + f"   /   Trial {trial}", 1 if up else 3)
    p.text(
        68,
        171,
        "Would you keep last place?" if up else "Would you trust first place?",
        52,
        style="bold",
        width=1298,
    )
    p.text(68, 300, "Early rank", 29, p.sub)
    p.text(68, 400, f"{a} / 24", 91, p.ink, "bold")
    if f == 1:
        p.text(68, 536, "Rank by mean loss", 29, p.sub)
        p.text(68, 611, f"{b} / 24", 68, color, "bold")
    x1, x2 = 640, 1310

    def y(j):
        return 276 + 16 * j

    p.text(x1, 240, "8 units", 23, p.sub, anchor="mm")
    p.text(x2, 240, "96 units", 23, p.sub, anchor="mm")
    for i in [n for n in early if n != trial] + [trial]:
        main = i == trial
        tone = color if main else p.rule
        path = []
        for s in range(1 + int(110 * f)):
            u = s / 110
            path.append(
                (x1 + (x2 - x1) * u, y(early.index(i) + (late.index(i) - early.index(i)) * ease(u)))
            )
        if len(path) > 1:
            p.line(path, tone, 7 if main else 2)
        p.dot(*path[0], 8 if main else 3, tone)
        if f:
            p.dot(*path[-1], 8 if main else 3, tone)
    p.text(x1 - 24, y(a - 1), str(a), 25, color, "bold", "rm")
    if f == 1:
        p.text(x2 + 24, y(b - 1), str(b), 25, color, "bold")


def pairs(p, t, row):
    p.header("Independent scoring", 2)
    p.text(68, 165, "Did trial 5 beat the baseline every time?", 49, style="bold")
    for x, name in [(68, "Setting"), (391, "Baseline"), (603, "Trial 5"), (1366, "Loss reduction")]:
        p.text(x, 248, name, 24, p.sub, "medium", "lm" if x == 68 else "rm")
    matches = [r for r in row["pairs"] if r["trial"] == 5]
    if len(matches) != 6 or not all(r["passed"] for r in matches):
        raise ValueError("pair mismatch")
    for i, r in enumerate(matches):
        y = 310 + 62 * i
        a, b = r["baseline"], r["candidate"]
        p.text(68, y, r["setting"].capitalize() + f" {i // 2 + 1}", 25)
        p.text(391, y, f"{a:.4f}", 26, p.sub, "mono", "rm")
        p.line([(656, y), (1168, y)], p.rule, 7)
        f = ease((t - 0.2 - 0.71 * i) / 0.7)
        if f:
            p.text(603, y, f"{b:.4f}", 26, p.accent, "mono", "rm")
            p.line([(656, y), (656 + 512 * (1 - b / a) * f, y)], p.accent, 10)
        if f == 1:
            p.text(1366, y, f"{1 - b / a:.1%}", 31, p.accent, "bold", "rm")


def tickets(p, t, detail):
    result, jobs = detail
    p.header("Online packing   /   Generated streams", 4)
    p.text(68, 163, "One failure frees the remaining checks", 47, style="bold")
    p.text(68, 225, "Each dot is one required comparison in the shuffled order", 24, p.sub)
    count = round(ease((t - 0.2) / 5.4) * len(jobs))
    for i, name in enumerate(result["order"]):
        x = 68 + 417 * (i // 10)
        y = 284 + 40 * (i % 10)
        p.text(x, y, "Trial " + name, 21, p.ink, "medium")
        bought = [ok for trial, ok in jobs[:count] if name == trial]
        for j in range(6):
            fill = p.rule if j >= len(bought) else p.accent if bought[j] else WARM
            p.dot(x + 130 + 34 * j, y, 10, fill)
        if len(bought) == 6 and all(bought):
            p.text(x + 330, y, "Pass", 19, p.accent, "bold")
    p.text(960, 323, f"{count} / {result['budget']}", 60, p.accent, "bold")
    p.text(960, 389, "Candidate checks used", 26, p.sub)
    for i, (tone, text) in enumerate([(p.accent, "Passed"), (WARM, "Failed"), (p.rule, "Unspent")]):
        p.dot(977, 486 + i * 48, 10, tone)
        p.text(1006, 486 + i * 48, text, 24)


def price(p, t):
    p.header("Worst-case budget", 5)
    p.text(68, 162, "What if only one of 20 rejects would pass?", 48, style="bold", width=1310)
    p.text(
        68,
        231,
        "Six mandatory checks per trial. At most a 5% chance of missing every winner.",
        29,
        p.sub,
    )
    old = 6 * RescueDesign(20, 20, 1).minimum
    new = SequentialAudit(20, 6, 1).minimum
    for i, (n, c, name) in enumerate(
        [
            (old, p.sub, "Reserve whole tests"),
            (new, p.accent, "Shuffle checks and stop at a failure"),
        ]
    ):
        y = 328 + 145 * i
        p.text(68, y, name, 28, c, "medium")
        p.line([(68, y + 55), (1135, y + 55)], p.rule, 30)
        f = ease((t - 0.15 - i * 1.2) / 1.25)
        if f:
            p.line([(68, y + 55), (68 + 1067 * n * f / old, y + 55)], c, 30)
        if f == 1:
            p.text(1350, y + 54, n, 55, c, "bold", "rm")
    if t > 3:
        p.text(
            68,
            634,
            f"{old - new} fewer checks to reserve at the same risk limit",
            34,
            p.accent,
            "bold",
        )


def study(p, t, stats):
    p.header("Matched training work", 6)
    p.text(68, 169, "What survived across 136 searches?", 48, style="bold")
    p.text(68, 232, "17 datasets. Average number of recovered recipes per search.", 28, p.sub)
    for x, title in [(845, "Initial sample"), (1312, "After refill")]:
        p.text(x, 328, title, 25, p.sub, "medium", "rm")
    for i, (key, label) in enumerate(
        [
            ("uniform", "Uniform sample"),
            ("ranked", "Ranked audit"),
            ("greedy-slope", "Greedy slope"),
        ]
    ):
        c = p.accent if key == "ranked" else p.ink
        y = 403 + i * 85
        p.text(68, y, label, 33, c, "bold" if key == "ranked" else "medium")
        for x, field, delay in [(845, "sample", 0), (1312, "hits", 1.55)]:
            if t > delay + 0.1 + 0.37 * i:
                p.text(x, y, f"{stats[key][field]:.3f}", 41, c, "bold", "rm")
        p.line([(68, y + 42), (1372, y + 42)])
    p.text(68, 659, "Each method was charged 6,544 training units per search.", 24, p.sub)


def close(p, t):
    p.header("Reproduce the decision", 7)
    p.text(68, 218, "Inspect the checks behind a decision", 51, p.ink, "bold", width=1300)
    p.text(68, 341, "Replay a recovery and a baseline decision", 28, p.sub)
    p.text(68, 408, "./reproduce rescue", 45, p.accent, "mono")
    p.text(68, 526, "Start a local packing audit", 28, p.sub)
    p.text(68, 588, "python3 -m examples.packing.retest", 41, p.accent, "mono", width=1268)
    p.text(68, 663, "github.com/nazeeh111/AutoResearch-X", 23, p.sub, "medium")


def render(out, mode):
    out.mkdir(parents=True, exist_ok=False)
    ok, no = replay("mux6/7"), replay("appendicitis/1")
    detail = packing()
    values = read(ROOT / "analysis.json")["report"]["overall"]

    def frame(i, t, scale=1):
        p = Page(i in (0, 2, 4, 6), scale)
        if i == 0:
            rank(p, t, ok, 5, True)
        if i == 1:
            pairs(p, t, ok)
        if i == 2:
            rank(p, t, no, 19, False)
        if i == 3:
            tickets(p, t, detail)
        if i == 4:
            price(p, t)
        if i == 5:
            study(p, t, values)
        if i == 6:
            close(p, t)
        p.caption(BEFORE[i] if i in BEFORE and t < 4 else CUES[i][-1])
        return p.image

    start = 0
    text = ["WEBVTT", ""]
    for i, (duration, active, caption) in enumerate(CUES):
        offset = 0
        if i in BEFORE:
            text.extend([f"{clock(start)} --> {clock(start + 4)}", BEFORE[i], ""])
            offset = 4
        text.extend([f"{clock(start + offset)} --> {clock(start + duration)}", caption, ""])
        start += duration
        if mode == "preview":
            for t in (1, active):
                frame(i, t, 2).resize((960, 540), Image.Resampling.LANCZOS).save(
                    out / f"{i}-{t}.png"
                )
    (out / "rescue.vtt").write_text("\n".join(text))
    frame(0, 5, 2).resize((W, H), Image.Resampling.LANCZOS).save(out / "rescue.png")
    if mode == "preview":
        return
    movie = out / "rescue.mp4"
    ff = shlex.split(os.environ.get("FFMPEG", "ffmpeg"))
    cmd = ff + [
        "-nostdin",
        "-v",
        "error",
        "-n",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{W}x{H}",
        "-r",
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
        str(movie),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as stream:
        for i, (length, stop, _) in enumerate(CUES[:1] if mode == "test" else CUES):
            for j in range(FPS * length):
                if j <= math.ceil(stop * FPS):
                    pixels = frame(i, j / FPS).tobytes()
                stream.stdin.write(pixels)
            print("scene", i + 1, flush=True)
        stream.stdin.close()
        if stream.wait():
            raise RuntimeError("encoding failed")
    subprocess.run(
        ff + ["-v", "error", "-xerror", "-threads", "1", "-i", str(movie), "-f", "null", "-"],
        check=True,
    )
    print("Decoded", movie.stat().st_size, "bytes")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--mode", choices=("preview", "test", "movie"), default="preview")
    args = cli.parse_args()
    render(args.out, args.mode)
