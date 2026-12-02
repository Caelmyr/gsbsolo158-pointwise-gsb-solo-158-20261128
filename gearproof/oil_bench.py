"""Procedural GP-158 teaching bench photographs (158x100).

Renders the same evidence layout described for the reusable oil order:
three horizontal collection rulers on original rows 36/51/66 with columns
20..137, the bench-number mark at (21,86) and the supply mark at (138,86),
plus ordinary red axle/wheel dye prints away from the ruler rows so the
ruler reader must use the fixed geometry instead of every red pixel.

These images are synthetic exercise originals; the workbench measures the
raster evidence exactly as it would an imported photograph.
"""

from io import BytesIO

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .frame import Frame, Scene
from .render import png_bytes

WIDTH, HEIGHT = 158, 100
RULER_ROWS = (36, 51, 66)
COL_START, COL_END = 20, 137
BENCH_POINT = (21, 86)
SUPPLY_POINT = (138, 86)

RED_DYE = (212, 64, 52)
BENCH_MARK_RGB = (44, 96, 158)     # blue bench-number sticker
SUPPLY_MARK_RGB = (226, 158, 40)   # amber supply tag
BACKGROUND = (50, 51, 55)
RULER_TRACK = (67, 68, 73)
GEAR_METAL = (120, 116, 108)

# Red dye on axle/wheel parts; deliberately outside the three ruler rows.
DISTRACTOR_PRINTS = (
    (56, 18, 8, 4), (108, 23, 6, 5), (132, 16, 5, 4),
    (72, 74, 9, 4), (118, 71, 6, 4), (30, 75, 6, 4),
)
GEAR_SHAPES = (
    ((40, 8, 92, 30), (88, 84, 132, 94)),
)


def render_bench(lengths, *, seed=15820, noise=1.4, mark_colours=None,
                 distractors=True, mark_size=3, red_rgb=RED_DYE, erase=None):
    """Render one 158x100 bench photo.

    lengths: (left_grids, right_grids, bypass_grids) of continuous red runs
    starting at column 20 on rows 36/51/66 (one grid = one original column).
    erase: optional iterable of (row, col_start, col_end) rectangles painted
    back to the track colour before noise, for missing-evidence exercises.
    Returns (rgb_uint8, valid_bool).
    """
    if len(lengths) != 3:
        raise ValueError("lengths must be (left, right, bypass) grid counts")
    image = Image.new("RGB", (WIDTH, HEIGHT), BACKGROUND)
    draw = ImageDraw.Draw(image)

    for box in GEAR_SHAPES:
        for left, top, right, bottom in box:
            draw.rounded_rectangle((left, top, right, bottom), radius=6, fill=(58, 58, 62),
                                   outline=GEAR_METAL, width=1)
    if distractors:
        for cx, cy, rx, ry in DISTRACTOR_PRINTS:
            draw.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=red_rgb)
            draw.line((cx - rx + 1, cy, cx + rx - 1, cy), fill=(229, 80, 68), width=1)

    # Ruler tracks (a shallow strip around each original row).
    for row in RULER_ROWS:
        draw.rectangle((COL_START - 2, row - 2, COL_END + 2, row + 2), fill=RULER_TRACK)
        draw.line((COL_START - 2, row + 3, COL_END + 2, row + 3), fill=(96, 94, 90), width=1)
        draw.line((COL_START - 2, row - 3, COL_END + 2, row - 3), fill=(40, 41, 44), width=1)

    # The measured continuous red segments on the exact original rows.
    for row, grids in zip(RULER_ROWS, lengths, strict=True):
        if grids and grids > 0:
            draw.rectangle((COL_START, row, COL_START + int(grids) - 1, row), fill=red_rgb)
            # A slightly brighter wet core keeps the old threshold decisive.
            if grids >= 2:
                draw.line((COL_START + 1, row, COL_START + int(grids) - 2, row),
                          fill=(228, 82, 68), width=1)

    if erase:
        for row, c0, c1 in erase:
            draw.rectangle((c0, row - 1, c1, row + 1), fill=RULER_TRACK)

    colours = mark_colours or {}
    bench_colour = colours.get("bench", BENCH_MARK_RGB)
    supply_colour = colours.get("supply", SUPPLY_MARK_RGB)
    # A solid patch whose exact clicked centre and the radius-1 disk are the
    # mark fill; the dark perimeter sits at +/-2 and never reaches the sample.
    half = max(2, mark_size // 2)
    bx, by = BENCH_POINT
    sx, sy = SUPPLY_POINT
    for (mx, my, colour) in ((bx, by, bench_colour), (sx, sy, supply_colour)):
        draw.rectangle((mx - half, my - half, mx + half, my + half), fill=colour,
                       outline=(28, 29, 33), width=1)
        draw.rectangle((mx - half + 1, my - half + 1, mx + half - 1, my + half - 1), fill=colour)

    pixels = np.asarray(image).astype(float)
    if noise:
        rng = np.random.default_rng(seed)
        pixels += rng.normal(0.0, float(noise), pixels.shape)
    rgb = np.rint(np.clip(pixels, 0, 255)).astype(np.uint8)
    valid = np.ones((HEIGHT, WIDTH), dtype=bool)
    return rgb, valid


def bench_frame(lengths, *, name="GP-158 oil bench", captured_at=None, notes="", **kwargs):
    """Build a stored-style Frame for a rendered teaching bench photograph."""
    from datetime import datetime, timezone

    rgb, valid = render_bench(lengths, **kwargs)
    stamp = captured_at or datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc).isoformat()
    metadata = Scene.read({
        "name": name, "captured_at": stamp,
        "orientation": "upright", "light_mode": "reflected",
        "instrument": "GP-158 low-speed gear teaching bench with three collection rulers",
        "specimen_kind": "coupon", "specimen_part": "inspection-rail",
        "mm_per_pixel": 0.02,
        "notes": notes or "Synthetic GP-158 oil-distribution exercise original.",
    }, synthetic=True)
    return Frame(rgb, valid, metadata)


def png_bytes_rgb(rgb):
    return png_bytes(np.asarray(rgb, dtype=np.uint8))


def fixture_set():
    """The five task vectors plus a wrong-mark and an unreadable-control image."""
    return {
        "original": {"lengths": (13, 13, 102), "seed": 15801,
                     "expected": {"left": 13, "right": 13, "bypass": 102}},
        "return_left_lock": {"lengths": (34, 3, 100), "seed": 15802,
                              "expected": {"left": 34, "right": 3, "bypass": 100},
                              "install": "x≈0.70 lock-left"},
        "return_right_lock": {"lengths": (3, 34, 100), "seed": 15803,
                               "expected": {"left": 3, "right": 34, "bypass": 100},
                               "install": "x≈0.30 lock-right"},
        "conflict_control": {"lengths": (35, 35, 102), "seed": 15804,
                              "expected": {"left": 35, "right": 35, "bypass": 102},
                              "note": "two mirror installs mixed in one photo"},
        "wrong_mark": {"lengths": (34, 3, 100), "seed": 15805,
                        "mark_colours": {"supply": (20, 20, 20)},
                        "note": "supply mark RGB does not match the original tag"},
    }


def _font(size):
    for path in (
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        try:
            return ImageFont.truetype(path, size)
        except (OSError, IOError):
            continue
    return ImageFont.load_default(size=size)


def _wrap(draw, text, font, max_width):
    words = str(text).split()
    lines, current = [], ""
    for word in words:
        candidate = (current + " " + word).strip()
        if draw.textlength(candidate, font=font) <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


def order_sheet_png(report, original_frame=None):
    """Render a printable reusable order sheet (image evidence + decision + readings)."""
    geom = report["geometry"]
    scale = 5
    img_w, img_h = geom["width"] * scale, geom["height"] * scale
    body_w = 940
    margin = 24
    text_w = body_w - 2 * margin
    f_title, f_head, f_body, f_small = _font(26), _font(17), _font(15), _font(13)

    decision = report["decision"]
    primary = decision["promised_sides"][0]
    g = decision["guarantees"][primary]
    side_name = {"left": "LEFT tooth (x)", "right": "RIGHT tooth (1-x)"}.get(primary, primary)
    header_lines = [
        ("GearProof - Oil Distribution Order (GP-158 three-ruler bench)", f_title, (24, 44, 52), 34),
        (f"Locked tongue x = {decision['lock_x']:.2f} | promised branch: {side_name} | "
         f"target {decision['target_oil']:g} oil unit(s)", f_head, (38, 74, 60), 24),
        (f"Robust guarantee over P in [{decision['pressure_range'][0]:g},{decision['pressure_range'][1]:g}] "
         f"and x in [{decision['position_range'][0]:g},{decision['position_range'][1]:g}]: worst P="
         f"{g['worst_pressure']:g} -> {side_name.lower()} delivery {g['worst_amount']:.4f} >= "
         f"{decision['target_oil']:g} (margin {g['margin_to_target']:+.4f}). "
         f"Both sides cannot be guaranteed at one x (left needs x>={decision['left_guarantee_x_min']:.4f}, "
         f"right needs x<={decision['right_guarantee_x_max']:.4f}); the deferred side needs another supply.",
         f_body, (60, 64, 60), 21),
    ]
    stats = report["statistics"]
    header_lines.append((
        f"Original trial grids L/R/B = {stats['left_grids']}/{stats['right_grids']}/{stats['bypass_grids']} "
        f"-> bypass pressure P = {stats['pressure_factor_P']:.2f}; joint fit x = {stats['joint_tongue_x']:.3f}.",
        f_body, (30, 50, 60), 21))
    header_lines.append((
        f"Identity marks checked against the original photo: bench @(21,86) RGB {stats['bench_mark_rgb']}; "
        f"supply tag @(138,86) RGB {stats['supply_mark_rgb']}.",
        f_small, (70, 70, 70), 19))

    draw_tmp = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    laid_header = []
    header_h = margin
    for text, font, colour, line_gap in header_lines:
        for line in _wrap(draw_tmp, text, font, text_w):
            laid_header.append((line, font, colour))
            header_h += line_gap if font is not f_title else 36
        header_h += 6
    header_h += 6

    table_top_gap = 18
    table_rows_h = 22 * (len(report["rulers"]) + 1) + 10
    footer_lines = _wrap(draw_tmp,
        "Next shift: install the tongue at the locked x above, run the same timed flow on the same bench, "
        "import the new collection photo with its support, click the bench and supply marks, and run "
        "Verify finding. The sign-off requires one shared (x, P) and every compatible reading to meet the "
        "promised branch; mark mismatch, ruler conflict or unmet commitment is rejected; missing key readings "
        "are pending supplement.", f_body, text_w)
    footer_h = len(footer_lines) * 21 + 10
    body_h = header_h + img_h + table_top_gap + 34 + table_rows_h + footer_h + margin
    body = Image.new("RGB", (body_w, body_h), (248, 246, 240))
    draw = ImageDraw.Draw(body)

    y = margin
    for line, font, colour in laid_header:
        draw.text((margin, y), line, font=font, fill=colour)
        y += 36 if font is f_title else (24 if font is f_head else (21 if font is f_body else 19))
    y += 6

    if original_frame is not None:
        base = Image.fromarray(original_frame.rgb).resize((img_w, img_h), Image.Resampling.NEAREST)
        img_x = (body_w - img_w) // 2
        body.paste(base, (img_x, y))
        for spec in geom["rulers"]:
            ry = spec["row"] * scale
            draw.line((img_x + spec["zero"][0] * scale, y + ry,
                       img_x + spec["col_end"] * scale, y + ry), fill=(240, 230, 160), width=1)
        for key, colour in (("bench", (44, 96, 158)), ("supply", (226, 158, 40))):
            mx, my = geom["marks"][key]["point"]
            cx, cy = img_x + mx * scale + scale // 2, y + my * scale + scale // 2
            draw.ellipse((cx - 7, cy - 7, cx + 7, cy + 7), outline=(255, 240, 180), width=2)
    else:
        draw.rectangle((margin, y, body_w - margin, y + img_h), fill=(40, 42, 46))
    y += img_h + table_top_gap

    draw.text((margin, y),
              "Ruler readings (original grids; 1 grid = 0.01 unit; nearest grid, +/-0.5 grid):",
              font=f_head, fill=(24, 44, 52))
    y += 30
    x_positions = (margin, margin + 100, margin + 150, margin + 220, margin + 300, margin + 470)
    headings = ("ruler", "row", "grids", "oil", "interval", "first empty grid evidence")
    for x, text in zip(x_positions, headings, strict=True):
        draw.text((x, y), text, font=f_small, fill=(90, 60, 40))
    y += 22
    for row in report["rulers"]:
        values = (row["ruler"], str(row["row"]), str(row["grids"]), f"{row['oil_units']:.2f}",
                  f"[{row['amount_low']:.3f},{row['amount_high']:.3f}]",
                  f"col {row['first_empty_col']} RGB {row['first_empty_rgb']} sig {row['first_empty_signal']}")
        for x, text in zip(x_positions, values, strict=True):
            draw.text((x, y), str(text)[:70], font=f_small, fill=(40, 40, 40))
        y += 22
    y += 12
    for line in footer_lines:
        draw.text((margin, y), line, font=f_body, fill=(38, 74, 60))
        y += 21
    return png_bytes(np.asarray(body))
