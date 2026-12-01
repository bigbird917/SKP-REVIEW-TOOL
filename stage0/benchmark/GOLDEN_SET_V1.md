# Golden Set v1 — Candidate Assessment

**Set:** `251120 - STRUCT - R26-261029.pdf` (12 sheets, S-series, vector PDF)
**Status:** candidate accepted as golden set v1 **seed**, with scope adjustments below
**Inventory:** `golden_set_v1_inventory.json` (extracted from the PDF text layer, pending human verification of every value)

## Why this set works

1. **Fully vector.** All 12 sheets carry a real text layer plus dense vector linework (12k–94k paths per plan sheet). Every extraction basis in the contract is exercised at the `vector_geometry` / `schedule` / `dimension` level — no OCR degradation anywhere in the set. Per `ir_schema.json` `basis_caps`, this supports **high confidence** throughout, which makes it a clean baseline: scoring errors will expose engine bugs, not extraction noise.
2. **Schedules exist and are machine-readable.** Column, slab, foundation, and beam schedules all present with explicit sizes (C812–C1024, CS-4/CS-6, CF12/CF24, F24–F54, CB812–CB854). This directly exercises the exact-size rule: `member.size` is `read_from_plan`/`schedule`, tolerance 0.
3. **A real level table with NAVD datum** appears on the plan sheets (FOUNDATION PLAN +8.50' through T.O. UPPER ROOF +26.46'), including partially-stepped values (GARAGE −2'0", GRADE −5'6", T.O. TRUSS @ GARAGE 9'8"). Heights resolve at `stated_dimension` and `level_table` — the two top rules — so the `brain_default` and `needs_input` paths need synthetic test cases layered on top (see below).
4. **Element-class breadth is good for v1**: concrete columns + HSS steel column, concrete/tie/steel beams (W16X26), wood truss joist zones (18" deep @ 16" o.c.), slabs, continuous + pad footings, 8" CMU walls with bond beams, wall/roof openings, embed-plate connections, grid bubbles A–E / 1–5. Cross-sheet corroboration is genuinely exercisable: the same columns and beams appear on plans, framing plans, and elevations.

## Gaps against the Stage 0 benchmark requirements — and resolutions

| Contract requirement | This set | Resolution for golden v1.0 |
|---|---|---|
| ≥1 curved element | none present | **Waived for v1.0.** Curved-element scoring activates in golden v1.1 when a set containing arcs is curated. The chorded-arc / true-arc machinery stays in the schema and scorer, untested by the gate until then. |
| ≥1 raster/OCR sheet | none — all vector | **Waived for v1.0.** Add one rasterized copy of a sheet as a separate benchmark input in v1.1 to exercise the low-confidence cap path. |
| ≥1 NEEDS INPUT case | not needed by the drawings | **Synthetic case:** blank one schedule entry in a derived copy of the PDF and expect the affected element to resolve `needs_input` — this tests the height-rule fallback order deterministically. |
| ≥1 brace | none visible | Dropped from required classes for this set; brace scoring rides on a future set. |
| ~150 elements | pending count at key-curation time | Preliminary estimate: 40+ columns, 60+ beam/tie-beam segments, 10+ footings, 8+ wall runs, 6+ slabs/zones — comfortably in range. Exact count fixed when the answer key is frozen. |

## Uplift connectors — scope note

Simpson DETA20/HTS20/HETA20 callouts with uplift values (e.g. 1682 lbs) appear on the upper-roof plan. These are **not IR elements** in Stage 0 scope; they are recorded as element `source` annotations. The scorer ignores them; do not count them as Spurious.

## What must happen before this becomes the frozen key

1. Human verification of every value in `golden_set_v1_inventory.json` against the sheets (schedule sizes, level table, grid labels).
2. Full element-by-element answer key: type, size, position, rotation, height, expected tier, expected flags — the ~150-entry key.
3. Compute and record the PDF's SHA-256 into the inventory (replace `REPLACE_AT_COMMIT_TIME`).
4. Freeze as `golden_set v1.0`; thereafter key edits only via signed change record.

## Verified extraction summary (from text + visual inspection)

- Sheets S-0.0 → S-4.1 as indexed in the inventory JSON.
- Column schedule (word-position reconstruction): C812, C816, C817, C818, C826, C836, C1824 — with per-mark vertical bars and tie spacing captured.
- Beam schedule: CB812, CB816, CB818, CB818A, CB818B, CB824A, CB848, CB853, CB854, CB1824; tie beams TB812/TB816/TB824/TB853; unscheduled default per notes: min 8"×12" with 2-#5 T&B, #3 ties.
- Foundation: continuous CF12 (12"×12"), stem CF24 (24"×16"), pads F24/F36/F42/F48/F54; 3000 psf soil bearing noted.
- Slabs: CS-4, CS-6 (slab schedule) and CS-5 (concrete floor schedule, S-1.2).
- Steel: W16X26 beam, HSS6X8X3/8 column, 12"×8"×3/8" embed plates.
- Walls: 8" CMU, #5 vertical @ 24" o.c. max, TB812 at top; hatch-coded wall legend.
- Trusses: 18" deep wood trusses @ 16" o.c. max; joist zones at Simple tier, individual layout at Middle.

### First-pass discrepancy audit (2026-12-01, machine-resolved)

Six inventory errors were found and corrected before human verification began; each is logged in `corrections_log` in the JSON:

1. **C1024 never existed** — a visual-sheet misread of **C1824** (24"×18", (10)#6, #3 @ 12" o.c.), which was missing from the schedule capture.
2. **C817 was missing** from the schedule capture (8"×17", (6)#5) despite appearing as a plan callout.
3. **C270 / C476 / C404 were regex false positives** — ASTM standards in the S-0.0 general notes (mortar, grout, grout aggregate), not column callouts.
4. **F48 pad was missing** from the foundation schedule (48"×16", (5)#5 top/bottom).
5. **Bare CB824 does not exist** — the schedule carries CB824A only; **CB1824** (18"×24") was missing.
6. **HSS6X8X3 was truncated** — full designation HSS6X8X3/8.
7. **CS-5 top elevation was wrong** — the schedule's columns are TAG | THICKNESS | TOP ELEVATION | REINFORCEMENT | COMMENTS; I had recorded the THICKNESS cell (0'-5") as the top elevation. Verified cell-by-cell by column x-position reconstruction plus a 3x-zoom visual crop: thickness 0'-5" (5"), **top elevation 11'-6"**, reinforcement #4 @ 10" o.c. each way mid-depth, 1½" top/bottom clear cover. The CS-4/CS-6 rows belong to S-1.1's slab-on-grade schedule; CS-5 is the elevated floor slab on S-1.2's concrete floor schedule — the only row in it.

**Resolved (user confirmation):** CS-5's TOP ELEVATION 11'-6" is measured to **top of slab** (`elevation_basis: top_of_concrete` in the schema's terms). Relative to the FOUNDATION PLAN 0'-0" datum (+8.50 NAVD), the slab top is **+20.00 NAVD** — a level defined by this schedule rather than the plan level table (it sits between T.O. TRUSS @ GARAGE +18.17 and B.O. TRUSS @ MAIN ROOF +20.50). For the golden key: CS-5's height resolves at `stated_dimension` with `elevation_basis: top_of_concrete`, high confidence, no flag needed for the level-table non-match — but the engine should still record `level_table_match: none` on the element so the provenance is explicit.

Lesson applied to the engine: single-method extraction (visual model OR regex OR table read) is insufficient — the schedule rows were only trustworthy after word-position reconstruction across the table region, which is exactly the cross-check the Interpretation Engine must perform between its own extraction passes.
