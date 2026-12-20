"""Render the README promotion-gate figure and the GitHub social preview."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FONT = Path("/usr/share/fonts/truetype/macos")
FALLBACK = Path("/usr/share/fonts/truetype/dejavu")


def face(name, size):
    path = FONT / name
    if path.is_file():
        return ImageFont.truetype(str(path), size)
    bold = "Bold" in name
    fallback = FALLBACK / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")
    return ImageFont.truetype(str(fallback), size)


def rounded(draw, box, radius, fill, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def text(draw, xy, value, font, fill, anchor="lt"):
    draw.text(xy, value, font=font, fill=fill, anchor=anchor)


def arrow(draw, x0, x1, y, fill):
    draw.line((x0, y, x1 - 10, y), fill=fill, width=3)
    draw.polygon([(x1 - 12, y - 7), (x1, y), (x1 - 12, y + 7)], fill=fill)


def render_gate(path):
    scale = 2
    w, h = 1680 * scale, 760 * scale
    im = Image.new("RGB", (w, h), "#F7F9F6")
    draw = ImageDraw.Draw(im)
    s = scale

    kicker = face("Inter-Medium.ttf", 18 * s)
    title = face("Inter-Bold.ttf", 36 * s)
    body = face("Inter-Regular.ttf", 20 * s)
    stage_kicker = face("Inter-SemiBold.ttf", 16 * s)
    stage_title = face("Inter-Bold.ttf", 24 * s)
    stage_body = face("Inter-Regular.ttf", 16 * s)
    panel_title = face("Inter-Bold.ttf", 22 * s)
    seed = face("Inter-SemiBold.ttf", 15 * s)
    outcome_kicker = face("Inter-SemiBold.ttf", 16 * s)
    outcome = face("Inter-Bold.ttf", 30 * s)

    text(draw, (56 * s, 40 * s), "AUTORESEARCH-X  /  PAIRED-SEED PROMOTION GATE", kicker, "#52696A")
    text(draw, (56 * s, 78 * s), "A patch ships only after every seed holds", title, "#142B2A")
    text(
        draw,
        (56 * s, 122 * s),
        "Search stays inside a declared scope. Confirmation uses fresh paired starts. The original stays if any pair fails.",
        body,
        "#52696A",
    )

    stages = [
        (
            56,
            "1  BASELINE",
            "Reproduce the start",
            "Pin the Git revision and score",
            "the original recipe first.",
        ),
        (
            456,
            "2  SEARCH",
            "Edit a declared scope",
            "The agent chooses allowed",
            "values. Part of the budget waits.",
        ),
        (
            856,
            "3  FREEZE",
            "Lock the nomination",
            "All searches stop before any",
            "test worker starts.",
        ),
        (
            1256,
            "4  CONFIRM",
            "Fresh paired starts",
            "Matched seeds in the original",
            "and shifted settings.",
        ),
    ]
    widths = [340, 340, 340, 368]
    for (x, label, heading, line1, line2), width in zip(stages, widths):
        rounded(draw, (x * s, 168 * s, (x + width) * s, 300 * s), 16 * s, "#FFFFFF", "#DCE3DF", 2)
        text(draw, ((x + 24) * s, 196 * s), label, stage_kicker, "#007364")
        text(draw, ((x + 24) * s, 226 * s), heading, stage_title, "#142B2A")
        text(draw, ((x + 24) * s, 262 * s), line1, stage_body, "#52696A")
        text(draw, ((x + 24) * s, 284 * s), line2, stage_body, "#52696A")

    arrow(draw, 396 * s, 456 * s, 234 * s, "#8AA09A")
    arrow(draw, 796 * s, 856 * s, 234 * s, "#8AA09A")
    arrow(draw, 1196 * s, 1256 * s, 234 * s, "#8AA09A")

    rounded(draw, (56 * s, 332 * s, 1624 * s, 560 * s), 18 * s, "#FFFFFF", "#DCE3DF", 2)
    text(draw, (80 * s, 360 * s), "Held-out pairs, five seeds per setting", panel_title, "#142B2A")
    text(
        draw,
        (80 * s, 392 * s),
        "Each candidate score is compared with the baseline on the same seed. No test score is returned to the proposer.",
        stage_body,
        "#52696A",
    )
    text(draw, (80 * s, 436 * s), "ORIGINAL", stage_kicker, "#007364")
    text(draw, (860 * s, 436 * s), "SHIFTED", stage_kicker, "#4865A4")
    for i in range(5):
        x = 80 + i * 134
        rounded(draw, (x * s, 460 * s, (x + 118) * s, 524 * s), 12 * s, "#E7F4F1")
        text(draw, ((x + 59) * s, 492 * s), f"seed {i + 1}", seed, "#007364", anchor="mm")
        x = 860 + i * 134
        rounded(draw, (x * s, 460 * s, (x + 118) * s, 524 * s), 12 * s, "#E8EDF7")
        text(draw, ((x + 59) * s, 492 * s), f"seed {i + 1}", seed, "#4865A4", anchor="mm")

    rounded(draw, (56 * s, 588 * s, 816 * s, 712 * s), 18 * s, "#007364")
    text(draw, (84 * s, 624 * s), "ALL PAIRS CLEAR THE MARGIN", outcome_kicker, "#D7F3EC")
    text(draw, (84 * s, 662 * s), "Promote the edit", outcome, "#FFFFFF")

    rounded(draw, (864 * s, 588 * s, 1624 * s, 712 * s), 18 * s, "#FFFFFF", "#DCE3DF", 2)
    text(draw, (892 * s, 624 * s), "ANY MISS OR INCOMPLETE CHECK", outcome_kicker, "#A54825")
    text(draw, (892 * s, 662 * s), "Keep the original", outcome, "#142B2A")

    im.resize((1680, 760), Image.Resampling.LANCZOS).save(path, "PNG", optimize=True)


def render_badge(path, label, fill, ink, width):
    scale = 3
    height = 28
    im = Image.new("RGBA", (width * scale, height * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(im)
    rounded(draw, (0, 0, width * scale - 1, height * scale - 1), 6 * scale, fill)
    font = face("Inter-SemiBold.ttf", 12 * scale)
    text(draw, (width * scale / 2, height * scale / 2), label, font, ink, anchor="mm")
    im.resize((width, height), Image.Resampling.LANCZOS).save(path, "PNG", optimize=True)


def render_social(path):
    scale = 2
    w, h = 1280 * scale, 640 * scale
    im = Image.new("RGB", (w, h), "#0B1413")
    draw = ImageDraw.Draw(im)
    s = scale

    # subtle frame
    rounded(draw, (24 * s, 24 * s, 1256 * s, 616 * s), 28 * s, "#101C1B", "#1E3330", 2)

    kicker = face("Inter-SemiBold.ttf", 18 * s)
    title = face("Inter-Bold.ttf", 64 * s)
    subtitle = face("Inter-Medium.ttf", 26 * s)
    chip = face("Inter-SemiBold.ttf", 16 * s)
    small = face("Inter-Regular.ttf", 16 * s)
    card_title = face("Inter-Bold.ttf", 20 * s)
    card_body = face("Inter-Regular.ttf", 15 * s)
    outcome = face("Inter-Bold.ttf", 18 * s)

    text(draw, (72 * s, 78 * s), "PAIRED-SEED VERIFICATION", kicker, "#8BE7CA")
    text(draw, (72 * s, 128 * s), "AutoResearch-X", title, "#F4FFFB")
    text(
        draw,
        (72 * s, 214 * s),
        "Paired-seed verification for autonomous Git experiments",
        subtitle,
        "#C5D5D1",
    )

    chips = [
        (72, "MIT license", "#0F3D36", "#8BE7CA"),
        (196, "Python 3.12+", "#163044", "#9ED0F0"),
        (352, "Offline demo", "#1A3348", "#B7D4F0"),
    ]
    for x, label, fill, ink in chips:
        width = 108 if label != "Offline demo" else 128
        if label == "Python 3.12+":
            width = 140
        rounded(draw, (x * s, 268 * s, (x + width) * s, 304 * s), 10 * s, fill)
        text(draw, ((x + width / 2) * s, 286 * s), label, chip, ink, anchor="mm")

    text(
        draw,
        (72 * s, 348 * s),
        "A nominated edit must beat the baseline on every seed",
        small,
        "#9BB0AB",
    )
    text(
        draw,
        (72 * s, 372 * s),
        "in both settings. A failed check keeps the original.",
        small,
        "#9BB0AB",
    )

    # promotion-gate visual
    rounded(draw, (72 * s, 416 * s, 1208 * s, 576 * s), 18 * s, "#0C1817", "#23403B", 2)
    steps = [
        (96, "Baseline"),
        (292, "Search"),
        (488, "Freeze"),
        (684, "Confirm"),
    ]
    for i, (x, label) in enumerate(steps):
        rounded(draw, (x * s, 444 * s, (x + 156) * s, 500 * s), 12 * s, "#16302C")
        text(draw, ((x + 78) * s, 472 * s), label, card_title, "#F4FFFB", anchor="mm")
        if i < 3:
            arrow(draw, (x + 164) * s, (x + 188) * s, 472 * s, "#8BE7CA")

    rounded(draw, (900 * s, 436 * s, 1184 * s, 492 * s), 12 * s, "#007364")
    text(draw, (1042 * s, 464 * s), "Promote edit", outcome, "#FFFFFF", anchor="mm")
    rounded(draw, (900 * s, 504 * s, 1184 * s, 552 * s), 12 * s, "#2A1C18", "#A54825", 2)
    text(draw, (1042 * s, 528 * s), "Keep original", outcome, "#F0C2B4", anchor="mm")

    text(draw, (96 * s, 528 * s), "5 seeds  ·  original + shifted", card_body, "#8BE7CA")
    text(draw, (96 * s, 552 * s), "Every pair must clear the margin", card_body, "#9BB0AB")

    im.resize((1280, 640), Image.Resampling.LANCZOS).save(path, "PNG", optimize=True)


def main():
    docs = ROOT / "docs"
    assets = ROOT / "assets"
    docs.mkdir(exist_ok=True)
    assets.mkdir(exist_ok=True)
    render_gate(docs / "promotion-gate.png")
    render_social(assets / "social-preview.png")
    render_badge(assets / "badge-license.png", "MIT license", "#0B3D36", "#F4FFFB", 92)
    render_badge(assets / "badge-python.png", "Python 3.12+", "#1B3A4B", "#F4FBFF", 108)
    render_badge(
        assets / "badge-offline.png",
        "Zero-dependency offline demo",
        "#1F4E79",
        "#F4F8FF",
        196,
    )
    print("Wrote", docs / "promotion-gate.png")
    print("Wrote", assets / "social-preview.png")


if __name__ == "__main__":
    main()
