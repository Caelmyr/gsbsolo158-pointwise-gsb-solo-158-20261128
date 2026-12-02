# GearProof

GearProof compares original optical photographs of small gear crown sections and marking-dye witnesses on a shared detector grid. It saves the original image and its independent detector support with each finding.

- Mark a small crown sector and read the two original tooth boundaries at the tip and root. Inspect the projected root pitch and full measured widths between those rows.
- Save a measured tooth, open the same-grid witness photograph, and select the actual saved tooth in **Tooth witness check**. This reads the original marked dye within the saved root row.
- Compare dye coverage and repeated witness prints. Inspect original bore and fixture rim cues or map possible surface marks.

## Oil distribution order (分油单 · GP-158 three-ruler bench)

The **Contact witness** group also contains **分油单 · Three-ruler oil order** (`oil-distribution-order`). It turns one timed GP-158 teaching photograph (158×100) into a reusable distribution order:

- Three collection rulers lie on original rows **36 / 51 / 66**, columns **20–137**; the bench-number mark is at **(21,86)** and the supply mark at **(138,86)**.
- Each ruler is read from its zero as the continuous solid run under the old red-dye threshold (`R − max(G,B) ≥ 0.25`) to the first solid-empty grid. One original grid = **0.01** oil unit; quantities are recorded to the nearest grid with ±0.5 grid allowed. Every red cell and the first empty cell keep their original RGB/signal evidence; red on axle/wheel prints outside the ruler rows is never counted.
- The fixed-bypass reading is the shared pressure factor **P** (allowed **0.85–1.15**); the one continuous tongue position **x ∈ [0.20, 0.80]** calibrates `left = P·x³`, `right = P·(1−x)³`. All three rulers are joint-fitted to a single `(x, P)` — the two branches never get separate positions or pressures.
- Over the whole envelope both tooth faces (target **0.25**) cannot be guaranteed at once: guaranteeing the left needs `x ≥ 0.6650`, guaranteeing the right needs `x ≤ 0.3350`. The order therefore locks one real position (default **x = 0.70, promise left**, worst-case `0.85·0.70³ = 0.2916`; choose `lock_side=right` for the mirror **x = 0.30**) and records the deferred side.
- **Save finding** stores the original readings/cells/mark RGB, the joint adoption, the lock and the commitment as a fingerprinted result (with an annotated PNG sheet at `/api/results/<id>/oil-sheet.png`).
- On the saved order, **Verify finding · 签收核验** accepts a later same-bench/same-timing photo with its support (imported capture or direct upload), checks both marks against the original photo's actual RGB, re-reads the three rulers from this run's red/empty evidence, requires one shared `(x, P)` and that every half-grid-compatible reality still meets the promised branch. Outcomes are `signed` (签收), `rejected` (退回: mark mismatch, three-ruler conflict such as `(35,35,102)`, or unmet commitment) and `pending` (待补: key reading/support missing). The planned `x` and the previous pressure are never reused.

The task vectors are exercised by `scripts/oil_order_check.py` (renders `(13,13,102)` original, `(34,3,100)` and `(3,34,100)` two real installs, the `(35,35,102)` conflict control, a wrong-mark and a support-gap case, then drives the Flask API):

```sh
python3 scripts/oil_order_check.py
```

The header **Open GP-158 oil bench** button creates a synthetic 158×100 exercise workspace with the original `13/13/102` trial and axle/wheel dye distractors.

The GP-6 demonstration images are synthetic. This workbench measures optical evidence in a two-dimensional raster. It does not infer load, contact pressure, defect depth or production acceptance.

[KHK gear tooth technical information](https://dpk3n3gg92jwt.cloudfront.net/domains/khk.us/06-miter-gears.pdf)
