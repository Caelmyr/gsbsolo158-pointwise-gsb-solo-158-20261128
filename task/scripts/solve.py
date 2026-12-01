#!/usr/bin/env python3
"""低速齿轮教具装相试车 —— 工卡与纯算术枚举（权威求解，不依赖 GearProof）。

三只实轮 A/B/C 的整周展开齿带，齿号按各自齿数绕回。
第 t 响（t=0..T）啮合口上的原齿号：
  A(t)       = (a0 + t) mod nA             A 左对齿固定 a0=0，每响进一齿
  B_left(t)  = (b0 - t) mod nB             B 两边每响回退一齿
  B_right(t) = (b0 + nB/2 - t) mod nB      右口起齿与左口相差半圈（B 为偶数齿轮）
  C(t)       = (c0 + t) mod nC             C 每响进一齿
约束：任一口任一响，两侧补齿不得同时对上。
"""
import json
from pathlib import Path

TASK = Path(__file__).resolve().parent.parent
DATA = TASK / "data"

NA, NB, NC = 12, 16, 10
HALF = NB // 2
T_MAX = 11

BELTS = {"A": list(range(NA)), "B": list(range(NB)), "C": list(range(NC))}

CARD = {
    "max_step": T_MAX,
    "start_ranges": {"B_left": (6, 10), "C": (0, 6)},
    "a0_fixed": 0,
    "patched": {
        "left": {"A": {0, 4, 8}, "B": {5, 9, 12}},
        "right": {"B": {1, 5, 9}, "C": {3, 6, 7}},
    },
    "wanted": {
        "left": {"A": 4, "B": 6},
        "right": {"B": 14, "C": 6},
    },
}


def teeth_at(t, a0, b0, c0):
    return {
        "A": (a0 + t) % NA,
        "B_left": (b0 - t) % NB,
        "B_right": (b0 + HALF - t) % NB,
        "C": (c0 + t) % NC,
    }


def collisions(a0, b0, c0):
    out = []
    for t in range(T_MAX + 1):
        p = teeth_at(t, a0, b0, c0)
        if p["A"] in CARD["patched"]["left"]["A"] and p["B_left"] in CARD["patched"]["left"]["B"]:
            out.append({"step": t, "mouth": "left", "A": p["A"], "B_left": p["B_left"]})
        if p["B_right"] in CARD["patched"]["right"]["B"] and p["C"] in CARD["patched"]["right"]["C"]:
            out.append({"step": t, "mouth": "right", "B_right": p["B_right"], "C": p["C"]})
    return out


def wanted_hits(a0, b0, c0):
    left_t = right_t = None
    for t in range(T_MAX + 1):
        p = teeth_at(t, a0, b0, c0)
        if left_t is None and p["A"] == CARD["wanted"]["left"]["A"] and p["B_left"] == CARD["wanted"]["left"]["B"]:
            left_t = t
        if right_t is None and p["B_right"] == CARD["wanted"]["right"]["B"] and p["C"] == CARD["wanted"]["right"]["C"]:
            right_t = t
    return left_t, right_t


def enumerate_assemblies():
    lo_b, hi_b = CARD["start_ranges"]["B_left"]
    lo_c, hi_c = CARD["start_ranges"]["C"]
    rows = []
    for b0 in range(lo_b, hi_b + 1):
        for c0 in range(lo_c, hi_c + 1):
            lt, rt = wanted_hits(0, b0, c0)
            col = collisions(0, b0, c0)
            if col:
                kind = "unsafe"
            elif lt is not None and rt is not None:
                kind = "both"
            elif lt is not None:
                kind = "left_only"
            elif rt is not None:
                kind = "right_only"
            else:
                kind = "neither"
            rows.append({"a0": 0, "b0": b0, "c0": c0, "safe": not col, "kind": kind,
                         "left_hit": lt, "right_hit": rt, "collisions": col})
    return rows


def card_jsonable():
    return json.loads(json.dumps(CARD, default=lambda o: sorted(o) if isinstance(o, set) else str(o)))


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    rows = enumerate_assemblies()
    summary = {}
    for kind in ("both", "left_only", "right_only", "neither", "unsafe"):
        summary[kind] = sum(r["kind"] == kind for r in rows)
    chosen = next(r for r in rows if r["kind"] == "left_only")
    out = {"counts": BELTS and {"NA": NA, "NB": NB, "NC": NC}, "card": card_jsonable(),
           "summary": summary, "chosen": chosen, "assemblies": rows}
    (DATA / "solver.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    print(f"chosen: b0={chosen['b0']} c0={chosen['c0']} left_hit@{chosen['left_hit']} "
          f"right_hit={chosen['right_hit']} safe={chosen['safe']}")
    for r in rows:
        print(f"b0={r['b0']:2d} c0={r['c0']:2d} {r['kind']:10s} safe={r['safe']!s:5} "
              f"L@{str(r['left_hit']):>4} R@{str(r['right_hit']):>4} coll={len(r['collisions'])}")


if __name__ == "__main__":
    main()
