#!/usr/bin/env python3
"""独立返照核验（只信实印，不信声明装相/预计响次）。

对每条返件的四个 witness-check finding：
  1. 每条刻带至多一枚红印；多印即退；
  2. 从实印齿号反推 (a0,b0,c0)，并用 B 两侧校验半圈（相差 nB/2）；
     B 两侧对不上 -> 实印彼此对不上，退；
  3. 反推装相重算 0..T，任一补齿相撞 -> 明显不符，退；
  4. 缺扫留待补 -> note；
  5. 安全走完且原单答应的左对齿 (A4,B6) 在限位内出现 -> verified；返工后兑现同样放行。
结论经真实 store review 接口写入对应 witness-check finding。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, "/opt/pointwise-env/site-packages")
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, "/workspace")

from gearproof.store import WorkspaceStore
from gearproof.reviews import change_status
from solve import NB, T_MAX, wanted_hits, collisions

TASK = Path(__file__).resolve().parent.parent
DATA = TASK / "data"
STORE_ROOT = TASK / "gp_store"
HALF = NB // 2


def assess(strip):
    belts = strip["belts"]
    step = strip["step"]
    printed, missing = {}, {}
    for label, rec in belts.items():
        marks = rec["printed"]
        missing[label] = rec["missing"]
        if len(marks) > 1:
            return {"verdict": "retake", "reason": f"{label} 刻带出现 {len(marks)} 枚印，每条刻带只允许一枚"}
        printed[label] = marks[0] if marks else None

    a0 = (printed["A"] - step) % 12 if printed["A"] is not None else None
    c0 = (printed["C"] - step) % 10 if printed["C"] is not None else None
    b0 = None
    half_ok = True
    if printed["B_left"] is not None:
        b0 = (printed["B_left"] + step) % NB
    elif printed["B_right"] is not None:
        b0 = (printed["B_right"] - HALF + step) % NB
    if printed["B_left"] is not None and printed["B_right"] is not None:
        half_ok = (b0 + HALF - step) % NB == printed["B_right"]

    inferred = {"a0": a0, "b0": b0, "c0": c0, "half_turn_ok": half_ok}
    if not half_ok:
        return {"verdict": "retake", "reason": "B 左右实印不满足半圈（相差 8 齿），实印彼此对不上", **inferred}
    if None in (a0, b0, c0):
        return {"verdict": "note", "reason": "关键刻带缺扫，装相无法完整反推，留待补扫", **inferred}

    col = collisions(a0, b0, c0)
    if col:
        return {"verdict": "retake", "reason": f"反推装相在限位内有 {len(col)} 次补齿相撞，不能安全走完",
                "collisions": col, **inferred}
    lt, rt = wanted_hits(a0, b0, c0)
    open_missing = [k for k, v in missing.items() if v]
    if open_missing:
        return {"verdict": "note", "reason": f"缺扫 {open_missing} 留待补；反推装相安全，左对齿命中响次={lt}",
                "left_hit": lt, "right_hit": rt, **inferred}
    if lt is not None:
        return {"verdict": "verified", "reason": f"实印反推装相安全走完，原单答应左对齿 A4-B6 在第 {lt} 响兑现",
                "left_hit": lt, "right_hit": rt, **inferred}
    return {"verdict": "retake", "reason": "装相虽安全但未兑现原单答应的对齿",
            "left_hit": lt, "right_hit": rt, **inferred}


def main():
    index = json.loads((DATA / "store_index.json").read_text())
    store = WorkspaceStore(STORE_ROOT)
    decisions = []
    for strip in index["witness"]:
        verdict = assess(strip)
        note = json.dumps({"file": strip["file"], **verdict}, ensure_ascii=False)
        # 把同一结论写到该返件的四个刻带 finding 上
        for label, rec in strip["belts"].items():
            history = store.review_history(rec["result"])
            revision = history[-1]["revision"] if history else 0
            change_status(store, rec["result"],
                          {"status": verdict["verdict"], "reviewer": "QC", "note": note, "revision": revision})
        decisions.append({"file": strip["file"], "declared": strip["declared_assembly"], **verdict})

    run = [d for d in decisions if d["file"].startswith("witness-step")
           or d["file"] == "witness-fixed-step4.png"]
    run_keys = {(d["a0"], d["b0"], d["c0"]) for d in run if None not in (d["a0"], d["b0"], d["c0"])}
    out = {"cross_strip_consistent": run_keys == {(0, 10, 0)},
           "run_assemblies": sorted(run_keys), "decisions": decisions}
    (DATA / "review_decisions.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    for d in decisions:
        print(f"{d['file']:28s} -> {d['verdict']:8s} {d['reason']}")
    print("cross-strip consistent:", out["cross_strip_consistent"])


if __name__ == "__main__":
    main()
