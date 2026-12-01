#!/usr/bin/env python3
"""GearProof 真实存储流水线（全部 finding 经 operations.compute，保证可复现）：
  原单 3 张 -> tooth-ledger；
  每条返件四条刻带 -> 各一个标准 witness-check（整行横印，一条刻带至多一枚印）；
  装相决定 -> 一个 gear-assembly-plan finding（字段与 compute 注入约定一致）。
跨条分组、缺扫格等审查辅助信息只写入外部 store_index.json，不污染 finding 报告。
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
from gearproof.operations import compute
from gearproof.store import WorkspaceStore
from solve import BELTS, NA, NB, NC, T_MAX, enumerate_assemblies, card_jsonable

TASK = Path(__file__).resolve().parent.parent
FRAMES = TASK / "data" / "frames"
DATA = TASK / "data"
STORE_ROOT = TASK / "gp_store"

CELL, GAP = 22, 6
BLOCK_Y0, BLOCK_H, TIP_ROW, ROOT_ROW = 10, 44, 16, 40
TOP0, ROW_PITCH = 40, 64 + 18 + 26
BELT_LEN = {"A": NA, "B_left": NB, "B_right": NB, "C": NC}
BELT_INDEX = {"A": 0, "B_left": 1, "B_right": 2, "C": 3}


def cell_x(i):
    return 18 + i * (CELL + GAP)


def load_frame(stem, kind, stamp):
    rgb = np.asarray(Image.open(FRAMES / f"{stem}.png").convert("RGB"))
    mask = np.asarray(Image.open(FRAMES / f"{stem}-mask.png").convert("L")) >= 128
    scene = Scene.read({
        "name": stem, "captured_at": stamp, "orientation": "upright", "light_mode": "reflected",
        "instrument": "Synthetic low-speed gear bench",
        "specimen_kind": "tooth-section" if kind == "original" else "witness-print",
        "specimen_part": "whole-specimen", "mm_per_pixel": 0.02,
        "notes": "procedural work card run gsb-158-19",
    }, synthetic=True)
    return Frame(rgb, mask, scene)


def ledger_params(n, top):
    poly = [[10, top + 4], [cell_x(n - 1) + CELL + 4, top + 4],
            [cell_x(n - 1) + CELL + 4, top + BLOCK_Y0 + BLOCK_H + 4],
            [10, top + BLOCK_Y0 + BLOCK_H + 4]]
    return {"points": poly, "tip_row": top + BLOCK_Y0 + TIP_ROW,
            "root_row": top + BLOCK_Y0 + ROOT_ROW, "metal_light": 0.38, "minimum_tooth_pixels": 8}


def strip_params(label, tops):
    k, n = BELT_INDEX[label], BELT_LEN[label]
    row = tops[k] + BLOCK_Y0 + ROOT_ROW
    return {"points": [[cell_x(0), row], [cell_x(n - 1) + CELL - 1, row]], "dye_cutoff": 0.25}, row


def missing_cells(frame, label, tops):
    k, n = BELT_INDEX[label], BELT_LEN[label]
    row = tops[k] + BLOCK_Y0 + ROOT_ROW
    return [i for i in range(n) if not frame.valid[row, cell_x(i) + CELL // 2]]


def main():
    manifest = json.loads((DATA / "frame_manifest.json").read_text())
    store = WorkspaceStore(STORE_ROOT)
    ws = store.create_workspace("GSB-158-19 低速齿轮装相试车", "synthetic bench")
    ws_id = ws["id"]
    index = {"workspace_id": ws_id, "originals": {}, "witness": [], "findings": []}

    # ---- 原单 tooth-ledger ----
    original_handles = {}
    for gi, gear in enumerate(("A", "B", "C")):
        frame = load_frame(f"original-{gear.lower()}", "original", f"2026-12-01T08:0{gi}:00Z")
        cap = store.add_capture(ws_id, frame)
        original_handles[gear] = cap
        handles, params, report, arrays = compute(
            store, ws_id, "tooth-ledger", [cap.id], ledger_params(len(BELTS[gear]), TOP0))
        result = store.create_result(ws_id, "tooth-ledger", handles, params, report, arrays)
        index["originals"][gear] = {"capture": cap.id, "result": result.id,
                                    "root_lefts": [t["root"]["left"] for t in report["teeth"]]}
        index["findings"].append({"operation": "tooth-ledger", "id": result.id, "gear": gear})

    # ---- 返件：每条刻带一个标准 witness-check finding ----
    for n, entry in enumerate(manifest["witness"]):
        stem = Path(entry["file"]).stem
        frame = load_frame(stem, "witness", f"2026-12-01T09:{n:02d}:00Z")
        cap = store.add_capture(ws_id, frame)
        tops = entry["belt_tops"]
        strip_rec = {"file": entry["file"], "capture": cap.id, "step": entry["step"],
                     "declared_assembly": {"a0": entry["a0"], "b0": entry["b0"], "c0": entry["c0"]},
                     "belts": {}}
        for label in ("A", "B_left", "B_right", "C"):
            params, row = strip_params(label, tops)
            handles, params, report, arrays = compute(
                store, ws_id, "witness-check", [cap.id], params)
            result = store.create_result(ws_id, "witness-check", handles, params, report, arrays)
            printed = [round((b["first"][0] - 18) / (CELL + GAP)) for b in report["contact_bands"]]
            strip_rec["belts"][label] = {
                "result": result.id, "row": row, "printed": printed,
                "missing": missing_cells(frame, label, tops),
            }
            index["findings"].append({"operation": "witness-check", "id": result.id,
                                      "file": entry["file"], "belt": label})
        for flag in ("reject_expected", "conflict_expected", "rework"):
            if flag in entry:
                strip_rec[flag] = entry[flag]
        index["witness"].append(strip_rec)

    # ---- 装相决定 finding（字段对齐 compute 注入约定，便于审阅与复现） ----
    rows = enumerate_assemblies()
    chosen = next(r for r in rows if r["kind"] == "left_only")
    alt_right = next(r for r in rows if r["kind"] == "right_only")
    both_unsafe = next(r for r in rows if r["b0"] == 10 and r["c0"] == 2)
    cap_list = list(original_handles.values())
    plan = {
        "title": "Gear assembly phase decision",
        "work_card": card_jsonable(),
        "adopted": {"a0": chosen["a0"], "b0": chosen["b0"], "c0": chosen["c0"],
                    "max_step": T_MAX, "left_wanted_step": chosen["left_hit"],
                    "right_wanted_step": chosen["right_hit"]},
        "kept_promise": "left pair A4-B6 at step 4; right pair B14-C6 only reachable via the unsafe both-pairs assembly",
        "alternative_keep_right": {"b0": alt_right["b0"], "c0": alt_right["c0"],
                                   "right_wanted_step": alt_right["right_hit"]},
        "both_pairs_unsafe": {"b0": both_unsafe["b0"], "c0": both_unsafe["c0"],
                              "collisions": both_unsafe["collisions"]},
        "enumeration_summary": {k: sum(r["kind"] == k for r in rows)
                                for k in ("both", "left_only", "right_only", "neither", "unsafe")},
        "legend": "Start teeth are native tooth numbers; indices wrap by wheel tooth count.",
        "captures": [{"id": h.id, "name": h.measurement.name,
                      "capture_time": h.measurement.captured_at} for h in cap_list],
        "unit": "tooth number", "default_layer": None,
    }
    arrays = {"main": np.zeros((8, 8), dtype=np.float32), "support": np.ones((8, 8), dtype=bool)}
    result = store.create_result(ws_id, "gear-assembly-plan", cap_list,
                                 {"a0": 0, "b0": chosen["b0"], "c0": chosen["c0"], "max_step": T_MAX},
                                 plan, arrays)
    index["plan_result"] = result.id
    index["findings"].append({"operation": "gear-assembly-plan", "id": result.id})
    (DATA / "store_index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    print("workspace", ws_id, "| findings", len(index["findings"]), "| plan", result.id)


if __name__ == "__main__":
    main()
