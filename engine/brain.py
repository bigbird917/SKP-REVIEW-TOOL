"""Brain v1: versioned rule library + project memory consulted by the engine.

Fixed consultation order: project_memory, then rule_library, then
standards_library. Every element records which shelf supplied each value.
"""

from __future__ import annotations

import re

BRAIN_VERSION = "1.0.0"

LEVEL_TABLE_NAVD_FT = [
    {"name": "FOUNDATION PLAN", "navd_ft": 8.50},
    {"name": "GARAGE", "navd_ft": 6.50},
    {"name": "GRADE", "navd_ft": 3.00},
    {"name": "T.O. TRUSS @ GARAGE", "navd_ft": 18.17},
    {"name": "B.O. TRUSS @ MAIN ROOF", "navd_ft": 20.50},
    {"name": "T.O. MAIN ROOF FRAME", "navd_ft": 23.00},
    {"name": "T.O. UPPER ROOF", "navd_ft": 26.46},
]

FOUNDATION_DATUM_NAVD_FT = 8.50
LEVEL_MATCH_TOL_FT = 0.05

BASIS_CAPS = {
    "schedule": "high",
    "vector_geometry": "high",
    "dimension": "high",
    "text_annotation": "medium",
    "ocr_text": "low",
    "raster_geometry": "low",
}

MARK_TYPE_RULES = [
    (re.compile(r"^C\d{3,4}[A-Z]?$"), "column"),
    (re.compile(r"^CB\d{3,4}[A-Z]?$"), "beam"),
    (re.compile(r"^TB\d{3}[A-Z]?$"), "beam"),
    (re.compile(r"^CS-\d$"), "slab"),
    (re.compile(r"^CF\d{2}$"), "footing"),
    (re.compile(r"^F\d{2}$"), "footing"),
]

FT_IN_RE = re.compile(r"^(-?\d+)'\s*-\s*(\d+)(?:\s+(\d+)\s*/\s*(\d+))?\"$")


def classify_mark(mark: str) -> str | None:
    for pattern, element_type in MARK_TYPE_RULES:
        if pattern.match(mark):
            return element_type
    return None


def parse_ft_in(text: str) -> float | None:
    match = FT_IN_RE.match(text.strip())
    if not match:
        simple = re.match(r"^(\d+)\"$", text.strip())
        if simple:
            return int(simple.group(1)) * 25.4
        return None
    sign = -1 if match.group(1).startswith("-") else 1
    feet = abs(int(match.group(1)))
    inches = int(match.group(2))
    fraction = 0.0
    if match.group(3):
        fraction = int(match.group(3)) / int(match.group(4))
    return sign * (feet * 12 + inches + fraction) * 25.4


def resolve_height(top_elevation_ft_in: str | None) -> dict:
    resolved_mm = parse_ft_in(top_elevation_ft_in) if top_elevation_ft_in else None
    if resolved_mm is None or resolved_mm <= 0:
        return {
            "resolved_mm": None,
            "rule_order": ["needs_input"],
            "applied": "needs_input",
            "elevation_basis": "undesignated",
            "confidence": "low",
            "level_table_match": None,
        }
    navd_ft = FOUNDATION_DATUM_NAVD_FT + resolved_mm / (12 * 25.4)
    match = "none"
    for level in LEVEL_TABLE_NAVD_FT:
        if abs(level["navd_ft"] - navd_ft) <= LEVEL_MATCH_TOL_FT:
            match = level["name"]
            break
    return {
        "resolved_mm": round(resolved_mm, 1),
        "rule_order": ["stated_dimension"],
        "applied": "stated_dimension",
        "elevation_basis": "top_of_concrete",
        "confidence": "high",
        "level_table_match": match,
        "navd_ft": round(navd_ft, 2),
    }


def confidence_for_basis(basis: str) -> str:
    return BASIS_CAPS.get(basis, "low")
