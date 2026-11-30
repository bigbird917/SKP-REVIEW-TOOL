# Stage 0 Artifact 2 — Message Contract (`messages.md`)

**Version 0.1.0 · Status: DRAFT for sign-off**
The four message types exchanged between the plugin and the platform. All payloads are JSON over HTTPS (plugin → platform) and the realtime channel or polling (platform → plugin). Element payloads inside these messages validate against `ir_schema.json#/$defs/element`.

## Global rules

1. **Every message is revision-keyed.** There is exactly one monotonic per-project watermark; there are no per-type watermarks.
2. **Every message is idempotent.** Replaying any message after a crash must change nothing a second time. Deliveries carry `message_id`; receivers dedupe on it.
3. **Element identity is `element_id` only.** Never name-matching, never order-in-list.
4. **Element payloads in messages are *partial* for deltas** (only changed fields) and *complete* for snapshots.
5. **Deleted elements are tombstones**: `{element_id, deleted_at_watermark}` — never physically absent from history, never re-emitted as new.

---

## 1. SNAPSHOT — full element list, paged

First build or recovery. **Never sent in one payload.** The server pages at ~500 elements; the client ACKs each page, which advances its watermark; a crash mid-build resumes from the last ACKed page, never from zero.

Request:

```json
{
  "type": "snapshot_request",
  "message_id": "uuid",
  "project_id": "uuid",
  "scope": { "level_id": "L3", "tier": "simple" },
  "page_cursor": null,
  "page_size": 500
}
```

Response (one page):

```json
{
  "type": "snapshot_page",
  "message_id": "uuid",
  "request_message_id": "uuid",
  "project_id": "uuid",
  "as_of_watermark": 412,
  "page_cursor": "opaque-opaque-token-or-null",
  "has_more": true,
  "levels": [ "...full level objects on page 1 only..." ],
  "grids": [ "...full grid objects on page 1 only..." ],
  "elements": [ { "...": "full element objects, complete, per ir_schema" } ]
}
```

Client ACK:

```json
{
  "type": "snapshot_ack",
  "message_id": "uuid",
  "request_message_id": "uuid",
  "project_id": "uuid",
  "acked_through_page_cursor": "opaque-token",
  "watermark": 412
}
```

**Snapshot invariants**
- All pages of one snapshot are served `as_of_watermark` — a single consistent cut, even if the IR advances mid-paging. Elements changed after the cut arrive later as deltas.
- Levels and grids ride on page 1 only.
- `snapshot_request` with `page_cursor: null` restarts; with a cursor resumes. Resume is the normal path after any interruption.

---

## 2. DELTA — platform → plugin: `{added, changed, deleted}`

Response to "anything since watermark N?" and pushed over realtime.

```json
{
  "type": "delta",
  "message_id": "uuid",
  "project_id": "uuid",
  "from_watermark": 412,
  "to_watermark": 415,
  "added":   [ { "element_id": "…", "tier": "simple", "confidence": "high", "geometry": { "…": "full" }, "height": { "…": "full" }, "member": { "…": "full" }, "flags": [] } ],
  "changed": [ { "element_id": "…", "revision": 414, "member": { "size": "W18x35" }, "height": { "resolved_mm": 4200 }, "flags": [ { "flag_id": "…", "type": "height_from_default", "severity": "warning", "status": "open" } ] } ],
  "deleted": [ { "element_id": "…", "deleted_at_watermark": 413 } ]
}
```

**Delta invariants**
- `changed` entries are **field patches, not full elements** — dot-path fields only (same shape as `history[].field_changes`). The client merges patch fields into the element it already holds; absent fields are untouched.
- `from_watermark` must equal the client's watermark. If it doesn't (client skipped ahead, server GC'd history), the server returns `delta_resync_required` and the client re-snapshots. This is the only path back to a snapshot after first contact.
- Deltas carry flags. A low-confidence or NEEDS INPUT element arrives *inside* the delta with its flag attached — flags are never a separate later delivery for the same element version.
- Empty delta: `to_watermark == from_watermark`, all three arrays empty. The polling payload is just `{"to_watermark": 412}` — a single number when nothing changed.

---

## 3. EVENT — plugin → platform

Five event kinds. All carry `element_id` and `origin`, and **`origin` is the echo-prevention field**:

- `edit_origin: "direct_edit"` — a human modified geometry in SketchUp. Platform treats this as a model-truth claim under the tolerance table.
- `edit_origin: "applied_delta"` — the plugin wrote a platform-issued delta, carrying `applied_watermark`. Platform **ignores** these as model claims (they echo what it already knows) but records them for delivery confirmation.

```json
{
  "type": "event",
  "message_id": "uuid",
  "project_id": "uuid",
  "client_session_id": "uuid",
  "watermark_hint": 412,
  "events": [
    {
      "kind": "edit",
      "element_id": "uuid",
      "origin": { "edit_origin": "direct_edit", "user_id": "uuid" },
      "field_changes": [
        { "path": "geometry.placement.origin.x_mm", "old": 12000, "new": 12050 },
        { "path": "height.resolved_mm", "old": 4200, "new": 4250 }
      ],
      "local_time": "2026-01-15T14:03:22Z"
    },
    {
      "kind": "delete",
      "element_id": "uuid",
      "origin": { "edit_origin": "direct_edit", "user_id": "uuid" }
    },
    {
      "kind": "correction",
      "element_id": "uuid",
      "origin": { "edit_origin": "direct_edit", "user_id": "uuid" },
      "correction": { "path": "member.size", "from": "W14x22", "to": "W18x35", "reason": "schedule on S3.2 says W18x35" },
      "feeds": "project_memory"
    },
    {
      "kind": "confirm",
      "element_id": "uuid",
      "origin": { "user_id": "uuid" },
      "resolves_flag": "flag-uuid"
    },
    {
      "kind": "rebuild_request",
      "element_id": "uuid",
      "origin": { "user_id": "uuid" },
      "target_tier": "middle"
    }
  ]
}
```

**Event invariants**
- Batched: the observer's debounce window collects events into one message; a 200-event drag arrives as one `edit` with merged `field_changes`.
- Queue is append-only and persisted with the model (attribute dictionary), so a crash between event and flush loses nothing.
- `correction` events write to Project Memory automatically; recurring corrections surface later as Pattern Memory *proposals* — never as rules without approval.
- The platform's response to a batch ACKs each `message_id` so the plugin can retire queued items. Un-ACKed events are re-sent; platform dedupes on `message_id`.

---

## 4. FLAG — platform → plugin/user

```json
{
  "type": "flag",
  "message_id": "uuid",
  "project_id": "uuid",
  "watermark": 415,
  "flags": [
    {
      "flag_id": "uuid",
      "element_id": "uuid",
      "type": "needs_input",
      "severity": "blocking",
      "message": "Beam B-104: no stated depth, no schedule entry, level table silent. NEEDS INPUT before build.",
      "detail": { "consulted": ["project_memory", "rule_library", "standards_library"] }
    },
    {
      "flag_id": "uuid",
      "element_id": "uuid",
      "type": "simplification_chorded_arc",
      "severity": "info",
      "message": "Curved wall built chorded at Simple tier; max sagitta error 8 mm.",
      "detail": { "max_sagitta_error_mm": 8, "tier": "simple" }
    }
  ]
}
```

**Flag invariants**
- Flags always carry `element_id` — the plugin can highlight the exact group in the model.
- `blocking` flags mean the element does **not** build. NEEDS INPUT is a valid, respected answer, not an error.
- Simplification flags are mandatory. An element with a simple-tier realization that omits its simplification flag is a **contract violation by the engine**, and scores as a `guessed` benchmark failure (see `benchmark_contract.md`).
- Flag resolution (`confirm`/`correct`/`reject` event) closes the loop into Project Memory.

---

## Open points for sign-off

1. Max delta batch size server-side (proposal: 2,000 elements or 2 MB, whichever first, then split into sequential deltas).
2. Realtime channel framing (same JSON envelopes over WebSocket) vs. polling-only for Stage 6.
3. Whether `rebuild_request` targeting `middle` tier requires editor role — proposal: yes.
