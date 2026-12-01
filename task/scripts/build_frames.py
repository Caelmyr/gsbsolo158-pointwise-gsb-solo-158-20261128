#!/usr/bin/env python3
"""生成 GearProof 用的合成光栅：
  原齿存单 3 张（A/B/C 整周展开齿带，补齿上有红色补痕）
  返件印条 4 张（每条含 A、B左、B右、C 四条原位刻带，各一枚红印）

刻带几何：每个原格 22px 宽 + 6px 暗间隔，齿块为亮金属矩形，暗背景包围，
使 teeth.tooth_ledger 能把每个原格识别为独立齿；根行高度在所有图上一致，
返件印条可直接复用原单 saved tooth 的 root 行跨度。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, "/opt/pointwise-env/site-packages")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
from PIL import Image, ImageDraw

from solve import (BELTS, CARD, NA, NB, NC, T_MAX, teeth_at, wanted_hits,
                   enumerate_assemblies, card_jsonable)

TASK = Path(__file__).resolve().parent.parent
DATA = TASK / "data"
IMG = DATA / "frames"
IMG.mkdir(parents=True, exist_ok=True)

W, H = 512, 480
CELL, GAP = 22, 6
HALF_OFFSET = NB // 2
BELT_H = 64
LABEL_H = 18
TOP0 = 40
ROW_PITCH = BELT_H + LABEL_H + 26
DARK = (46, 47, 50)
METAL = (186, 181, 168)
METAL_JITTER = 6
PATCH_RED = (206, 64, 52)
DYE_RED = (228, 74, 60)
TEXT = (228, 220, 204)

# 每条刻带的 y 布局：齿块竖直范围 [belt_top+10, belt_top+10+44)
BLOCK_Y0 = 10
BLOCK_H = 44
TIP_ROW = 16          # 相对齿块顶
ROOT_ROW = 40


def belt_x(index):
    return 18 + index * (CELL + GAP)


def belt_width(n):
    return 18 + n * (CELL + GAP) - GAP + 18


def draw_belt(draw, belt_top, label, tooth_numbers, patched, dye_index, missing, rng):
    draw.text((18, belt_top - 16), label, fill=TEXT)
    for i, tooth in enumerate(tooth_numbers):
        x0 = belt_x(i)
        if i in missing:
            # 缺扫：留暗格，支持掩膜稍后置 False
            draw.rectangle((x0, belt_top + BLOCK_Y0, x0 + CELL - 1,
                            belt_top + BLOCK_Y0 + BLOCK_H - 1), fill=(30, 30, 32))
            continue
        shade = int(rng.normal(0, METAL_JITTER))
        fill = tuple(np.clip(c + shade, 0, 255) for c in METAL)
        y0 = belt_top + BLOCK_Y0
        draw.rectangle((x0, y0, x0 + CELL - 1, y0 + BLOCK_H - 1), fill=fill)
        if i in patched:
            draw.rectangle((x0, y0, x0 + CELL - 1, y0 + 13), fill=PATCH_RED)
        if dye_index is not None and i == dye_index:
            # 红印：根行高度上的一条横印，落在原格内部
            ry = y0 + ROOT_ROW - 3
            draw.rectangle((x0 + 3, ry, x0 + CELL - 4, ry + 6), fill=DYE_RED)
        draw.text((x0 + 6, y0 + BLOCK_H + 3), str(tooth), fill=TEXT)


def new_image(rng):
    img = Image.new("RGB", (W, H), DARK)
    draw = ImageDraw.Draw(img)
    draw.rectangle((8, 8, W - 9, H - 9), outline=(140, 128, 110), width=2)
    return img, draw


def support_mask(missing_by_belt, belt_tops, n_by_belt):
    mask = np.ones((H, W), dtype=bool)
    for belt_top, n, missing in zip(belt_tops, n_by_belt, missing_by_belt):
        for i in missing:
            x0 = belt_x(i)
            y0 = belt_top + BLOCK_Y0
            mask[y0:y0 + BLOCK_H, x0:x0 + CELL] = False
    return mask


def belt_tops():
    return [TOP0 + k * ROW_PITCH for k in range(4)]


def build_original(gear, rng):
    n = len(BELTS[gear])
    img, draw = new_image(rng)
    draw.text((27, 16), f"ORIGINAL TOOTH BELT · WHEEL {gear} · ZERO TOOTH MARKED AT CELL 0", fill=TEXT)
    top = belt_tops()[0]
    patched = sorted(CARD["patched"]["left"]["A" if gear == "A" else "B"] if gear in ("A", "B")
                     else CARD["patched"]["right"]["C"])
    # B 原单把左右两口的补齿合并标注
    if gear == "B":
        patched = sorted(CARD["patched"]["left"]["B"] | CARD["patched"]["right"]["B"])
    draw_belt(draw, top, f"{gear} belt (native tooth order)", BELTS[gear], set(patched), None, set(), rng)
    mask = np.ones((H, W), dtype=bool)
    return np.asarray(img), mask, {"gear": gear, "teeth": n, "patched": patched,
                                   "belt_top": top, "root_row": top + BLOCK_Y0 + ROOT_ROW}


def build_witness(step, a0, b0, c0, rng, missing=()):
    img, draw = new_image(rng)
    p = teeth_at(step, a0, b0, c0)
    draw.text((27, 16), f"RETURN WITNESS STRIP · RUN STEP {step}", fill=TEXT)
    tops = belt_tops()
    strips = [
        ("A", BELTS["A"], set(), p["A"]),
        ("B-left", BELTS["B"], CARD["patched"]["left"]["B"], p["B_left"]),
        ("B-right", BELTS["B"], CARD["patched"]["right"]["B"], p["B_right"]),
        ("C", BELTS["C"], CARD["patched"]["right"]["C"], p["C"]),
    ]
    missing_map = {m[0]: set(m[1]) for m in missing}
    masks_missing = []
    for k, (label, belt, patched, dye_tooth) in enumerate(strips):
        key = label.split("-")[0] if label != "B-left" and label != "B-right" else label
        miss = missing_map.get(label, set())
        draw_belt(draw, tops[k], label, belt, set(patched), dye_tooth, miss, rng)
        masks_missing.append(miss)
    mask = support_mask(masks_missing, tops, [len(s[1]) for s in strips])
    meta = {"step": step, "a0": a0, "b0": b0, "c0": c0,
            "printed": {"A": p["A"], "B_left": p["B_left"], "B_right": p["B_right"], "C": p["C"]},
            "belt_tops": tops, "missing": {k: sorted(v) for k, v in missing_map.items()}}
    return np.asarray(img), mask, meta


def build_witness_custom(step, a0, b0, c0, printed_override, rng, missing=()):
    img, draw = new_image(rng)
    draw.text((27, 16), f"RETURN WITNESS STRIP · RUN STEP {step}", fill=TEXT)
    tops = belt_tops()
    strips = [
        ("A", BELTS["A"], set(), printed_override["A"]),
        ("B-left", BELTS["B"], CARD["patched"]["left"]["B"], printed_override["B_left"]),
        ("B-right", BELTS["B"], CARD["patched"]["right"]["B"], printed_override["B_right"]),
        ("C", BELTS["C"], CARD["patched"]["right"]["C"], printed_override["C"]),
    ]
    missing_map = {m[0]: set(m[1]) for m in missing}
    masks_missing = []
    for k, (label, belt, patched, dye_tooth) in enumerate(strips):
        miss = missing_map.get(label, set())
        draw_belt(draw, tops[k], label, belt, set(patched), dye_tooth, miss, rng)
        masks_missing.append(miss)
    mask = support_mask(masks_missing, tops, [len(s[1]) for s in strips])
    meta = {"step": step, "a0": a0, "b0": b0, "c0": c0,
            "printed": dict(printed_override),
            "belt_tops": tops, "missing": {k: sorted(v) for k, v in missing_map.items()}}
    return np.asarray(img), mask, meta


def save_png(name, rgb, mask):
    Image.fromarray(rgb).save(IMG / f"{name}.png")
    Image.fromarray((mask * 255).astype(np.uint8)).save(IMG / f"{name}-mask.png")


def main():
    rng = np.random.default_rng(15819)
    manifest = {"originals": [], "witness": []}
    for gear in ("A", "B", "C"):
        rgb, mask, meta = build_original(gear, rng)
        save_png(f"original-{gear.lower()}", rgb, mask)
        manifest["originals"].append({"file": f"original-{gear.lower()}.png", **meta})

    chosen = next(r for r in enumerate_assemblies() if r["kind"] == "left_only")
    a0, b0, c0 = chosen["a0"], chosen["b0"], chosen["c0"]
    # 采用装相的 4 条返件：第 0..3 响；其中第 3 响在 B-left 刻带做一枚缺扫（留待补）
    for step in range(4):
        missing = (("B-left", [teeth_at(step, a0, b0, c0)["B_left"]]),) if step == 3 else ()
        rgb, mask, meta = build_witness(step, a0, b0, c0, rng, missing=missing)
        save_png(f"witness-step{step}", rgb, mask)
        manifest["witness"].append({"file": f"witness-step{step}.png", **meta})

    # 对照返件：唯一“兼得”但不安全的装相 (b0=10,c0=2) 第 4 响（右口补齿相撞）
    rgb, mask, meta = build_witness(4, 0, 10, 2, rng)
    save_png("witness-bad-step4", rgb, mask)
    manifest["witness"].append({"file": "witness-bad-step4.png", **meta, "reject_expected": True})

    # 实印对不上：第 4 响 B-right 红印与 B-left 不满足半圈关系（BR 应为 BL+8）
    p_bad = teeth_at(4, 0, 10, 0)
    p_bad["B_right"] = (p_bad["B_left"] + HALF_OFFSET + 1) % NB
    rgb, mask, meta = build_witness_custom(4, 0, 10, 0, p_bad, rng)
    save_png("witness-conflict-step4", rgb, mask)
    manifest["witness"].append({"file": "witness-conflict-step4.png", **meta,
                                "conflict_expected": "B_right not half a turn from B_left"})

    # 返工改装后的第 4 响：仍采用 (b0=10,c0=0)，红印含左口目标对 A4-B左6
    rgb, mask, meta = build_witness(4, 0, 10, 0, rng)
    save_png("witness-fixed-step4", rgb, mask)
    manifest["witness"].append({"file": "witness-fixed-step4.png", **meta, "rework": True})

    manifest["chosen"] = {"a0": a0, "b0": b0, "c0": c0,
                          "left_hit": chosen["left_hit"], "right_hit": chosen["right_hit"]}
    manifest["card"] = card_jsonable()
    (DATA / "frame_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest["chosen"], ensure_ascii=False))
    print("frames written to", IMG)


if __name__ == "__main__":
    main()
