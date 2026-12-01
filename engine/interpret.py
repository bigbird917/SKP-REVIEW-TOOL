"""Interpretation Engine: schedule tables -> Building IR elements."""

from __future__ import annotations

import hashlib
import re
import uuid

from . import brain
from .pdf_tables import Table

IR_VERSION = "0.1.0"
ENGINE_VERSION = "0.1.0"

SHEET_BY_PAGE = {
    1: "S-0.0", 2: "S-1.1", 3: "S-1.2", 4: "S-1.3", 5: "S-2.0", 6: "S-2.1",
    7: "S-2.2", 8: "S-2.3", 9: "S-3.0", 10: "S-3.1", 11: "S-4.0", 12: "S-4.1",
}

NUMERIC_FIELDS = {"width_in", "depth_in", "thickness_in"}


def build_ir(pdf_bytes: bytes, tables: list[Table]) -> dict:
    elements: list[dict] = []
    seen: set[tuple] = set()
    for table in tables:
        sheet = SHEET_BY_PAGE[table.page]
        for row in table.rows:
            mark = _mark_of(row)
            if mark is None:
                continue
            key = (mark, sheet)
            if key in seen:
                continue
            seen.add(key)
            elements.append(_interpret_row(table.kind, mark, row, sheet, table.page, pdf_bytes))
    elements.sort(key=lambda e: e["element_id"])
    return {
        "ir_version": IR_VERSION,
        "engine_version": ENGINE_VERSION,
        "brain_version": brain.BRAIN_VERSION,
        "revision": 1,
        "geometry_policy": "unplaced_catalog — schedule-derived elements carry no placement; "
                           "geometry arrives with plan interpretation",
        "elements": elements,
    }


def _mark_of(row: dict) -> str | None:
    for label in sorted(row):
        first = row[label].split(" ")[0]
        if brain.classify_mark(first):
            return first
    return None


def _interpret_row(kind, mark, row, sheet, page, pdf_bytes) -> dict:
    element_type = brain.classify_mark(mark)
    height = brain.resolve_height(_top_elevation(kind, row))
    blocked = height["applied"] == "needs_input"

    member = _member_of(kind, row)
    flags = []
    if blocked:
        flags.append(_flag("needs_input", "blocking", f"{mark}: no stated elevation on schedule; placement not yet interpreted"))

    return {
        "element_id": _element_id(pdf_bytes, mark, sheet),
        "mark": mark,
        "type": element_type or "generic",
        "level_id": None,
        "tier": "simple",
        "confidence": brain.confidence_for_basis("schedule"),
        "revision": 1,
        "lifecycle": "flagged" if blocked else "draft",
        "geometry_status": "unplaced_catalog",
        "member": member,
        "height": height,
        "source": {
            "sheet_refs": [{"sheet_id": sheet, "page": page, "basis": "schedule", "corroboration_rank": 1}],
            "rule_refs": _rule_refs(kind, height),
        },
        "flags": flags,
    }


def _member_of(kind, row) -> dict:
    if kind == "column_schedule":
        return _size_member(row, width_key="WIDTH", depth_key="DEPTH")
    if kind in ("beam_schedule", "floor_schedule", "slab_schedule"):
        if "WXD" in row:
            return _size_member(row, width_key="WXD", depth_key="WXD")
        return _size_member(row, width_key="THICKNESS", depth_key="THICKNESS")
    if kind == "foundation_schedule":
        return _size_member(row, width_key="WIDTH", depth_key="DEPTH")
    return {}


def _size_member(row, width_key, depth_key) -> dict:
    member: dict = {}
    width_raw = row.get(width_key, "")
    if width_key == "WXD" and width_raw:
        parts = width_raw.lower().split("x")
        if len(parts) == 2:
            member["size"] = width_raw
            member["width_in"] = _inches(parts[0])
            member["depth_in"] = _inches(parts[1])
            member["size_basis"] = "read_from_plan"
        return member
    if width_key == "THICKNESS":
        thickness = _first_inches(width_raw)
        if thickness is not None:
            member["thickness_in"] = thickness
            member["size_basis"] = "read_from_plan"
        return member
    width_values = _all_inches(width_raw)
    depth_values = _all_inches(row.get(depth_key, ""))
    if width_values and depth_values:
        member["width_in"] = width_values[0]
        member["depth_in"] = depth_values[0]
        member["size_basis"] = "read_from_plan"
    for src, dst in (("VERTICAL BARS", "vertical_bars"), ("STIRRUPS", "stirrups"),
                     ("REINF. TYPE", "reinf_type"), ("REINFORCEMENT", "reinforcement"),
                     ("TYPE", "foundation_type"), ("COMMENTS", "comments"), ("NOTES", "notes")):
        if row.get(src):
            member[dst] = row[src]
    return member


def _top_elevation(kind, row):
    if kind == "floor_schedule":
        for label, text in sorted(row.items()):
            values = _FT_IN_ALL.findall(text)
            if len(values) >= 2:
                return values[1]
            if len(values) == 1 and label != "THICKNESS":
                return values[0]
    for label in ("TOP ELEVATION", "TOP"):
        if row.get(label):
            return row[label].split(" ")[0]
    return None


_IN_RE = re.compile(r"(\d+(?:\.\d+)?)\s*\"")
_FT_IN_ALL = re.compile(r"-?\d+'\s*-\s*\d+(?:\s+\d+/\d+)?\"")


def _inches(text: str) -> float | None:
    values = _all_inches(text)
    return values[0] if values else None


def _first_inches(text: str) -> float | None:
    values = _all_inches(text)
    return values[0] if values else None


def _all_inches(text: str) -> list[float]:
    if not text:
        return []
    values: list[float] = []
    for token in _FT_IN_ALL.findall(text):
        mm = brain.parse_ft_in(token)
        if mm is not None:
            values.append(round(mm / 25.4, 2))
    if values:
        return values
    for match in _IN_RE.finditer(text):
        values.append(float(match.group(1)))
    return values


def _rule_refs(kind, height) -> list[dict]:
    refs = [{"shelf": "rule_library", "rule_id": f"mark_type_classification:{kind}", "brain_version": brain.BRAIN_VERSION}]
    if height["applied"] == "stated_dimension":
        refs.append({"shelf": "rule_library", "rule_id": "height_rule:stated_dimension", "brain_version": brain.BRAIN_VERSION})
        refs.append({"shelf": "project_memory", "rule_id": "level_table_navd", "brain_version": brain.BRAIN_VERSION})
    elif height["applied"] == "needs_input":
        refs.append({"shelf": "rule_library", "rule_id": "height_rule:needs_input", "brain_version": brain.BRAIN_VERSION})
    return refs


def _flag(flag_type, severity, message) -> dict:
    flag_id = uuid.uuid5(uuid.NAMESPACE_URL, f"{flag_type}:{message}")
    return {"flag_id": str(flag_id), "type": flag_type, "severity": severity, "message": message, "status": "open"}


def _element_id(pdf_bytes: bytes, mark: str, sheet: str) -> str:
    digest = hashlib.sha256(pdf_bytes).hexdigest()[:12]
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"skp-review/{digest}/{sheet}/{mark}"))
