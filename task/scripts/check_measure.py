#!/usr/bin/env python3
"""用 GearProof 真实测量函数验证合成帧：
  原单 -> teeth.tooth_ledger 必须逐格识别出独立齿；
  返件 -> contact.witness_check 复用 saved tooth 的 root 行，红印落在预期原格。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, "/opt/pointwise-env/site-packages")
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, "/workspace")

import numpy as np
from PIL import Image

from gearproof.frame import Frame, Scene
from gearproof import teeth, contact
from solve import BELTS, CARD, teeth_at

FRAMES = Path(__file__).resolve().parent.parent / "data" / "frames"
DATA = Path(__file__).resolve().parent.parent / "data"

CELL, GAP = 22, 6
BLOCK_Y0, BLOCK_H, TIP_ROW, ROOT_ROW = 10, 44, 16, 40
TOP0, ROW_PITCH = 40, 64 + 18 + 26


def load_frame(name, kind):
    rgb = np.asarray(Image.open(FRAMES / f"{name}.png").convert("RGB"))
    mask = np.asarray(Image.open(FRAMES / f"{name}-mask.png").convert("L")) >= 128
    scene = Scene.read({
        "name": name, "captured_at": "2026-12-01T08:00:00Z", "orientation": "upright",
        "light_mode": "reflected", "instrument": "Synthetic low-speed gear bench",
        "specimen_kind": "tooth-section" if kind == "original" else "witness-print",
        "specimen_part": "whole-specimen", "mm_per_pixel": 0.02, "notes": "synthetic run 158/19",
    }, synthetic=True)
    return Frame(rgb, mask, scene)


def cell_x(i):
    return 18 + i * (CELL + GAP)


def ledger_for(gear):
    frame = load_frame(f"original-{gear.lower()}", "original")
    n = len(BELTS[gear])
    top = TOP0
    poly = [[10, top + 4], [cell_x(n - 1) + CELL + 4, top + 4],
            [cell_x(n - 1) + CELL + 4, top + BLOCK_Y0 + BLOCK_H + 4],
            [10, top + BLOCK_Y0 + BLOCK_H + 4]]
    params = {"points": poly, "tip_row": top + BLOCK_Y0 + TIP_ROW,
              "root_row": top + BLOCK_Y0 + ROOT_ROW, "metal_light": 0.38,
              "minimum_tooth_pixels": 8}
    report, planes = teeth.tooth_ledger(frame, params)
    return frame, report, params


def main():
    out = {}
    for gear in ("A", "B", "C"):
        frame, report, params = ledger_for(gear)
        n = len(BELTS[gear])
        roots = sorted(t["root"]["left"] for t in report["teeth"])
        expected = [cell_x(i) for i in range(n)]
        ok = roots == expected
        out[gear] = {"listed": report["statistics"]["listed_teeth"], "ok": ok,
                     "root_lefts": roots, "guidance": report["guidance"]}
        print(f"wheel {gear}: listed={report['statistics']['listed_teeth']} expect={n} match={ok}")
        assert ok, f"{gear} tooth cells not separated"

    # 返件：对每条刻带复用同格 root 行做 witness_check（用 guidance 行高，逐格窗口）
    manifest = json.loads((DATA / "frame_manifest.json").read_text())
    chosen = manifest["chosen"]
    a0, b0, c0 = chosen["a0"], chosen["b0"], chosen["c0"]
    guide_row = {"A": TOP0 + BLOCK_Y0 + ROOT_ROW}
    results = {}
    for entry in manifest["witness"]:
        frame = load_frame(Path(entry["file"]).stem, "witness")
        step = entry["step"]
        tops = entry["belt_tops"]
        row_results = {}
        for k, (label, n) in enumerate([("A", 12), ("B_left", 16), ("B_right", 16), ("C", 10)]):
            row = tops[k] + BLOCK_Y0 + ROOT_ROW
            bands_all = []
            for i in range(n):
                x0 = cell_x(i)
                params = {"points": [[x0, row], [x0 + CELL - 1, row]], "dye_cutoff": 0.25}
                rep, _ = contact.witness_check(frame, params)
                if rep["contact_bands"]:
                    bands_all.append((i, rep["contact_bands"]))
            row_results[label] = bands_all
        results[Path(entry["file"]).stem] = row_results
        printed = entry["printed"]
        summary = {k: [b[0] for b in v] for k, v in row_results.items()}
        print(entry["file"], "printed=", printed, "detected=", summary,
              "missing=", entry.get("missing"))

    (DATA / "gearproof_check.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("OK: all original belts separate into native tooth cells")


if __name__ == "__main__":
    main()
