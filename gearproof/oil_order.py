"""Reusable oil-distribution tongue order (分油单) on the Contact witness bench.

The GP-158 teaching photograph is a 158x100 raster carrying three horizontal
collection rulers (left tooth gap, right tooth gap, fixed bypass) and two
identity marks (bench number and this supply mark).  Every ruler is read from
the operator's zero position as the continuous run of solid old-red dye up
to the first solid-empty grid.  One original grid is 0.01 oil unit; quantities
are recorded to the nearest grid with half a grid allowed.

The physical calibration is shared by all three rulers of one timed flow:

    P      = fixed-bypass collection  (the flow pressure factor, 0.85..1.15)
    L      = P * x**3                (left effective gap is the tongue x)
    R      = P * (1 - x)**3          (right effective gap is 1 - x)
    x      in [0.20, 0.80]           (the tongue has one continuous real position)

The order saves the original reading, the joint adoption (one x and one P for
the whole trial) and the robust commitment for the locked side.  A later
return photograph is re-read from its own red/empty evidence and signed only
when it is explainable by one (x, P) and every compatible reality still meets
the promised branch.
"""

from dataclasses import dataclass
import math

import numpy as np
from scipy.optimize import least_squares

from .values import InputError, member, now_iso, value_range

SCHEMA = "gearproof.oil-order/v1"
VERIFY_SCHEMA = "gearproof.oil-verify/v1"

# GP-158 teaching bench standard grid (column = x, row = y; image is 158x100).
BENCH_WIDTH = 158
BENCH_HEIGHT = 100
RULER_ROWS = {"left": 36, "right": 51, "bypass": 66}
RULER_COL_START = 20
RULER_COL_END = 137
BENCH_MARK_POINT = [21, 86]
SUPPLY_MARK_POINT = [138, 86]

GRID_UNIT = 0.01          # one original ruler grid = 0.01 collection unit
HALF_GRID = 0.5           # nearest-grid recording allows half a grid
DYE_CUTOFF_DEFAULT = 0.25  # the old red-dye threshold used by Contact witness
TARGET_OIL_DEFAULT = 0.25  # each tooth face wants at least 0.25 unit
PRESSURE_RANGE = (0.85, 1.15)
POSITION_RANGE = (0.20, 0.80)
LOCK_MARGIN_X = 0.035      # engineering margin above the bare robust threshold

STATUS_ZH = {"signed": "签收", "rejected": "退回", "pending": "待补"}
SIDE_ZH = {"left": "左齿面（左有效缝 x）", "right": "右齿面（右有效缝 1−x）"}


def canonical_geometry():
    """The fixed GP-158 ruler/mark geometry given in the task specification."""
    return {
        "width": BENCH_WIDTH,
        "height": BENCH_HEIGHT,
        "rulers": [
            {"key": "left", "label": "左集油尺 · 左有效缝", "row": RULER_ROWS["left"],
             "zero": [RULER_COL_START, RULER_ROWS["left"]], "col_end": RULER_COL_END, "grid_px": 1},
            {"key": "right", "label": "右集油尺 · 右有效缝", "row": RULER_ROWS["right"],
             "zero": [RULER_COL_START, RULER_ROWS["right"]], "col_end": RULER_COL_END, "grid_px": 1},
            {"key": "bypass", "label": "固定旁路集油尺", "row": RULER_ROWS["bypass"],
             "zero": [RULER_COL_START, RULER_ROWS["bypass"]], "col_end": RULER_COL_END, "grid_px": 1},
        ],
        "marks": {
            "bench": {"label": "台号标", "point": list(BENCH_MARK_POINT), "aperture": 1},
            "supply": {"label": "本次供油标记", "point": list(SUPPLY_MARK_POINT), "aperture": 1},
        },
    }


def _deep_copy(value):
    import copy

    return copy.deepcopy(value)


def _point(value, label):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise InputError(f"{label} must be an [x, y] pixel point.")
    return [int(round(float(value[0]))), int(round(float(value[1])))]


def normalize_geometry(shape, params):
    """Merge request geometry overrides onto the canonical bench grid and check bounds."""
    params = params or {}
    geom = canonical_geometry()
    height, width = int(shape[0]), int(shape[1])
    geom["width"], geom["height"] = width, height

    override = params.get("geometry")
    if isinstance(override, dict):
        if isinstance(override.get("rulers"), list):
            by_key = {item.get("key"): item for item in override["rulers"] if isinstance(item, dict)}
            for spec in geom["rulers"]:
                item = by_key.get(spec["key"])
                if item is None and len(override["rulers"]) == 3:
                    idx = ["left", "right", "bypass"].index(spec["key"])
                    item = override["rulers"][idx]
                if isinstance(item, dict):
                    if item.get("row") is not None:
                        spec["row"] = int(item["row"])
                    if item.get("zero") is not None:
                        spec["zero"] = _point(item["zero"], spec["key"] + " zero")
                    elif item.get("zero_col") is not None:
                        spec["zero"] = [int(item["zero_col"]), spec["row"]]
                    if item.get("col_end") is not None:
                        spec["col_end"] = int(item["col_end"])
                    if item.get("grid_px") is not None:
                        spec["grid_px"] = max(1, int(item["grid_px"]))
        if isinstance(override.get("marks"), dict):
            for key, spec in geom["marks"].items():
                item = override["marks"].get(key)
                if isinstance(item, dict) and item.get("point") is not None:
                    spec["point"] = _point(item["point"], key + " mark")
                elif isinstance(item, (list, tuple)):
                    spec["point"] = _point(item, key + " mark")

    rows = params.get("rows", params.get("ruler_rows"))
    if isinstance(rows, (list, tuple)) and len(rows) == 3:
        for spec, row in zip(geom["rulers"], rows, strict=True):
            spec["row"] = int(row)
            spec["zero"][1] = spec["row"]
    col_start = params.get("col_start", params.get("zero_col"))
    if col_start is not None:
        col_start = int(col_start)
        for spec in geom["rulers"]:
            spec["zero"][0] = col_start
    if params.get("col_end") is not None:
        for spec in geom["rulers"]:
            spec["col_end"] = int(params["col_end"])
    zeros = params.get("zeros")
    if isinstance(zeros, dict):
        for spec in geom["rulers"]:
            if spec["key"] in zeros:
                spec["zero"] = _point(zeros[spec["key"]], spec["key"] + " zero")
    elif isinstance(zeros, (list, tuple)) and len(zeros) == 3:
        for spec, point in zip(geom["rulers"], zeros, strict=True):
            spec["zero"] = _point(point, spec["key"] + " zero")
    for key, alias in (("bench", "bench_point"), ("supply", "supply_point")):
        for candidate in (params.get(alias), params.get(key + "_mark"), params.get(key + "_point")):
            if candidate is not None:
                geom["marks"][key]["point"] = _point(candidate, key + " mark")
                break
    if params.get("mark_aperture") is not None:
        for spec in geom["marks"].values():
            spec["aperture"] = int(params["mark_aperture"])

    for spec in geom["rulers"]:
        y, zx, end = spec["row"], spec["zero"][0], spec["col_end"]
        zy = spec["zero"][1]
        if not (0 <= y < height and 0 <= zy < height):
            raise InputError(f"Ruler {spec['key']} row {y} is outside the {width}x{height} photo.")
        if zy != y:
            # The scan always follows the named original row; keep the clicked zero on it.
            spec["zero"][1] = y
        if not (0 <= zx < width and 0 < end < width and zx <= end):
            raise InputError(
                f"Ruler {spec['key']} columns {zx}..{end} are outside the {width}x{height} photo."
            )
        spec["grid_px"] = max(1, min(20, int(spec.get("grid_px", 1))))
    for key, spec in geom["marks"].items():
        x, y = spec["point"]
        if not (0 <= x < width and 0 <= y < height):
            raise InputError(f"The {key} mark point [{x},{y}] is outside the {width}x{height} photo.")
        spec["aperture"] = max(0, min(30, int(spec.get("aperture", 1))))
    return geom


def analysis_options(params):
    """Validated measurement and envelope parameters shared by order and verify."""
    params = params or {}
    p_min = value_range(params.get("p_min", PRESSURE_RANGE[0]), "Pressure factor lower bound", 0.01, 10)
    p_max = value_range(params.get("p_max", PRESSURE_RANGE[1]), "Pressure factor upper bound", 0.01, 10)
    x_min = value_range(params.get("x_min", POSITION_RANGE[0]), "Tongue position lower bound", 0.01, 0.99)
    x_max = value_range(params.get("x_max", POSITION_RANGE[1]), "Tongue position upper bound", 0.01, 0.99)
    if p_min >= p_max:
        raise InputError("The pressure range must have a lower and upper bound.")
    if x_min >= x_max:
        raise InputError("The tongue position range must have a lower and upper bound.")
    lock_x = params.get("lock_x")
    if lock_x is not None:
        lock_x = value_range(lock_x, "Locked tongue position", x_min, x_max)
    return {
        "dye_cutoff": value_range(params.get("dye_cutoff", DYE_CUTOFF_DEFAULT),
                                  "Old red-dye cutoff", 0.02, 0.99),
        "grid_unit": value_range(params.get("grid_unit", GRID_UNIT), "Oil unit per original grid", 1e-5, 1.0),
        "half_grid": value_range(params.get("half_grid", HALF_GRID), "Allowed half-grid recording", 0.0, 1.0),
        "target_oil": value_range(params.get("target_oil", TARGET_OIL_DEFAULT),
                                  "Required oil per tooth face", 0.0, 10.0),
        "p_min": p_min, "p_max": p_max, "x_min": x_min, "x_max": x_max,
        "lock_side": member(params.get("lock_side", "left"), ("left", "right"), "Locked guaranteed branch"),
        "lock_x": lock_x,
        "mark_rgb_tolerance": value_range(params.get("mark_rgb_tolerance", 60.0),
                                          "Mark RGB Euclidean tolerance", 0.0, 255.0),
        "mark_channel_tolerance": value_range(params.get("mark_channel_tolerance", 45.0),
                                              "Mark RGB channel tolerance", 0.0, 255.0),
    }


def red_signal(rgb):
    """Same old red-dye cue as Contact witness: R - max(G, B) on [0,1] channels."""
    colour = np.asarray(rgb, dtype=float) / 255.0
    red, green, blue = np.moveaxis(colour, -1, 0)
    return red - np.maximum(green, blue)


def _frame_planes(frame):
    rgb = np.asarray(frame.rgb)
    valid = np.asarray(frame.valid, dtype=bool)
    if rgb.ndim != 3 or rgb.shape[2] != 3:
        raise InputError("The collection photo must be an RGB image.")
    if valid.shape != rgb.shape[:2]:
        raise InputError("The detector support must match the photo grid.")
    return rgb, valid


def read_mark(rgb, valid, point, aperture=1):
    """Original RGB point/patch reading for a bench or supply identity mark."""
    x, y = int(point[0]), int(point[1])
    height, width = rgb.shape[:2]
    result = {"point": [x, y], "aperture": int(aperture), "readable": False,
              "centre_rgb": None, "median_rgb": None, "centre_signal": None,
              "valid_pixels": 0, "requested_pixels": 0}
    if not (0 <= x < width and 0 <= y < height):
        result["problem"] = "mark_out_of_frame"
        return result
    radius = max(0, min(30, int(aperture)))
    y0, y1 = max(0, y - radius), min(height, y + radius + 1)
    x0, x1 = max(0, x - radius), min(width, x + radius + 1)
    rows, cols = np.ogrid[y0:y1, x0:x1]
    disk = (rows - y) ** 2 + (cols - x) ** 2 <= radius ** 2
    good = disk & valid[y0:y1, x0:x1]
    pixels = rgb[y0:y1, x0:x1][good]
    signal = red_signal(rgb)
    result["requested_pixels"] = int(disk.sum())
    result["valid_pixels"] = int(len(pixels))
    result["centre_rgb"] = [int(v) for v in rgb[y, x].tolist()] if bool(valid[y, x]) else None
    result["centre_signal"] = round(float(signal[y, x]), 4)
    if len(pixels):
        median = np.median(pixels, axis=0)
        result["median_rgb"] = [int(round(float(v))) for v in median]
        result["readable"] = True
    else:
        result["problem"] = "mark_without_support"
    return result


def _colour_distance(ref, cur, euclid_tol, channel_tol):
    a = np.asarray(ref, dtype=float)
    b = np.asarray(cur, dtype=float)
    euclidean = float(np.linalg.norm(a - b))
    max_channel = int(np.max(np.abs(a - b)))
    return {
        "reference_rgb": [int(v) for v in ref], "current_rgb": [int(v) for v in cur],
        "euclidean": round(euclidean, 2), "max_channel": max_channel,
        "euclidean_tolerance": euclid_tol, "channel_tolerance": channel_tol,
        "match": bool(euclidean <= euclid_tol and max_channel <= channel_tol),
    }


def compare_mark_colours(reference, current, options):
    """Check a return mark against the original photo's actual mark RGB.

    The clicked centre pixel is the primary original-RGB identity sample (the
    operator clicks the physical mark); the aperture median is supporting
    evidence for noisy/anti-aliased tags.  A mark is accepted when its centre
    colour agrees (or its median agrees when the centre pixel lacks support).
    """
    ref = reference or {}
    cur = current or {}
    euclid_tol = options["mark_rgb_tolerance"]
    channel_tol = options["mark_channel_tolerance"]
    centre = None
    median = None
    if ref.get("centre_rgb") and cur.get("centre_rgb"):
        centre = _colour_distance(ref["centre_rgb"], cur["centre_rgb"], euclid_tol, channel_tol)
    if ref.get("median_rgb") and cur.get("median_rgb"):
        median = _colour_distance(ref["median_rgb"], cur["median_rgb"], euclid_tol, channel_tol)
    if centre is not None:
        match = centre["match"]
        primary = "centre_rgb"
        headline_distance = centre["euclidean"]
        max_channel = centre["max_channel"]
    elif median is not None:
        match = median["match"]
        primary = "median_rgb"
        headline_distance = median["euclidean"]
        max_channel = median["max_channel"]
    else:
        match = False
        primary = None
        headline_distance = None
        max_channel = None
    return {
        "match": bool(match), "readable": bool(cur.get("readable")),
        "primary_sample": primary, "euclidean": headline_distance, "max_channel": max_channel,
        "euclidean_tolerance": euclid_tol, "channel_tolerance": channel_tol,
        "centre": centre, "median": median,
        "reference_rgb": (centre or median or {}).get("reference_rgb"),
        "current_rgb": (centre or median or {}).get("current_rgb"),
        "reason": None if (centre is not None or median is not None) else "mark_rgb_missing",
    }


def _cell_record(rgb_row, valid_row, signal_row, k, col, grid_px, cutoff):
    valid_pixels = int(valid_row.sum())
    red_mask = valid_row & (signal_row >= cutoff)
    red_pixels = int(red_mask.sum())
    sampled_signal = signal_row[valid_row] if valid_pixels else np.array([])
    median_rgb = np.median(rgb_row[valid_row], axis=0) if valid_pixels else None
    red_fraction = red_pixels / valid_pixels if valid_pixels else 0.0
    mean_signal = float(sampled_signal.mean()) if sampled_signal.size else None
    solid_red = valid_pixels > 0 and red_fraction >= 0.5 and (mean_signal is None or mean_signal >= cutoff)
    solid_empty = valid_pixels > 0 and red_pixels == 0 and (mean_signal is None or mean_signal < cutoff)
    return {
        "grid": k, "col": int(col), "grid_span": [int(col), int(col + grid_px - 1)],
        "rgb": [int(round(float(v))) for v in median_rgb] if median_rgb is not None else None,
        "signal": round(mean_signal, 4) if mean_signal is not None else None,
        "red_fraction": round(red_fraction, 3), "valid_pixels": valid_pixels,
        "red_pixels": red_pixels, "red": bool(solid_red), "empty": bool(solid_empty),
    }


def read_ruler(rgb, valid, spec, cutoff):
    """Read one ruler: continuous solid-red grids from zero to first solid-empty grid."""
    height, width = rgb.shape[:2]
    y = int(spec["row"])
    zero_x = int(spec["zero"][0])
    end = int(spec["col_end"])
    grid_px = int(spec.get("grid_px", 1))
    signal = red_signal(rgb)
    reading = {
        "key": spec["key"], "label": spec.get("label", spec["key"]), "row": y,
        "zero": [zero_x, y], "col_end": end, "grid_px": grid_px, "cutoff": cutoff,
        "determinate": False, "grids": None, "cells": [], "first_empty": None,
        "red_start_col": zero_x, "red_end_col": None,
        "later_red_grids": 0, "later_red_columns": [], "problem": None, "problem_detail": None,
    }
    if not (0 <= y < height) or not (0 <= zero_x < width):
        reading["problem"] = "ruler_out_of_frame"
        reading["problem_detail"] = "The ruler row or zero column is outside the photo."
        return reading

    cells = []
    grids = 0
    first_empty = None
    problem = None
    k = 0
    max_k = (end - zero_x) // grid_px + 1
    found_boundary = False
    while k <= max_k:
        col0 = zero_x + k * grid_px
        if col0 >= width or col0 > end:
            break
        col1 = min(width, col0 + grid_px)
        record = _cell_record(
            rgb[y, col0:col1], valid[y, col0:col1], signal[y, col0:col1],
            k, col0, grid_px, cutoff,
        )
        cells.append(record)
        if record["red"]:
            grids += 1
            k += 1
            continue
        # First grid that is not solid red after the zero.
        first_empty = record
        found_boundary = True
        if record["empty"]:
            break
        if record["valid_pixels"] == 0:
            problem = "support_gap_at_boundary"
            reading["problem_detail"] = f"Grid {k} at column {col0} has no original support."
        else:
            problem = "ambiguous_first_empty"
            reading["problem_detail"] = (
                f"Grid {k} at column {col0} is neither solid red nor solid empty "
                f"(red fraction {record['red_fraction']})."
            )
        break
    if not found_boundary and problem is None:
        problem = "no_empty_within_window"
        reading["problem_detail"] = "The red run reaches the end of the ruler window; the first empty grid is missing."

    # Advisory: any further solid-red columns after the first empty stay out of the run count.
    later_cols = []
    if first_empty is not None:
        boundary_col = int(first_empty["col"])
        scan = np.arange(boundary_col + grid_px, min(end, width - 1) + 1)
        for col in scan:
            if bool(valid[y, col]) and bool(signal[y, col] >= cutoff):
                later_cols.append(int(col))
    reading["later_red_grids"] = len(later_cols)
    reading["later_red_columns"] = later_cols[:16]
    reading["cells"] = cells
    reading["first_empty"] = first_empty
    reading["grids"] = grids if problem is None else grids
    reading["red_end_col"] = zero_x + max(0, grids - 1) * grid_px if grids else None
    reading["determinate"] = problem is None
    reading["problem"] = problem
    return reading


def read_three(frame, geometry, options):
    """Read all three rulers and attach nearest-grid amounts with half-grid intervals."""
    rgb, valid = _frame_planes(frame)
    unit = options["grid_unit"]
    half = options["half_grid"]
    readings = {}
    ordered = []
    for spec in geometry["rulers"]:
        reading = read_ruler(rgb, valid, spec, options["dye_cutoff"])
        grids = reading["grids"]
        if grids is not None:
            reading["recorded_oil"] = round(grids * unit, 6)
            reading["amount_interval"] = [
                round(max(0.0, (grids - half)) * unit, 6),
                round((grids + half) * unit, 6),
            ]
        else:
            reading["recorded_oil"] = None
            reading["amount_interval"] = [None, None]
        readings[spec["key"]] = reading
        ordered.append(reading)
    return {"geometry": geometry, "readings": readings, "list": ordered, "options": options}


def cbrt(value):
    return math.copysign(abs(value) ** (1.0 / 3.0), value) if value != 0 else 0.0


def feasible_region(bundle, options, sweep=1201):
    """All joint (x, P) realities compatible with the three half-grid readings.

    The bypass reading fixes P (the pressure factor); the two branch readings
    then each constrain the same x through P*x**3 and P*(1-x)**3.  A single
    shared interval intersection is what enforces one tongue and one pressure.
    """
    readings = bundle["readings"]
    p_lo_read = readings["bypass"]["amount_interval"][0]
    p_hi_read = readings["bypass"]["amount_interval"][1]
    p_lo = max(options["p_min"], p_lo_read)
    p_hi = min(options["p_max"], p_hi_read)
    x_min, x_max = options["x_min"], options["x_max"]
    region = {"feasible": False, "p_interval": [round(p_lo, 6), round(p_hi, 6)],
              "x_range": [None, None], "p_range": [None, None], "segments": [], "samples": [],
              "reason": None}
    if p_lo > p_hi + 1e-12:
        region["reason"] = "bypass_pressure_outside_allowed_range"
        return region

    x_global_lo, x_global_hi = math.inf, -math.inf
    p_feasible = []
    for pressure in np.linspace(p_lo, p_hi, sweep):
        pressure = float(pressure)
        current = (x_min, x_max)
        valid_pressure = True
        for side in ("left", "right"):
            lo, hi = readings[side]["amount_interval"]
            if lo is None or hi is None or pressure <= 0:
                valid_pressure = False
                break
            gap_lo = cbrt(max(0.0, lo) / pressure)
            gap_hi = cbrt(max(0.0, hi) / pressure)
            if side == "left":
                branch_interval = (gap_lo, gap_hi)            # left gap IS x
            else:
                branch_interval = (1.0 - gap_hi, 1.0 - gap_lo)  # right gap IS 1 - x
            current = _intersect(current, branch_interval)
            if current[1] + 1e-12 < current[0]:
                valid_pressure = False
                break
        if not valid_pressure:
            continue
        x_lo, x_hi = current
        if x_hi + 1e-12 < x_lo:
            continue
        x_lo = max(x_min, min(x_max, x_lo))
        x_hi = max(x_min, min(x_max, x_hi))
        if x_hi < x_lo - 1e-12:
            continue
        region["segments"].append({"p": round(pressure, 5), "x_lo": round(x_lo, 5), "x_hi": round(x_hi, 5)})
        region["samples"].append({"x": round((x_lo + x_hi) / 2.0, 5), "P": round(pressure, 5)})
        x_global_lo = min(x_global_lo, x_lo)
        x_global_hi = max(x_global_hi, x_hi)
        p_feasible.append(pressure)

    if not p_feasible:
        region["reason"] = "three_rulers_share_no_single_x_and_P"
        return region
    region["feasible"] = True
    region["x_range"] = [round(x_global_lo, 5), round(x_global_hi, 5)]
    region["p_range"] = [round(min(p_feasible), 5), round(max(p_feasible), 5)]
    return region


def _intersect(a, b):
    return (max(a[0], b[0]), min(a[1], b[1]))


def joint_fit(bundle, options):
    """Constrained least-squares joint adoption of one x and one P for the trial."""
    readings = bundle["readings"]
    observed = {key: readings[key]["recorded_oil"] for key in ("left", "right", "bypass")}
    for key, value in observed.items():
        if value is None:
            raise InputError("The three ruler readings are not complete enough to fit jointly.")

    def residuals(vector):
        x, pressure = vector
        return np.array([
            pressure - observed["bypass"],
            pressure * x ** 3 - observed["left"],
            pressure * (1.0 - x) ** 3 - observed["right"],
        ])

    best = None
    for x0 in (options["x_min"], 0.5, options["x_max"]):
        try:
            fit = least_squares(
                residuals, [x0, observed["bypass"]],
                bounds=([options["x_min"], options["p_min"]], [options["x_max"], options["p_max"]]),
                method="trf", xtol=1e-12, ftol=1e-12, gtol=1e-12, max_nfev=2000,
            )
        except (ValueError, FloatingPointError):
            continue
        if best is None or fit.cost < best.cost:
            best = fit
    x, pressure = (float(v) for v in best.x)
    predicted = {
        "bypass": round(pressure, 6),
        "left": round(pressure * x ** 3, 6),
        "right": round(pressure * (1 - x) ** 3, 6),
    }
    predicted_grids = {key: round(value / options["grid_unit"], 2) for key, value in predicted.items()}
    return {
        "x": round(x, 5), "P": round(pressure, 5),
        "cost": round(float(best.cost), 8),
        "residual_units": [round(float(v), 6) for v in best.fun],
        "observed_oil": observed, "predicted_oil": predicted, "predicted_grids": predicted_grids,
        "single_tongue_and_pressure": True,
    }


def decide_lock(options, region=None):
    """Robustly choose the one real lock position and the branch it can guarantee.

    The guarantee is evaluated over the ENTIRE allowed pressure envelope
    P in [p_min, p_max]; delivery is monotone in P so the worst case is p_min.
    Both branches can be guaranteed only if one x satisfies both cubic gaps.
    """
    target = options["target_oil"]
    p_min = options["p_min"]
    x_min, x_max = options["x_min"], options["x_max"]
    required_gap = cbrt(target / p_min)
    left_x_min = required_gap          # left amount = P*x^3
    right_x_max = 1.0 - required_gap     # right amount = P*(1-x)^3
    both_possible = left_x_min <= right_x_max + 1e-9

    # This order locks ONE continuous real position for the operator's chosen
    # branch.  `both_possible` records whether some x could satisfy both; with
    # the GP-158 envelope (target 0.25, P>=0.85, x in [0.20,0.80]) it is false.
    side = options["lock_side"]
    if options["lock_x"] is not None:
        lock_x = float(options["lock_x"])
    elif side == "left":
        lock_x = round(required_gap + LOCK_MARGIN_X, 2)
        lock_x = min(x_max, max(x_min, lock_x))
        if lock_x < left_x_min:
            lock_x = min(x_max, math.ceil(left_x_min * 100) / 100)
    else:
        lock_x = round(1.0 - (required_gap + LOCK_MARGIN_X), 2)
        lock_x = max(x_min, min(x_max, lock_x))
        if lock_x > right_x_max:
            lock_x = max(x_min, math.floor(right_x_max * 100) / 100)

    lock_x = round(min(x_max, max(x_min, lock_x)), 4)
    promised_sides = [side]
    guarantees = {}
    for branch in ("left", "right"):
        gap = lock_x if branch == "left" else 1.0 - lock_x
        worst_amount = p_min * gap ** 3
        best_amount = options["p_max"] * gap ** 3
        threshold_position = left_x_min if branch == "left" else right_x_max
        if branch == "left":
            position_ok = lock_x >= threshold_position - 1e-9
        else:
            position_ok = lock_x <= threshold_position + 1e-9
        guarantees[branch] = {
            "gap": round(gap, 5), "required_gap_at_p_min": round(required_gap, 5),
            "position_condition": ("x >= %.4f" % left_x_min) if branch == "left" else ("x <= %.4f" % right_x_max),
            "position_ok": bool(position_ok),
            "worst_pressure": p_min, "worst_amount": round(worst_amount, 6),
            "best_pressure": options["p_max"], "best_amount": round(best_amount, 6),
            "margin_to_target": round(worst_amount - target, 6),
            "meets_target_over_full_pressure_range": bool(worst_amount + 1e-9 >= target),
        }

    if side == "both":
        guaranteed = all(guarantees[s]["meets_target_over_full_pressure_range"] for s in promised_sides)
    else:
        guaranteed = guarantees[side]["meets_target_over_full_pressure_range"]
    deferred = [s for s in ("left", "right") if s not in promised_sides]
    rationale = _decision_rationale(both_possible, required_gap, left_x_min, right_x_max,
                                    side, lock_x, guarantees, target, options)
    return {
        "mode": "both-guaranteed" if both_possible else "single-lock",
        "both_guaranteed": bool(both_possible and guaranteed),
        "target_oil": target,
        "pressure_range": [options["p_min"], options["p_max"]],
        "position_range": [x_min, x_max],
        "required_gap_at_min_pressure": round(required_gap, 5),
        "left_guarantee_x_min": round(left_x_min, 5),
        "right_guarantee_x_max": round(right_x_max, 5),
        "lock_side": side,
        "promised_sides": promised_sides,
        "lock_x": lock_x,
        "guarantees": guarantees,
        "guaranteed": bool(guaranteed),
        "deferred_sides": deferred,
        "deferred_status_zh": "留待另一次供油" if deferred else "",
        "rationale_zh": rationale,
    }


def _decision_rationale(both_possible, required_gap, left_min, right_max, side, lock_x,
                        guarantees, target, options):
    if both_possible:
        return (
            f"在 P∈[{options['p_min']:g},{options['p_max']:g}]、x∈[{options['x_min']:g},"
            f"{options['x_max']:g}] 全范围内存在可同时保证左右≥{target:g} 单位的平衡舌位"
            f"（保左需 x≥{left_min:.4f}，保右需 x≤{right_max:.4f}）；本单按所选支路 "
            f"{side} 锁定 x={lock_x:.2f}，并对该支路作全压力范围承诺。"
        )
    parts = [
        f"全压力范围最坏 P={options['p_min']:g} 下，保左需 x≥{left_min:.4f}，保右需 x≤{right_max:.4f}；"
        "同一连续实位不可能同时满足，故两边都保不成立。",
    ]
    if side == "left":
        g = guarantees["left"]
        parts.append(
            f"本次锁定 x={lock_x:.2f}（左缝 {g['gap']:.2f}，右缝 {1 - lock_x:.2f}）："
            f"左齿面最坏油量 {g['worst_amount']:.4f}≥{target:g}（余量 {g['margin_to_target']:+.4f}），"
            "左支承诺兑现；右齿面在该锁位最坏仅 "
            f"{guarantees['right']['worst_amount']:.4f}，留待另一次供油（可改锁 x≈0.30 的镜像装法）。"
        )
    elif side == "right":
        g = guarantees["right"]
        parts.append(
            f"本次锁定 x={lock_x:.2f}（右缝 {g['gap']:.2f}，左缝 {1 - lock_x:.2f}）："
            f"右齿面最坏油量 {g['worst_amount']:.4f}≥{target:g}（余量 {g['margin_to_target']:+.4f}），"
            "右支承诺兑现；左齿面在该锁位最坏仅 "
            f"{guarantees['left']['worst_amount']:.4f}，留待另一次供油（可改锁 x≈0.70 的镜像装法）。"
        )
    else:
        parts.append("选择的锁位不能在全压力范围内兑现所保支路，请调整 lock_x 或 lock_side。")
    return "".join(parts)


def _region_summary(region, max_segments=121):
    segments = region["segments"]
    if len(segments) > max_segments:
        step = math.ceil(len(segments) / max_segments)
        segments = segments[::step]
    return {
        "feasible": region["feasible"], "reason": region["reason"],
        "p_interval": region["p_interval"], "x_range": region["x_range"], "p_range": region["p_range"],
        "segments": segments,
    }


def order_report(frame, params):
    """Operation handler: read the original triple and produce the reusable order report + planes."""
    options = analysis_options(params)
    geometry = normalize_geometry(frame.shape, params)
    bundle = read_three(frame, geometry, options)

    incomplete = [r["key"] for r in bundle["list"] if not r["determinate"]]
    if incomplete:
        details = "; ".join(
            f"{r['key']}: {r['problem']}" for r in bundle["list"] if not r["determinate"]
        )
        raise InputError(
            "Original three-ruler trial is not fully readable (" + details +
            "). Confirm the clicked zero, the continuous red run and the first solid-empty grid, "
            "then Save finding again."
        )
    region = feasible_region(bundle, options)
    if not region["feasible"]:
        raise InputError(
            "The original three rulers cannot be joint-explained by one tongue position x and one "
            "pressure P (half-grid tolerance included): " + str(region["reason"]) +
            ". Re-check the ruler readings before issuing the order."
        )
    fit = joint_fit(bundle, options)
    decision = decide_lock(options, region)

    rgb, valid = _frame_planes(frame)
    marks = {}
    mark_rows = []
    for key, spec in geometry["marks"].items():
        reading = read_mark(rgb, valid, spec["point"], spec.get("aperture", 1))
        marks[key] = reading
        mark_rows.append({
            "mark": key, "label": spec["label"], "point_x": reading["point"][0],
            "point_y": reading["point"][1], "aperture": reading["aperture"],
            "centre_rgb": _rgb_text(reading["centre_rgb"]), "median_rgb": _rgb_text(reading["median_rgb"]),
            "centre_signal": reading["centre_signal"], "valid_pixels": reading["valid_pixels"],
            "readable": reading["readable"],
        })
    unreadable_marks = [key for key, item in marks.items() if not item["readable"]]
    if unreadable_marks:
        raise InputError("The required identity marks lack original RGB support: " + ", ".join(unreadable_marks))

    ruler_rows = []
    cell_rows = []
    for reading in bundle["list"]:
        first_empty = reading["first_empty"] or {}
        ruler_rows.append({
            "ruler": reading["key"], "label": reading["label"], "row": reading["row"],
            "zero_col": reading["zero"][0], "col_end": reading["col_end"],
            "grids": reading["grids"], "oil_units": reading["recorded_oil"],
            "amount_low": reading["amount_interval"][0], "amount_high": reading["amount_interval"][1],
            "red_start_col": reading["red_start_col"], "red_end_col": reading["red_end_col"],
            "first_empty_col": first_empty.get("col"),
            "first_empty_rgb": _rgb_text(first_empty.get("rgb")),
            "first_empty_signal": first_empty.get("signal"),
            "later_red_grids_after_boundary": reading["later_red_grids"],
            "determinate": reading["determinate"],
        })
        for cell in reading["cells"]:
            cell_rows.append({
                "ruler": reading["key"], "row": reading["row"], "grid": cell["grid"], "col": cell["col"],
                "rgb": _rgb_text(cell["rgb"]), "signal": cell["signal"],
                "red_fraction": cell["red_fraction"], "valid_pixels": cell["valid_pixels"],
                "red_pixels": cell["red_pixels"], "solid_red": cell["red"], "solid_empty": cell["empty"],
            })

    primary_side = decision["promised_sides"][0]
    primary_guarantee = decision["guarantees"][primary_side]
    statistics = {
        "left_grids": bundle["readings"]["left"]["grids"],
        "right_grids": bundle["readings"]["right"]["grids"],
        "bypass_grids": bundle["readings"]["bypass"]["grids"],
        "left_oil_units": bundle["readings"]["left"]["recorded_oil"],
        "right_oil_units": bundle["readings"]["right"]["recorded_oil"],
        "pressure_factor_P": bundle["readings"]["bypass"]["recorded_oil"],
        "joint_tongue_x": fit["x"], "joint_pressure_P": fit["P"],
        "order_lock_x": decision["lock_x"],
        "promised_branch": "/".join(decision["promised_sides"]),
        "worst_promised_oil": primary_guarantee["worst_amount"],
        "target_oil": options["target_oil"],
        "both_guaranteed_over_envelope": decision["both_guaranteed"],
        "bench_mark_rgb": _rgb_text(marks["bench"]["median_rgb"]),
        "supply_mark_rgb": _rgb_text(marks["supply"]["median_rgb"]),
    }
    report = {
        "title": "分油单 · Three-ruler oil distribution order",
        "order_kind": "oil-distribution-order",
        "schema": SCHEMA,
        "legend": (
            "Three rulers read on original rows 36/51/66 from the clicked zero through the continuous "
            "old-red (R-max(G,B)>=%.2f) run to the first solid-empty grid; 1 grid = %.2f unit, nearest "
            "grid with +/-%.1f grid. Bypass oil is the pressure factor P; left=P*x^3, right=P*(1-x)^3 "
            "share one x and one P. Red on axle/wheel prints outside the ruler rows is never counted."
        ) % (options["dye_cutoff"], options["grid_unit"], options["half_grid"]),
        "unit": "oil units (grid x 0.01)",
        "statistics": statistics,
        "geometry": geometry,
        "reading_parameters": {key: options[key] for key in (
            "dye_cutoff", "grid_unit", "half_grid", "target_oil", "p_min", "p_max", "x_min", "x_max",
            "lock_side", "lock_x", "mark_rgb_tolerance", "mark_channel_tolerance")},
        "rulers": ruler_rows,
        "ruler_cells": cell_rows,
        "mark_readings": mark_rows,
        "marks": marks,
        "joint_fit": fit,
        "compatible": _region_summary(region),
        "decision": decision,
        "commitment": {
            "promised_sides": decision["promised_sides"],
            "lock_x": decision["lock_x"],
            "target_oil": options["target_oil"],
            "pressure_envelope": [options["p_min"], options["p_max"]],
            "guarantees": decision["guarantees"],
            "rationale_zh": decision["rationale_zh"],
        },
        "created_at": now_iso(),
    }

    selection = np.zeros(rgb.shape[:2], dtype=bool)
    for reading in bundle["list"]:
        y = reading["row"]
        n = reading["grids"] or 0
        zx = reading["zero"][0]
        gp = reading["grid_px"]
        for k in range(n):
            col0 = zx + k * gp
            selection[y, col0:min(rgb.shape[1], col0 + gp)] = True
    arrays = {
        "main": red_signal(rgb).astype(np.float32),
        "support": valid.astype(bool),
        "selection": selection,
        "uncertain": ~valid,
    }
    return report, arrays


def _rgb_text(rgb):
    return None if rgb is None else "/".join(str(int(v)) for v in rgb)


def _coerce_frame(frame):
    if hasattr(frame, "rgb") and hasattr(frame, "valid"):
        return frame
    if isinstance(frame, np.ndarray):
        from .frame import Frame, Scene

        metadata = Scene.read({"name": "oil-verify-photo", "instrument": "GP-158 teaching bench"})
        valid = np.ones(frame.shape[:2], dtype=bool)
        return Frame(frame, valid, metadata)
    raise InputError("Verify needs the return photograph as an RGB frame.")


def verify_return(order_report, frame, params=None, reference_frame=None):
    """Re-read a return photo and triage it as signed / rejected / pending."""
    params = params or {}
    frame = _coerce_frame(frame)
    rgb, valid = _frame_planes(frame)
    geometry = order_report["geometry"]
    stored = order_report.get("reading_parameters", {})
    options = analysis_options({**{k: stored.get(k) for k in (
        "dye_cutoff", "grid_unit", "half_grid", "target_oil", "p_min", "p_max", "x_min", "x_max",
        "mark_rgb_tolerance", "mark_channel_tolerance") if stored.get(k) is not None}, **params})
    # Verification never adopts the planned lock or the previous pressure: geometry is fixed by the
    # bench standard, but x/P and the readings all come from this return photo.
    pending, rejected = [], []
    checks = {}

    # 1) Identity marks against the original photo's actual marks and original RGB.
    mark_checks = {}
    for key in ("bench", "supply"):
        spec = geometry["marks"][key]
        override = params.get(key + "_point") or params.get(key + "_mark")
        point = _point(override, key + " mark") if override is not None else spec["point"]
        current = read_mark(rgb, valid, point, spec.get("aperture", 1))
        if reference_frame is not None:
            ref_rgb, ref_valid = _frame_planes(reference_frame)
            reference = read_mark(ref_rgb, ref_valid, spec["point"], spec.get("aperture", 1))
        else:
            reference = order_report.get("marks", {}).get(key, {})
        comparison = compare_mark_colours(reference, current, options)
        mark_checks[key] = {
            "label": spec.get("label", key), "spec_point": spec["point"], "used_point": current["point"],
            "reference": {k: reference.get(k) for k in ("point", "centre_rgb", "median_rgb", "valid_pixels")},
            "current": {k: current.get(k) for k in ("point", "centre_rgb", "median_rgb",
                                                     "centre_signal", "valid_pixels", "readable", "problem")},
            "comparison": comparison,
        }
        if not current.get("readable") or not comparison.get("readable"):
            pending.append(f"mark_unreadable:{key}")
        elif not comparison["match"]:
            rejected.append(f"mark_mismatch:{key}")
    checks["marks"] = mark_checks

    # 2) Re-read the three rulers from this occasion's actual red segments and empties.
    bundle = read_three(frame, geometry, options)
    checks["rulers"] = bundle["list"]
    for reading in bundle["list"]:
        if not reading["determinate"]:
            pending.append(f"ruler_indeterminate:{reading['key']}:{reading['problem']}")

    # 3) Joint single-(x,P) compatibility of the new triple.
    region = feasible_region(bundle, options)
    fit = joint_fit(bundle, options) if all(
        bundle["readings"][k]["recorded_oil"] is not None for k in ("left", "right", "bypass")) else None
    checks["joint"] = {"fit": fit, "compatible": _region_summary(region)}
    if not region["feasible"]:
        rejected.append("ruler_conflict:three_rulers_share_no_single_x_and_P")

    # 4) Every still-compatible current reality must deliver the order's promised branch.
    decision = order_report["decision"]
    promised = decision.get("promised_sides") or [decision.get("lock_side", "left")]
    target = decision.get("target_oil", options["target_oil"])
    commitment = {}
    for side in promised:
        reading = bundle["readings"][side]
        low = reading["amount_interval"][0]
        high = reading["amount_interval"][1]
        sample_min = None
        sample_max = None
        for sample in region["samples"]:
            gap = sample["x"] if side == "left" else 1.0 - sample["x"]
            amount = sample["P"] * gap ** 3
            sample_min = amount if sample_min is None else min(sample_min, amount)
            sample_max = amount if sample_max is None else max(sample_max, amount)
        # The rigorous worst compatible delivery is the half-grid lower bound of the promised ruler.
        meets = low is not None and low + 1e-9 >= target
        commitment[side] = {
            "side_zh": SIDE_ZH.get(side, side), "target_oil": target,
            "recorded_oil": reading["recorded_oil"], "amount_interval": [low, high],
            "worst_compatible_model_amount": round(sample_min, 6) if sample_min is not None else None,
            "best_compatible_model_amount": round(sample_max, 6) if sample_max is not None else None,
            "meets_commitment_for_every_compatible_reality": bool(meets),
        }
        if not meets:
            rejected.append(f"commitment_unmet:{side}")
    checks["commitment"] = commitment

    lock_x = decision.get("lock_x")
    checks["installed_position"] = {
        "order_lock_x": lock_x,
        "actual_x_fit": fit["x"] if fit else None,
        "actual_P_fit": fit["P"] if fit else None,
        "allowed_x_range": [options["x_min"], options["x_max"]],
        "allowed_pressure_range": [options["p_min"], options["p_max"]],
        "position_may_change_on_site": True,
        "note": "The on-site tongue may move within [0.20,0.80]; the new photo's own x/P is used, never the plan.",
    }

    if pending:
        status = "pending"
    elif rejected:
        status = "rejected"
    else:
        status = "signed"
    headline = _verdict_headline(status, pending, rejected, promised, commitment)
    return {
        "schema": VERIFY_SCHEMA, "status": status, "status_zh": STATUS_ZH[status],
        "analyzed_at": now_iso(), "headline": headline,
        "pending_reasons": pending, "rejection_reasons": rejected,
        "promised_sides": promised, "checks": checks,
    }


def _verdict_headline(status, pending, rejected, promised, commitment):
    if status == "signed":
        detail = "、".join(
            f"{SIDE_ZH.get(side, side)} {commitment[side]['recorded_oil']:.2f}≥{commitment[side]['target_oil']:g}"
            for side in promised)
        return f"Verify finding 签收：回照三尺可由同一舌位与压力解释，且所有相容实况都兑现原单保支路（{detail}）。"
    if status == "pending":
        return "待补：关键原像缺读或尚不能定（" + "；".join(pending) + "），补拍/补支持后重验。"
    labels = {
        "mark_mismatch": "两标 RGB 与原照实标不符（原标错）",
        "ruler_conflict": "三条尺已有实证冲突，不能联立为同一舌位与压力",
        "commitment_unmet": "本次实况达不到原单承诺支路的 0.25 单位",
    }
    shown = []
    for reason in rejected:
        key = reason.split(":", 1)[0]
        shown.append(labels.get(key, reason))
    return "退回：" + "；".join(shown) + "。"
