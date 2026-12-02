#!/usr/bin/env python3
"""End-to-end check for the GearProof oil distribution order (分油单).

Renders the GP-158 teaching bench vectors from the task specification and
exercises both the pure domain logic and the Flask workbench API:

  original trial          (13, 13, 102)  -> order, joint x~0.5, P~1.02
  return lock-left photo  (34,  3, 100)  -> Verify signs a left-locked order
  return lock-right photo ( 3, 34, 100)  -> fails a left order, signs a right order
  conflict control        (35, 35, 102)  -> rejected: no single (x, P)
  wrong supply mark       (34,  3, 100)  -> rejected: mark RGB mismatch
  support gap at zero                       -> pending (key reading missing)

Run: python3 scripts/oil_order_check.py
"""
import io
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np
from PIL import Image

from gearproof import oil_order as oo
from gearproof import oil_bench as ob
from gearproof.web import create_app

FAILURES = []
CHECKS = []


def check(name, condition, detail=""):
    CHECKS.append((name, bool(condition), detail))
    print(("  PASS " if condition else "  FAIL ") + name + ((" — " + detail) if detail and not condition else ""))
    if not condition:
        FAILURES.append(name + ((": " + detail) if detail else ""))


def png_upload(rgb, filename="photo.png"):
    buf = io.BytesIO()
    Image.fromarray(np.asarray(rgb, dtype=np.uint8)).save(buf, format="PNG")
    buf.seek(0)
    return buf, filename


def support_upload(valid, filename="support.png"):
    mask = (np.asarray(valid, dtype=bool).astype(np.uint8) * 255)
    buf = io.BytesIO()
    Image.fromarray(mask, mode="L").save(buf, format="PNG")
    buf.seek(0)
    return buf, filename


def main():
    print("== 1. Pure reading / decision logic ==")
    frames = {
        "O": ob.bench_frame((13, 13, 102), name="O", seed=15801),
        "A": ob.bench_frame((34, 3, 100), name="A", seed=15802),
        "B": ob.bench_frame((3, 34, 100), name="B", seed=15803),
        "C": ob.bench_frame((35, 35, 102), name="C", seed=15804),
    }
    order_left, arrays = oo.order_report(frames["O"], {"lock_side": "left"})
    grids = {r["ruler"]: r["grids"] for r in order_left["rulers"]}
    check("original reads 13/13/102", grids == {"left": 13, "right": 13, "bypass": 102}, str(grids))
    check("bypass P = 1.02", abs(order_left["statistics"]["pressure_factor_P"] - 1.02) < 1e-9)
    check("joint x ~ 0.5", abs(order_left["joint_fit"]["x"] - 0.5) < 0.01, str(order_left["joint_fit"]))
    check("both sides cannot be guaranteed", order_left["decision"]["both_guaranteed"] is False)
    check("robust left threshold ~0.6650",
          abs(order_left["decision"]["left_guarantee_x_min"] - 0.66503) < 1e-3)
    check("left lock x = 0.70", order_left["decision"]["lock_x"] == 0.70, str(order_left["decision"]["lock_x"]))
    check("left worst-case >= 0.25 over P in [0.85,1.15]",
          order_left["decision"]["guarantees"]["left"]["worst_amount"] >= 0.25,
          str(order_left["decision"]["guarantees"]["left"]["worst_amount"]))
    check("left worst-case value ~0.29155",
          abs(order_left["decision"]["guarantees"]["left"]["worst_amount"] - 0.29155) < 1e-4)
    check("right deferred (worst < target)",
          order_left["decision"]["guarantees"]["right"]["worst_amount"] < 0.25)
    check("evidence planes share grid",
          all(v.shape == frames["O"].shape for v in arrays.values()))
    check("per-cell original measurements preserved", len(order_left["ruler_cells"]) >= 130)

    verdict_a = oo.verify_return(order_left, frames["A"], {}, reference_frame=frames["O"])
    check("left order + (34,3,100) signs", verdict_a["status"] == "signed",
          verdict_a["headline"] + " " + str(verdict_a["rejection_reasons"]))
    verdict_b = oo.verify_return(order_left, frames["B"], {}, reference_frame=frames["O"])
    check("left order + (3,34,100) rejected commitment",
          verdict_b["status"] == "rejected" and "commitment_unmet:left" in verdict_b["rejection_reasons"],
          str(verdict_b["rejection_reasons"]))
    verdict_c = oo.verify_return(order_left, frames["C"], {}, reference_frame=frames["O"])
    check("(35,35,102) rejected as ruler conflict",
          verdict_c["status"] == "rejected"
          and any(r.startswith("ruler_conflict") for r in verdict_c["rejection_reasons"]),
          str(verdict_c["rejection_reasons"]))

    order_right, _ = oo.order_report(frames["O"], {"lock_side": "right"})
    check("right lock x = 0.30", order_right["decision"]["lock_x"] == 0.30)
    check("right worst-case ~0.29155",
          abs(order_right["decision"]["guarantees"]["right"]["worst_amount"] - 0.29155) < 1e-4)
    vr_b = oo.verify_return(order_right, frames["B"], {}, reference_frame=frames["O"])
    check("right order + (3,34,100) signs", vr_b["status"] == "signed", str(vr_b["rejection_reasons"]))
    vr_a = oo.verify_return(order_right, frames["A"], {}, reference_frame=frames["O"])
    check("right order + (34,3,100) rejected commitment:right",
          vr_a["status"] == "rejected" and "commitment_unmet:right" in vr_a["rejection_reasons"],
          str(vr_a["rejection_reasons"]))

    wrong = ob.bench_frame((34, 3, 100), name="WM", seed=15805,
                           mark_colours={"supply": (18, 18, 22)})
    verdict_wm = oo.verify_return(order_left, wrong, {}, reference_frame=frames["O"])
    check("wrong supply mark rejected",
          verdict_wm["status"] == "rejected"
          and any(r.startswith("mark_mismatch:supply") for r in verdict_wm["rejection_reasons"]),
          str(verdict_wm["rejection_reasons"]) + " " + json.dumps(
              verdict_wm["checks"]["marks"]["supply"]["comparison"], ensure_ascii=False))

    hole_frame = ob.bench_frame((34, 3, 100), name="H", seed=15806)
    hole_frame.valid[36, 20] = False
    verdict_pending = oo.verify_return(order_left, hole_frame, {}, reference_frame=frames["O"])
    check("missing support at zero -> pending", verdict_pending["status"] == "pending",
          str(verdict_pending["pending_reasons"]))

    sheet = ob.order_sheet_png(order_left, frames["O"])
    check("order sheet PNG rendered", sheet[:8] == b"\x89PNG\r\n\x1a\n" and len(sheet) > 2000,
          str(len(sheet)))

    print("== 2. Flask workbench HTTP flow ==")
    data_root = Path(tempfile.mkdtemp(prefix="gearproof-oil-check-"))
    app = create_app(data_root=str(data_root))
    client = app.test_client()

    tools = client.get("/api/tools").get_json()
    check("oil tool registered in Contact witness group",
          tools["tools"].get("oil-distribution-order", {}).get("group") == "Contact witness")

    ws = client.post("/api/workspaces", json={"title": "GP-158 oil check", "location": "/tmp"}).get_json()
    wid = ws["id"]

    def upload(vec, name, seed, **kwargs):
        frame = ob.bench_frame(vec, name=name, seed=seed, **kwargs)
        buf, filename = png_upload(frame.rgb, name + ".png")
        resp = client.post(
            f"/api/workspaces/{wid}/captures",
            data={"photo": (buf, filename), "name": name, "specimen_kind": "coupon",
                  "specimen_part": "inspection-rail", "light_mode": "reflected",
                  "instrument": "GP-158"},
            content_type="multipart/form-data",
        )
        assert resp.status_code == 201, (resp.status_code, resp.get_data(as_text=True))
        return resp.get_json()["id"], frame

    cid_o, frame_o = upload((13, 13, 102), "original 13-13-102", 15801)
    cid_a, _ = upload((34, 3, 100), "return left 34-3-100", 15802)
    cid_b, _ = upload((3, 34, 100), "return right 3-34-100", 15803)
    cid_c, _ = upload((35, 35, 102), "conflict 35-35-102", 15804)
    cid_wm, _ = upload((34, 3, 100), "wrong mark", 15805,
                       mark_colours={"supply": (18, 18, 22)})

    meas = client.post(f"/api/workspaces/{wid}/measure", json={
        "operation": "oil-distribution-order", "captures": [cid_o],
        "params": {"lock_side": "left"}, "save": True})
    check("Save finding creates oil order (201)", meas.status_code == 201,
          meas.get_data(as_text=True)[:400])
    order = meas.get_json()
    rid = order["id"]
    check("saved order report carries decision/commitment",
          order["report"]["decision"]["lock_x"] == 0.70
          and order["report"]["commitment"]["promised_sides"] == ["left"])
    detail = client.get(f"/api/results/{rid}").get_json()
    check("order detail includes review envelope", "review" in detail and "tables" in detail)

    def verify_json(cid, reviewer="QC-1", note=""):
        resp = client.post(f"/api/results/{rid}/oil-verify",
                           json={"capture_id": cid, "reviewer": reviewer, "note": note})
        assert resp.status_code == 201, (resp.status_code, resp.get_data(as_text=True))
        body = resp.get_json()
        return body["verdict"], body["verification"]

    v_a, rec_a = verify_json(cid_a, note="left install photo")
    check("HTTP verify A -> signed", v_a["status"] == "signed", v_a["headline"])
    v_b, _ = verify_json(cid_b)
    check("HTTP verify B -> rejected commitment", v_b["status"] == "rejected"
          and "commitment_unmet:left" in v_b["rejection_reasons"], str(v_b["rejection_reasons"]))
    v_c, _ = verify_json(cid_c)
    check("HTTP verify C -> rejected conflict", v_c["status"] == "rejected"
          and any(r.startswith("ruler_conflict") for r in v_c["rejection_reasons"]),
          str(v_c["rejection_reasons"]))
    v_wm, _ = verify_json(cid_wm)
    check("HTTP verify wrong-mark -> rejected", v_wm["status"] == "rejected"
          and any(r.startswith("mark_mismatch") for r in v_wm["rejection_reasons"]),
          str(v_wm["rejection_reasons"]))

    # Multipart return photo + optional support, uploaded directly by the verify call.
    frame_a = ob.bench_frame((34, 3, 100), name="A-upload", seed=15807)
    photo_buf, photo_name = png_upload(frame_a.rgb, "return-A.png")
    resp = client.post(
        f"/api/results/{rid}/oil-verify",
        data={"photo": (photo_buf, photo_name), "reviewer": "QC-2", "note": "direct upload",
              "bench_point": json.dumps([21, 86]), "supply_point": json.dumps([138, 86])},
        content_type="multipart/form-data")
    check("multipart verify upload -> 201 signed", resp.status_code == 201
          and resp.get_json()["verdict"]["status"] == "signed",
          resp.get_data(as_text=True)[:300])

    # Pending through multipart with a support mask that removes the left zero cell.
    hole = ob.bench_frame((34, 3, 100), name="H-upload", seed=15808)
    hole.valid[36, 20] = False
    p_buf, p_name = png_upload(hole.rgb, "return-H.png")
    s_buf, s_name = support_upload(hole.valid)
    resp = client.post(
        f"/api/results/{rid}/oil-verify",
        data={"photo": (p_buf, p_name), "support": (s_buf, s_name), "reviewer": "QC-2"},
        content_type="multipart/form-data")
    body = resp.get_json() if resp.status_code == 201 else {}
    check("multipart support gap -> pending", resp.status_code == 201
          and body["verdict"]["status"] == "pending", resp.get_data(as_text=True)[:300])

    history = client.get(f"/api/results/{rid}/oil-verifications").get_json()["verifications"]
    check("verification history persisted (>=6)", len(history) >= 6, str(len(history)))

    sheet_resp = client.get(f"/api/results/{rid}/oil-sheet.png")
    check("order sheet endpoint PNG", sheet_resp.status_code == 200
          and sheet_resp.data[:8] == b"\x89PNG\r\n\x1a\n", str(sheet_resp.status_code))

    # A second order locking the right branch, verified over HTTP.
    meas_r = client.post(f"/api/workspaces/{wid}/measure", json={
        "operation": "oil-distribution-order", "captures": [cid_o],
        "params": {"lock_side": "right"}, "save": True})
    rid_r = meas_r.get_json()["id"]
    vr = client.post(f"/api/results/{rid_r}/oil-verify",
                     json={"capture_id": cid_b, "reviewer": "QC-1"}).get_json()["verdict"]
    check("HTTP right order + B -> signed", vr["status"] == "signed", str(vr["rejection_reasons"]))

    # The GP-158 one-click demo workspace endpoint.
    demo = client.post("/api/workspaces/oil-demo", json={})
    check("GP-158 oil demo workspace created", demo.status_code == 200 and demo.get_json()["id"])

    summary = {
        "checks": len(CHECKS), "failures": FAILURES,
        "order_left_decision": {
            "lock_x": order_left["decision"]["lock_x"],
            "promised": order_left["decision"]["promised_sides"],
            "worst_left": order_left["decision"]["guarantees"]["left"]["worst_amount"],
            "rationale": order_left["decision"]["rationale_zh"],
        },
        "verdicts": {
            "A(34,3,100)_left_order": verdict_a["status"],
            "B(3,34,100)_left_order": verdict_b["status"],
            "C(35,35,102)": verdict_c["status"],
            "wrong_mark": verdict_wm["status"],
            "pending_support_gap": verdict_pending["status"],
            "B_right_order": vr_b["status"],
            "A_right_order": vr_a["status"],
        },
    }
    out = Path(tempfile.gettempdir()) / "gearproof-oil-order-check.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print("\n== summary ==")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\n{len(CHECKS) - len(FAILURES)}/{len(CHECKS)} checks passed; report at {out}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
