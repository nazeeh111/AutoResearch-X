"""Typeset the recorded CLI walkthrough and measured learning curves into H.264.

Requires Pillow and FFmpeg (or imageio-ffmpeg). The font paths fall back to
DejaVu on Linux. No browser, network, model launch or platform recording API.
"""

from __future__ import annotations

import argparse
import functools
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.common import check, read  # noqa: E402

W, H = 1440, 810
INK, BODY, MUTED = "#122727", "#354C4B", "#576966"
BACK, RULE, PAPER = "#F5F6F2", "#D9DEDA", "#FFFFFF"
TEAL, NIGHT, POP = "#006B5C", "#102C2A", "#8BE7CA"
WARM, SLATE = "#AC4B2D", "#72858A"
SESSION = read(ROOT / "media/cli.json")
INSPECT, EXPLAIN, TRACE, SIM, COLD = SESSION["commands"]
SHOP = read(ROOT / "evidence/dispatch/decisions.json")["r000-arx"]
PATCH = (ROOT / "evidence/dispatch/patches/r000-arx.patch").read_text().splitlines()
check(
    COLD["result"] == read(ROOT / "evidence/rechecks/dispatch/r000-arx/readback.json"),
    "changed proof",
)
check(SHOP["verdict"] == COLD["result"]["verdict"] == "promote", "changed decision")
check(SIM["decision"]["verdict"] == "retain", "changed simulation")


@functools.lru_cache(None)
def font(size, bold=False, mono=False):
    path = Path("/System/Library/Fonts") / ("Menlo.ttc" if mono else "HelveticaNeue.ttc")
    if path.is_file():
        return ImageFont.truetype(str(path), size, index=int(bold))
    suffix = "Mono" if mono else ""
    suffix += "-Bold" if bold else ""
    return ImageFont.truetype("DejaVuSans" + suffix + ".ttf", size)


def label(draw, x, y, s, size=25, color=INK, *, bold=False, mono=False, width=None, anchor="la"):
    face = font(size, bold, mono)
    if width:
        while draw.textlength(s, font=face) > width and size > 16:
            size -= 1
            face = font(size, bold, mono)
    left, t, r, b = draw.textbbox((x, y), s, font=face, anchor=anchor)
    check(
        left >= 2 and r < W - 2 and t >= 2 and b < H - 2 and (not width or r - left <= width + 3),
        f"text exceeds frame {s}",
    )
    draw.text((x, y), s, font=face, fill=color, anchor=anchor)


def card(d, x, y, w, h, fill=PAPER):
    d.rounded_rectangle(
        (x, y, x + w, y + h), 18, fill=fill, outline=RULE if fill == PAPER else fill, width=1
    )


def logo(d):
    d.line([(66, 42), (82, 42), (99, 67), (111, 67)], fill="#8CA09D", width=5)
    d.line([(66, 67), (78, 67), (96, 42), (110, 42)], fill=TEAL, width=5)
    d.ellipse((104, 36, 116, 48), fill=TEAL)
    label(d, 132, 37, "AutoResearch-X", 26, bold=True)


def terminal(d, cmd, lines, *, x=68, y=208, width=1304, height=427, size=25, dy=40):
    card(d, x, y, width, height, NIGHT)
    label(d, x + 32, y + 26, "$ " + cmd, size, POP, mono=True, width=width - 64)
    d.line([(x + 32, y + 78), (x + width - 32, y + 78)], fill="#35615B", width=1)
    for i, line in enumerate(lines):
        text, kind = line if isinstance(line, tuple) else (line, 0)
        shade = {0: "#E8F0EB", 1: "#FFCFAD", 2: POP, 3: "#A0BBB7"}[kind]
        label(d, x + 32, y + 102 + dy * i, text, size, shade, mono=True, width=width - 64)
        check(102 + dy * i + size + 12 < height, "terminal line count")


def base(n, max_n, title, sub, caption, stage):
    image = Image.new("RGB", (W, H), BACK)
    d = ImageDraw.Draw(image)
    logo(d)
    label(
        d,
        1371,
        40,
        f"{n + 1:02}  /  {max_n:02}     {sub.upper()}",
        20,
        MUTED,
        mono=True,
        anchor="ra",
        width=730,
    )
    d.line([(68, 91), (1372, 91)], RULE, width=2)
    label(d, 67, 111, title, 55, bold=True, width=1300)
    d.line([(68, 672), (1372, 672)], RULE, width=2)
    label(d, 68, 699, caption, 28, BODY, width=1304)
    label(d, 68, 755, "Recorded CLI excerpts   /   elapsed time condensed", 18, MUTED, mono=True)
    if sub.startswith("Trace to RTL"):
        stamp = "Training  " + read(ROOT / "evidence/rtl/study.json")["base"]["commit"][:12]
    elif sub.startswith("Memory"):
        stamp = "Freeze  " + read(ROOT / "evidence/readout/choices.json")["freeze"][:12]
    elif sub.startswith("CPU byte"):
        stamp = "Training  " + read(ROOT / "evidence/bytes/study.json")["base"]["commit"][:12]
    else:
        stamp = "CLI  " + SESSION["checkout"][:12]
    label(d, 1372, 755, stamp, 18, MUTED, mono=True, anchor="ra")
    d.rectangle((0, H - 7, W, H), fill=RULE)
    d.rectangle((0, H - 7, int(W * (n + (stage + 1) / 3) / max_n), H), fill=TEAL)
    return image, d


def compare(d, stage):
    for index, key in enumerate(("final", "transfer")):
        s = SHOP["settings"][key]
        x = 68 + index * 664
        card(d, x, 208, 640, 427)
        label(d, x + 32, 234, ["Original workload", "Shifted workload"][index], 28, bold=True)
        label(
            d,
            x + 32,
            283,
            "Weighted minutes late    /    baseline = 100%",
            18,
            MUTED,
            mono=True,
            width=580,
        )
        for i, (k, name, shade) in enumerate(
            [("baseline", "Baseline", SLATE), ("candidate", "Proposed edit", TEAL)]
        ):
            if i > stage:
                continue
            y = 352 + 114 * i
            label(d, x + 32, y, name, 23, BODY)
            label(d, x + 607, y - 3, f"{s[k]:.3f}", 27, shade, mono=True, bold=True, anchor="ra")
            d.rounded_rectangle((x + 32, y + 44, x + 608, y + 60), 8, fill="#E8EFEB")
            length = 576 * s[k] / s["baseline"]
            d.rounded_rectangle((x + 32, y + 44, x + 32 + length, y + 60), 8, fill=shade)
        if stage == 2:
            weakest = min(s["gains"])
            label(
                d,
                x + 32,
                569,
                f"5 of 5 improved    /    smallest gain  +{weakest:.3f}",
                21,
                TEAL,
                bold=True,
                width=574,
            )


def chart(d, stage, study):
    name, main, alt, final, verdict = study
    card(d, 68, 208, 1304, 427)
    label(d, 102, 233, "Development loss during fresh confirmation runs", 26, bold=True)
    label(d, 1334, 237, "Original setting   /   five seeds", 20, MUTED, mono=True, anchor="ra")
    mi = min(main + alt) - 0.07
    ma = max(main + alt) + 0.07
    left, r, t, b = 178, 1148, 329, 554

    def x(i):
        return left + (r - left) * i / (len(main) - 1)

    def y(v):
        return b - (b - t) * (v - mi) / (ma - mi)

    for j in range(5):
        v = mi + (ma - mi) * j / 4
        d.line((left, y(v), r, y(v)), RULE, width=2)
        label(d, left - 18, y(v) - 12, f"{v:.2f}", 20, MUTED, mono=True, anchor="ra")
    for i in range(len(main)):
        label(d, x(i), 565, str(32 * (i + 1)), 19, MUTED, mono=True, anchor="ma")
    label(d, 654, 600, "Optimizer updates", 17, MUTED, anchor="ma")
    for n, (series, color, key) in enumerate([(main, SLATE, "Baseline"), (alt, TEAL, "Candidate")]):
        ix = 1 if stage == 0 else 3 if stage == 1 else 6
        pts = [(x(i), y(v)) for i, v in enumerate(series[:ix])]
        for px, py in pts:
            d.ellipse((px - 6, py - 6, px + 6, py + 6), fill=color)
        if len(pts) > 1:
            d.line(pts, fill=color, width=5)
        d.line([(106 + 273 * n, 296), (139 + 273 * n, 296)], color, width=5)
        label(d, 150 + 273 * n, 282, key, 21, color, bold=True)
    if stage == 2:
        label(d, 1335, 279, f"Held-out gain  {final:+.4f} bpb", 22, INK, anchor="ra", mono=True)
        # Pixel coordinates increase downward. Keep even tied endpoints legible.
        gap = y(alt[-1]) - y(main[-1])
        shift = max(0, (38 - abs(gap)) / 2) * (1 if gap >= 0 else -1)
        for series, color, offset in ((main, SLATE, -shift), (alt, TEAL, shift)):
            py = y(series[-1])
            center = py + offset
            d.line([(r + 9, py), (r + 35, center)], color, width=2)
            d.rectangle([r + 38, center - 14, r + 144, center + 14], fill=PAPER)
            label(
                d,
                r + 45,
                center,
                f"{series[-1]:.4f}",
                22,
                color,
                bold=True,
                mono=True,
                anchor="lm",
            )


def language(name):
    panel = ROOT / "evidence/bytes"
    result = read(panel / "decisions.json")[name]
    rows = read(panel / "traces" / (name + ".json"))["rows"]

    def curve(role):
        values = [r["curve"] for r in rows if r.get("role") == role and r["split"] == "final"]
        check(
            len(values) == 5 and all([k for k, _ in v] == list(range(32, 193, 32)) for v in values),
            "wrong curve",
        )
        return [statistics.fmean(v[i][1] for v in values) for i in range(6)]

    return (
        name,
        curve("baseline"),
        curve("candidate"),
        result["settings"]["final"]["mean_gain"],
        result["verdict"],
    )


def hardware(d, stage):
    source = ROOT / "evidence/hdl"
    row = read(source / "truth.json")["final-00-candidate"]
    raw = (source / "final-00-candidate.v").read_text().splitlines()
    index = 6
    bits = row["outputs"][index]
    tr = row["traces"][index]
    values = dict(zip(tr[::2], tr[1::2], strict=True))
    desired = "".join(values[str(i)] for i in range(7, -1, -1))
    check((bits, desired) == ("10110011", "10110001"), "changed demonstration circuit")
    check(row["correct_bits"] == 315 and row["exact"] == 35, "changed circuit batch")
    card(d, 68, 208, 1304, 427)
    label(d, 107, 236, "Generated Verilog   /   lut_6", 26, INK, bold=True)
    label(d, 1325, 237, "Step 144   /   first held-out batch", 21, MUTED, mono=True, anchor="ra")
    d.rounded_rectangle((106, 292, 1335, 363), 11, fill=NIGHT)
    line = raw[2 + index * 4 + 1].strip()
    check(bits in line, "netlist differs")
    label(d, 132, 310, line + "    assign y = T[i];", 25, POP, mono=True)
    for j, (name, y) in enumerate([("Address", 398), ("Expected", 469), ("Model", 540)]):
        if j > stage:
            continue
        label(d, 108, y + 6, name, 24, BODY, bold=True)
        for k in range(8):
            x = 366 + k * 125
            wrong = desired[k] != bits[k]
            if j == 2 and wrong:
                d.rounded_rectangle((x - 45, y - 6, x + 45, y + 52), 12, fill="#FFE5D9")
            value = [f"{7 - k:03b}", desired[k], bits[k]][j]
            label(
                d,
                x,
                y + 4,
                value,
                27 if j == 0 else 31,
                WARM if j == 2 and wrong else INK,
                anchor="ma",
                mono=True,
                bold=j == 2,
            )


def extensions(d, stage):
    info = read(ROOT / "evidence/readout/choices.json")["controls"]["schedule"]
    slots = [r for r in info["slots"] if r["observed"]["action"] == "extend"]
    changed = 0
    card(d, 68, 208, 795, 427)
    for k, x in enumerate((105, 280, 478, 676)):
        label(d, x, 238, ["Block", "s011", "s012", "s013"][k], 20, MUTED, mono=True)
    for i in range(6):
        y = 294 + i * 54
        label(d, 111, y, f"{i + 1:02d}", 23, INK, mono=True)
        steps = [r for r in slots if r["campaign"] == f"r{i:03d}-schedule"]
        check([r["trial"] for r in steps] == ["s011", "s012", "s013"], "wrong extension allocation")
        for j, r in enumerate(steps):
            observed = r["observed"]["parent"]
            alternate = r["alternate"]["parent"]
            check(
                r["alternate"]["action"] == "extend" and r["ranking"] == "forced",
                "inferred extension",
            )
            changed += int(r["move_changed"])
            active = r["move_changed"] and stage >= 1
            x = 200 + j * 200
            d.rounded_rectangle((x, y - 7, x + 186, y + 36), 8, fill=TEAL if active else "#F1F4F1")
            msg = (observed + " → " + alternate) if active else observed
            label(
                d,
                x + 93,
                y + 1,
                msg,
                22,
                "#FFFFFF" if active else MUTED,
                mono=True,
                anchor="ma",
                width=161,
            )
    check(changed == 7 and len(slots) == 18, "different readout")
    card(d, 885, 208, 487, 427, NIGHT)
    label(d, 927, 248, "Parent trial", 24, POP, mono=True)
    if stage >= 1:
        label(d, 927, 315, f"{changed} of {len(slots)}", 66, "#FFFFFF", bold=True)
        label(d, 927, 402, "extensions changed", 31, "#FFFFFF")
    if stage >= 2:
        d.line((927, 473, 1320, 473), fill="#426963", width=2)
        label(d, 927, 502, "Each cell revisits one choice.", 25, POP, width=398)
        label(d, 927, 545, "The earlier history stays fixed.", 25, POP, width=398)


def shots(training):
    result = [
        (
            "intro",
            6,
            "Would you keep this edit?",
            "Job shop   /   simulation",
            "One change to a scheduling rule. Two workloads. Five fresh starts in each.",
        ),
        (
            "inspect",
            8,
            "Set the limits before the search",
            "Read a Git snapshot",
            "The agent can change four constants. Half the time limit is reserved for confirmation.",
        ),
        (
            "diff",
            8,
            "Favor urgent, high-value jobs",
            "Hypothesis   /   s002",
            "The search proposes a change to the rule. The evaluator and the data stay outside the edit.",
        ),
        (
            "freeze",
            8,
            "Start the longer run from zero",
            "Frozen choice   /   r000-arx",
            "All searches finished before testing. Each paired job runs 24 batches, up from four.",
        ),
        (
            "compare",
            9,
            "Every pair improved. The target was missed.",
            "Paired results   /   r000-arx",
            "The patch qualifies. The shifted mean still exceeds the fixed target of 20 weighted minutes late.",
        ),
    ]
    if training:
        result.append(
            (
                "model",
                10,
                "Check a real training curve",
                "CPU byte decoder   /   " + training[0],
                "The curve uses development text. The held-out result and a second setting decide the outcome.",
            )
        )
    result.extend(
        [
            (
                "extensions",
                10,
                "Which model gets another 32 updates?",
                "Memory   /   byte decoder",
                "Each arrow shows how prior experiments changed the choice of which model to train longer.",
            ),
            (
                "hardware",
                9,
                "One wrong bit breaks this circuit",
                "Trace to RTL   /   Icarus Verilog",
                "315 of 320 bits were right. Only 35 of 40 circuits passed every input in this batch.",
            ),
            (
                "negative",
                8,
                "Keep the baseline when a gain disappears",
                "Analytic simulation",
                "In this separate simulation the candidate lost on both settings. No patch is released.",
            ),
            (
                "cold",
                9,
                "Rebuild the evidence from a clean clone",
                "Verification   /   job shop",
                "A separate worker repeated all 20 jobs. Every score matched the original record exactly.",
            ),
            (
                "end",
                7,
                "Replay the decision yourself",
                "Local CLI   /   Python 3.12+",
                "The offline demo uses Python and Git. The dashboard links decisions to costs, curves and diffs.",
            ),
        ]
    )
    return result


def frame(i, all_shots, training, stage):
    kind, duration, title, sub, caption = all_shots[i]
    image, d = base(i, len(all_shots), title, sub, caption, stage)
    if kind == "intro":
        card(d, 68, 208, 1304, 427, NIGHT)
        label(d, 111, 251, "A candidate can win the short test", 49, "#F2F7F1", bold=True)
        label(d, 111, 313, "and still fail on a different workload.", 49, "#F2F7F1", bold=True)
        for j, (tag, desc) in enumerate([("01", "Reproduce"), ("02", "Freeze"), ("03", "Confirm")]):
            if j > stage:
                break
            x = 111 + 423 * j
            d.line((x, 461, x + 360, 461), fill="#4C7C74", width=2)
            label(d, x, 487, tag, 21, POP, mono=True)
            label(d, x, 527, desc, 36, "#F3F7F3", bold=True)
    if kind == "inspect":
        plan = INSPECT["result"]
        original = json.dumps(plan, sort_keys=True, indent=2).splitlines()
        fields = (
            '"confirmation_jobs"',
            '"file"',
            '"max_usd"',
            '"max_worker_s"',
            '"proposal_calls"',
            '"reserve_seconds_each"',
        )
        lines = []
        for k in fields:
            line = next(v for v in original if v.strip().startswith(k))
            lines.append((line, 2 if "reserve" in k else 0))
        terminal(d, INSPECT["command"], lines[: [1, 3, 6][stage]], size=27, dy=47)
    if kind == "diff":
        for j, (sign, head, shade, bg) in enumerate(
            [("-", "Baseline", WARM, "#FFF1EB"), ("+", "Proposed edit", TEAL, "#E3F5ED")]
        ):
            x = 68 + 664 * j
            card(d, x, 208, 640, 427)
            label(d, x + 30, 236, head, 29, bold=True)
            label(d, x + 30, 290, "examples/dispatch/priority.py", 21, MUTED, mono=True)
            if stage < j:
                continue
            for k, v in enumerate(
                line for line in PATCH if line.startswith(sign) and not line.startswith(sign * 3)
            ):
                y = 357 + 59 * k
                d.rectangle((x + 18, y - 5, x + 620, y + 46), fill=bg)
                label(d, x + 30, y + 5, v, 25, shade, mono=True, width=576)
        if stage == 2:
            label(d, 765, 593, "Only these literal assignments can change", 19, TEAL, bold=True)
    if kind == "freeze":
        log = EXPLAIN["lines"]
        cmd = EXPLAIN["command"]
        lines = [
            (s, 2 if s.startswith(("Nomination", "Freeze", "Trace", "        start")) else 0)
            for s in log
            if s.startswith(
                (
                    "Revision",
                    "Freeze",
                    "Nomination",
                    "Active time",
                    "Model",
                    "Trace",
                    "        start",
                )
            )
        ]
        terminal(d, cmd, lines[: [3, 5, 7][stage]], size=25, dy=41)
    if kind == "compare":
        compare(d, stage)
    if kind == "model":
        chart(d, stage, training)
    if kind == "extensions":
        extensions(d, stage)
    if kind == "hardware":
        hardware(d, stage)
    if kind == "negative":
        lines = [
            (s, 1 if s.startswith(("Decision", "Original", "Shifted")) else 0)
            for s in SIM["lines"]
            if s.startswith(
                (
                    "Decision",
                    "synthetic",
                    "Setting",
                    "Original",
                    "Shifted",
                    "Every paired",
                    "Selected mean",
                )
            )
        ]
        terminal(d, SIM["command"], lines[: [2, 5, 7][stage]], size=24, dy=41)
    if kind == "cold":
        cmd = COLD["command"]
        r = COLD["result"]
        lines = [(cmd[cmd.index("--out") :], 3), ("", 0)]
        lines += [
            (s, 2 if any(tag in s for tag in ['"exact_scores"', '"max_error"', '"verdict"']) else 0)
            for s in json.dumps(r, sort_keys=True, indent=2).splitlines()
            if any(
                s.strip().startswith('"' + tag + '"')
                for tag in ("checked", "exact_scores", "max_error", "target_met", "verdict")
            )
        ]
        terminal(
            d,
            cmd[: cmd.index("--out")].rstrip() + " " + chr(92),
            lines[: [1, 4, 7][stage]],
            size=25,
            dy=41,
        )
    if kind == "end":
        card(d, 68, 208, 1304, 427, NIGHT)
        label(d, 108, 249, "github.com/nazeeh111/AutoResearch-X", 39, POP, bold=True)
        lines = [
            "$ ./reproduce",
            "$ python3 -m arx explain evidence/dispatch r000-arx",
            "$ python3 -m arx export evidence/dispatch --out runs/dispatch.html",
        ]
        for k, line in enumerate(lines[: stage + 1]):
            label(d, 108, 357 + 72 * k, line, 27, "#F8FBF7", mono=True, width=1220)
    return image


def stamp(s):
    return f"00:{s // 60:02d}:{s % 60:02d}.000"


def build(path, campaign, frames_only):
    path.mkdir(parents=True, exist_ok=False)
    model = language(campaign) if campaign else None
    program = shots(model)
    frames = []
    text = ["WEBVTT", ""]
    t = 0
    for i, (_, duration, title, sub, caption) in enumerate(program):
        for stage, hold in enumerate([1, 2, duration - 3]):
            name = f"shot-{i + 1:02d}-{stage}.png"
            frame(i, program, model, stage).save(path / name, compress_level=1)
            frames.extend([f"file '{name}'", f"duration {hold}"])
        text.extend([f"{stamp(t)} --> {stamp(t + duration)}", title, caption, ""])
        t += duration
    (path / "demo.vtt").write_text("\n".join(text))
    frames.append(f"file '{name}'")
    (path / "frames.txt").write_text("\n".join(frames) + "\n")
    print(f"{len(program)} scenes, {t} seconds", flush=True)
    if not frames_only:
        command = os.environ.get("FFMPEG")
        if not command:
            import imageio_ffmpeg

            command = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run(
            [
                command,
                "-nostdin",
                "-loglevel",
                "error",
                "-n",
                "-f",
                "concat",
                "-safe",
                "1",
                "-i",
                "frames.txt",
                "-t",
                str(t),
                "-vf",
                "fps=12,format=yuv420p",
                "-c:v",
                "libx264",
                "-threads",
                "1",
                "-preset",
                "veryfast",
                "-crf",
                "18",
                "-movflags",
                "+faststart",
                "demo.mp4",
            ],
            cwd=path,
            check=True,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("output", type=Path)
    p.add_argument("--campaign", help="byte study to feature in the curve scene")
    p.add_argument("--frames-only", action="store_true")
    args = p.parse_args()
    build(args.output, args.campaign, args.frames_only)
