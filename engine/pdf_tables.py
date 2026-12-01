"""Table reconstruction from vector PDF word positions."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

SCHEDULE_ANCHORS = {
    "column_schedule": ("STRUCTURAL", "COLUMN", "SCHEDULE"),
    "slab_schedule": ("STRUCTURAL", "SLAB", "SCHEDULE"),
    "foundation_schedule": ("STRUCTURAL", "FOUNDATION", "SCHEDULE"),
    "beam_schedule": ("STRUCTURAL", "BEAM", "SCHEDULE"),
    "floor_schedule": ("CONCRETE", "FLOOR", "SCHEDULE"),
}

HEADER_TOKENS = {
    "TAG", "THICKNESS", "REINFORCEMENT", "COMMENTS", "TYPE", "WIDTH", "DEPTH",
    "VERTICAL", "BARS", "STIRRUPS", "SIZE", "TOP", "MIDDLE", "BOTTOM",
    "REINF.", "NOTES", "W", "D", "ELEVATION", "WXD",
}

TITLE_BLOCK_X = 2310.0
ROW_TOLERANCE_PT = 5.0
HEADER_MAX_HEIGHT_PT = 48.0
HEADER_BAND_PT = 16.0
BODY_MAX_HEIGHT_PT = 350.0
HEADER_X_GAP_PT = 8.0
CONTINUE_MERGE_PT = 14.0
ROW_GAP_STOP_PT = 60.0

TAG_RE = re.compile(r"^(?:C|CB|TB|CS|CF|F)\d{2,4}[A-Z]?$")
CS_TAG_RE = re.compile(r"^CS-\d$")

MARKER_WORDS = {"PROJECT", "OWNER", "ADD:", "EMAIL:", "PH:", "ARCHITECT", "NOTES:", "ENGINEER:"}


@dataclass
class Column:
    x0: float
    x1: float
    label: str

    @property
    def center(self) -> float:
        return (self.x0 + self.x1) / 2.0


@dataclass
class Table:
    kind: str
    page: int
    columns: list[Column]
    rows: list[dict] = field(default_factory=list)


def find_tables(page, page_number: int) -> list[Table]:
    words = [w for w in page.get_text("words") if w[0] < TITLE_BLOCK_X]
    anchors: dict[str, tuple[float, float]] = {}
    for kind, anchor in SCHEDULE_ANCHORS.items():
        found = _find_anchor(words, anchor)
        if found is not None:
            anchors[kind] = found

    tables: list[Table] = []
    for kind, (y_title, x_title) in anchors.items():
        header = _find_header(words, y_title, x_title)
        if header is None:
            continue
        columns, y_header = header
        next_title_y = min(
            (y for k, (y, _) in anchors.items() if k != kind and y > y_title),
            default=y_title + BODY_MAX_HEIGHT_PT,
        )
        body_rows = _extract_rows(words, columns, y_header, next_title_y - 10.0)
        tables.append(Table(kind=kind, page=page_number, columns=columns, rows=body_rows))
    return tables


def _find_anchor(words, anchor):
    by_line: dict[float, list] = {}
    for w in words:
        by_line.setdefault(round(w[1] / 3.0), []).append(w)
    for _, line_words in sorted(by_line.items()):
        line_words.sort(key=lambda w: w[0])
        joined = " ".join(w[4] for w in line_words)
        if " ".join(anchor) in joined:
            for i in range(len(line_words) - len(anchor) + 1):
                if tuple(w[4] for w in line_words[i:i + len(anchor)]) == anchor:
                    return line_words[i][1], line_words[i][0]
    return None


def _find_header(words, y_title, x_title):
    candidates = [
        w for w in words
        if y_title < w[1] <= y_title + HEADER_MAX_HEIGHT_PT
        and x_title - 320 <= w[0] <= TITLE_BLOCK_X
        and w[4] in HEADER_TOKENS
    ]
    if not candidates:
        return None

    tag_words = [w for w in candidates if w[4] == "TAG"]
    if tag_words:
        y_band = tag_words[0][1]
    else:
        y_band = max(candidates, key=lambda w: w[1])[1]
    candidates = [w for w in candidates if abs(w[1] - y_band) <= HEADER_BAND_PT]
    if not candidates:
        return None

    lines: list[list] = []
    for w in sorted(candidates, key=lambda w: w[1]):
        if lines and w[1] - lines[-1][-1][1] <= 5.0:
            lines[-1].append(w)
        else:
            lines.append([w])

    protos: list[tuple[float, float, list[str]]] = []
    for line in lines:
        groups: list[list] = []
        for w in sorted(line, key=lambda w: w[0]):
            if groups and w[0] - groups[-1][-1][2] <= HEADER_X_GAP_PT:
                groups[-1].append(w)
            else:
                groups.append([w])
        for g in groups:
            protos.append((min(w[0] for w in g), max(w[2] for w in g), [w[4] for w in g]))

    merged: list[list] = []
    for x0, x1, labels in sorted(protos, key=lambda p: p[0]):
        if merged and x0 <= merged[-1][1] + HEADER_X_GAP_PT:
            merged[-1][1] = max(merged[-1][1], x1)
            merged[-1][2].extend(labels)
        else:
            merged.append([x0, x1, list(labels)])

    columns = [Column(x0=m[0], x1=m[1], label=" ".join(m[2])) for m in merged]
    y_header = max(w[1] for w in candidates)
    return columns, y_header


def _extract_rows(words, columns, y_header, y_end):
    body = [
        w for w in words
        if y_header + 2 < w[1] <= min(y_header + BODY_MAX_HEIGHT_PT, y_end)
        and columns[0].x0 - 120 <= w[0] <= TITLE_BLOCK_X
    ]
    rows: dict[float, list] = {}
    for w in sorted(body, key=lambda w: (w[1], w[0])):
        rows.setdefault(round(w[1] / ROW_TOLERANCE_PT), []).append(w)

    ordered = []
    for k in sorted(rows, key=lambda k: min(w[1] for w in rows[k])):
        line = rows[k]
        y = min(w[1] for w in line)
        if line[0][4] in MARKER_WORDS:
            break
        ordered.append((y, _assign_cells(line, columns)))

    tagged: list[tuple[float, dict]] = []
    for y, cells in ordered:
        if _find_mark(cells):
            if tagged and y - tagged[-1][0] > ROW_GAP_STOP_PT:
                break
            tagged.append((y, cells))
        elif tagged:
            merged = False
            for i in range(len(tagged) - 1, -1, -1):
                if 0 <= y - tagged[i][0] <= CONTINUE_MERGE_PT:
                    for col, text in cells.items():
                        tagged[i][1][col] = (tagged[i][1].get(col, "") + " " + text).strip()
                    merged = True
                    break
            if not merged and 0 <= tagged[-1][0] - y <= CONTINUE_MERGE_PT:
                for col, text in cells.items():
                    tagged[-1][1][col] = (text + " " + tagged[-1][1].get(col, "")).strip()
    return [cells for _, cells in tagged]


def _assign_cells(line, columns):
    cells: dict[int, str] = {}
    for w in sorted(line, key=lambda w: w[0]):
        center = (w[0] + w[2]) / 2.0
        idx = min(range(len(columns)), key=lambda i: abs(columns[i].center - center))
        cells[idx] = (cells.get(idx, "") + " " + w[4]).strip()
    return {columns[i].label: text for i, text in cells.items()}


def _find_mark(cells):
    for label in sorted(cells, key=lambda l: l):
        first = cells[label].split(" ")[0]
        if TAG_RE.match(first) or CS_TAG_RE.match(first):
            return first
    return None
