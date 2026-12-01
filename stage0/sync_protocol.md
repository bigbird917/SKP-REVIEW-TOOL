# Stage 0 Artifact 3 — Sync Protocol (`sync_protocol.md`)

**Version 0.1.0 · Status: DRAFT for sign-off**
How the two machines stay converged. Everything here derives from one invariant:

> **The platform owns interpretation; the model owns geometry as adjusted by the user. A disagreement flags the element — it never overwrites in either direction without the user.**

## 1. Watermarks

- **One watermark per project**: a single monotonic integer, incremented once per IR mutation. No per-type, per-level, or per-client watermarks.
- Every IR revision, every delta, every flag carries the watermark it belongs to.
- Clients store one number: "I have seen everything through watermark N."
- Watermarks are never reused and never skip backward. A client that observes `to_watermark < its own` treats it as a server error and re-snapshots.

## 2. Session lifecycle

### 2.1 First contact
```
connect → auth (scoped token) → snapshot_request(page_size=500)
  → snapshot_page ×k, snapshot_ack after each page
  → client watermark = as_of_watermark
  → build from snapshot, chunked, tier-respecting
  → open realtime channel (or start polling timer)
```

### 2.2 Steady state — the quiet loop
```
every 2–5 s (poll) or on push (realtime):
  GET /projects/:id/delta?since=N
  → empty: payload is one number, done
  → non-empty: apply added/changed/deleted in place, chunked (≤300 entities per
    model operation, yield between chunks), then advance watermark
```

The constant-exchange behaviour comes from frequency of tiny messages, never size. A poll that returns `{"to_watermark": 412}` costs effectively nothing and runs forever.

### 2.3 Reconnect
- Realtime drops → polling continues automatically; no user-visible state change.
- Anything while disconnected: the next delta covers the gap, or the model stayed editable and queued events flush on reconnect.
- Events queued offline flush **after** the pending delta is applied, so the user's edits are evaluated against current IR, not stale IR.

### 2.4 Crash recovery
- Model reopen: plugin reads stamped GUIDs from the model, sends `reconcile` = its watermark + its GUID inventory (ids only, no geometry).
- Server responds with: missing deltas, or a fresh paged snapshot if the client's watermark predates server GC.
- The local event queue survives in the model file; un-ACKed events re-send; platform dedupes on `message_id`. Replaying changes nothing twice.

## 3. Conflict resolution — the operational rule

The conflict rule becomes mechanical via the **tolerance table** (normative in `ir_schema.json#/$defs/default_tolerances`):

| Property | Tolerance | Truth | Meaning |
|---|---|---|---|
| `member.size`, `member.depth_mm` | exact (0) | platform | A W18x35 at the wrong depth is Wrong. Platform wins, model change raises `model_vs_ir_disagreement`. |
| `placement.origin` | ±25 mm | `model_within_tolerance` | User nudge within tolerance: model value adopted silently as adjusted geometry. Beyond: blocking flag. |
| `placement.rotation_deg` | ±1° | `model_within_tolerance` | Same pattern as position. |
| `height.resolved_mm` | ±25 mm | `model_within_tolerance` | Same pattern. |
| `gridline.position_mm` | exact (0) | platform | Grids are exact; any disagreement is blocking. |
| classification / tags / member designation | n/a | platform | Never silently overwritten by model geometry. |

**Resolution procedure** when a `direct_edit` event disagrees with the IR:

1. Compare per property against the table.
2. Within tolerance and truth = `model_within_tolerance` → adopt model value, stamp `corrected` in history, no flag. *The user moved the wall; that wall is now that position.*
3. Exact-truth properties or beyond-tolerance → set `model_vs_ir_disagreement` flag on the element, mark it `flagged`, **do not overwrite in either direction**, do not rebuild from IR.
4. Resolution belongs to the review queue (confirm = adopt model value into IR; reject = restore IR value into model at next delta). Either direction requires the user.

## 4. Echo prevention

The one-field rule that kills echo loops:

- Plugin-written changes carry `edit_origin: "applied_delta"` + `applied_watermark`. The platform ignores these as model claims and records them only as delivery confirmations.
- Human edits carry `edit_origin: "direct_edit"` and **no** watermark. Only these can claim model truth.
- The plugin never emits a `direct_edit` event for geometry it just applied from a delta — the observer must distinguish "observer fired because we built" from "user edited." (Implementation note for Stage 6: suspend observers during chunked build application.)

## 5. Multi-session convergence

- Every session's edits flow: `direct_edit` event → IR mutation (+1 watermark) → delta to **all** other sessions.
- Edit attribution (user, origin, timestamp) is stored on every event and rendered in history — two people in the same model see each other's work as ordinary deltas.
- Two simultaneous `direct_edit`s on the same element: both apply server-side in watermark order; the second comparison runs against the first's result, so the procedure in §3 resolves it identically to a single edit. No special case.

## 6. Realtime channel

- Same JSON envelopes over WebSocket while the panel is open; purely an optimization over polling.
- At-least-once delivery; clients dedupe on `message_id` (same rule as REST).
- Channel loss degrades to polling transparently; watermark math is identical on both paths.

## 7. Versioning

- Envelope carries `ir_version`. A client that does not support the server's IR version negotiates down or receives a clear error — never a silently misparsed payload.
- Brain and engine versions ride on IR revisions, not on sync messages; sync is interpretation-agnostic.

## Open points for sign-off

1. Poll interval default (proposal: 3 s, with adaptive backoff when idle >10 min).
2. Server GC horizon for delta history (proposal: keep 30 days or 10,000 revisions per project, whichever later; older clients re-snapshot).
3. Chunk size for plugin-side application (proposal: 300 entities per model operation, matching `builder.rb`).
