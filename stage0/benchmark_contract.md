# Stage 0 Artifact 4 — Benchmark Contract (`benchmark_contract.md`)

**Version 0.1.0 · Status: DRAFT for sign-off**
The definition of "accurate." Every Brain or Interpretation Engine change is scored against this contract before it ships; a change that lowers the score does not ship.

## 1. The golden set

- One completed, curated drawing set with a human-verified answer key: every element's type, size, position, rotation, height, tier, and correct flags.
- Stored as a frozen IR file (`golden_ir.json`) + the source PDFs, versioned together. The key is edited only through a signed change record, never casually.
- Minimum viable key: ~150 elements spanning columns, beams, joist zones, slabs, footings, braces, at least one curved element, at least one raster/OCR sheet, at least one NEEDS INPUT case.
- Grows over time; each growth is itself a versioned event (`golden_set v1.1`).

## 2. Determinism requirements (what makes scoring possible)

The Interpretation Engine must be a pure function of `(PDF set, Brain version, engine version, config)`:

1. No wall-clock, no randomness, no environment reads inside the engine.
2. No unordered iteration where order affects output — all groupings sorted by stable keys.
3. Input PDFs are hashed; the run record stores `(pdf_hashes, brain_version, engine_version, config) → output_ir_hash`.
4. Same inputs → byte-identical output. Enforced by a CI check that runs the golden set twice and compares hashes.

## 3. Scoring

Run = full pipeline over the golden set. Each answer-key element is matched to exactly one output element by the matcher (nearest-placed, same-type, tolerant of the placement tolerance — matching is not scored, only classification is).

### Per-element verdicts

| Verdict | Meaning |
|---|---|
| **Correct** | Found; all scored properties within the tolerance table; tier and flags as expected. |
| **Missed** | In the key, absent from the output. |
| **Wrong** | Found, but a scored property is out of tolerance. **A W18x35 reported at any other depth is Wrong, not "close enough"** — size is exact by the tolerance table. |
| **Guessed** | Found and dimensionally fine, **but the anti-faking rule was violated**: a simplification exists without its mandatory flag, a height was taken from `brain_default` without the `height_from_default` flag, a simple-tier element lacks its simplification flags, or a flagged-NEEDS-INPUT element was built anyway. |
| **Spurious** | In the output, absent from the key. |

The `guessed` verdict is the enforcement arm of the anti-faking rule: **a silent simplification scores as Guessed even when the model looks fine.** Flags are part of correctness, not decoration.

### Per-element scored properties (from the tolerance table)

- `member.size` / `member.depth_mm` — exact
- `placement.origin` — ±25 mm
- `placement.rotation_deg` — ±1°
- `height.resolved_mm` — ±25 mm
- `height.applied` — must equal the key's expected rule outcome (e.g. where the key says NEEDS INPUT, the output must not have built)
- flags — presence of every mandatory flag, absence of spurious blocking flags
- `tier` — must equal the key's expected tier

### Report metrics

```
precision        = correct / (correct + wrong + guessed + spurious)
recall           = correct / (correct + wrong + guessed + missed)
faked_fraction   = guessed / (correct + wrong + guessed)
flag_precision   = correctly-raised flags / all raised flags
score            = f1 × (1 − faked_fraction)
```

`score` is the ship gate. `faked_fraction > 0` on any element class is also a standalone gate failure — dimensionally perfect output that fakes fidelity does not ship.

### Class-level reporting

Scores are reported per element class (columns, beams, joist zones, slabs, footings, braces, curved) and per extraction basis (vector vs. raster). A change that improves overall f1 while degrading a class beyond its recorded baseline does not ship.

## 4. Tier verification

- Elements declare `tier`. The scorer verifies the built representation matches the declared tier's promise:
  - **Simple**: prismatic solid, true size, true position. Chorded arcs allowed only with `simplification_chorded_arc` flag and ≤10 mm max sagitta error. Slopes may be flattened only with `simplification_slope_ignored`. Openings may be omitted only with `simplification_opening_uncut`. Joist zones are a zone + spacing pattern.
  - **Middle**: cut openings, dimensioned slopes, individual laid-out joists, true arcs.
- A simple model cannot pass as middle: `representations` is checked against tier (e.g. `true_arc` at simple = fail).
- A middle benchmark case scored at simple tier = Wrong at middle; the tiers are scored as separate classes so neither can hide the other.

## 5. Regression gates (CI)

Every change to the Brain or the engine runs:

1. Determinism check: two runs, identical output hashes.
2. Full golden-set scoring.
3. Gates:
   - `score ≥ previous released score` (no regressions, full stop)
   - `faked_fraction == 0`
   - no class baseline degraded
   - no previously-Correct element became Wrong or Guessed
4. The run record (versions, input hashes, output hash, report) is appended to the benchmark log — the benchmark itself is append-only, like everything else in this system.

## 6. What the benchmark deliberately does not cover

- Aesthetic/model-organization quality (groups, tags cleanliness) — covered by review, not scoring.
- Sheets outside the golden set's disciplines — added as they're curated.
- Sync behaviour — covered by the sync protocol's own conformance tests (Stage 5), not by interpretation scoring.

## Open points for sign-off

1. Which completed set becomes golden v1 (proposal: the smallest real set with all element classes present).
2. Matcher tie-breaking when two same-type elements are within tolerance of each other (proposal: stable order by element_id in the output; scorer reports ambiguity as a warning, not an error).
3. Whether `flag_precision` should gate shipping in v1 or only be reported (proposal: report only; gate in v1.1 once the flag inventory stabilizes).
