# Interpretation Engine — Stage 3 prototype

First vertical slice of the Stage 3 pipeline: vector PDF in → Building IR out → scored against the golden-key fixture.

## Run

```bash
pip install -r requirements.txt
python3 -m engine.run_benchmark stage0/benchmark/source/251120-STRUCT-R26-261029.pdf --write-runs
```

The run fails (exit 2) if two consecutive runs produce different output — the determinism contract from `benchmark_contract.md` is enforced on every run, not just in CI.

## Modules

| Module | Job |
|---|---|
| `pdf_tables.py` | Locates schedule tables by title anchors, reconstructs rows from word positions (multi-line headers, wrapped cells, continuation lines) |
| `brain.py` | Brain v1: mark→type rules, ft-in parsing, height-rule order (`stated_dimension → level_table → brain_default → needs_input`), basis confidence caps, seeded project-memory level table (NAVD) |
| `interpret.py` | Schedule rows → IR elements with provenance (sheet refs, Brain shelf/rule refs), deterministic element IDs (uuid5 over PDF hash + sheet + mark) |
| `score.py` | Scores engine output against `stage0/benchmark/golden_key.json` specimens; computes correct/wrong/guessed/missed, faked_fraction, f1, ship gates |
| `run_benchmark.py` | End-to-end CLI + determinism check; writes `stage0/benchmark/runs/latest/` |

## Current scope and honest gaps

- **Schedule-derived catalog elements only.** The engine reads the five schedule tables (column, slab, floor, foundation, beam/tie-beam) and emits unplaced catalog elements (`geometry_status: unplaced_catalog`). Plan-linework interpretation (placement, geometry, cross-sheet corroboration of geometry) is the next slice.
- **`unplaced_catalog` is a contract feedback item.** `ir_schema.json` currently requires `geometry` on every element; catalog elements have no placement yet. Stage 0 needs a follow-up: either make geometry optional for `lifecycle: draft` elements or add an explicit unplaced variant. Raised, not silently worked around.
- **Cross-sheet duplicates emitted as-is.** The beam schedule appears on S-1.2 and S-1.3; both are emitted (different element IDs). Merging with `corroboration_rank` comes with the corroboration work.
- **Height rules exercised for real:** CS-5 resolves at `stated_dimension` (top of slab, `level_table_match: none` recorded); every element without a stated elevation queues as NEEDS INPUT with a blocking flag — nothing gets a height by silence.
