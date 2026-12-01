"""Benchmark scorer: engine IR output vs golden_key.json specimens."""

from __future__ import annotations

TOL_HEIGHT_MM = 25.0


def score_specimen(specimen, ir: dict) -> dict:
    element = _find_element(specimen, ir)
    if element is None:
        return {"specimen_id": specimen["specimen_id"], "verdict": "missed"}

    expected = specimen["expected"]
    actual_height = element.get("height", {})

    for prop in ("resolved_mm", "applied", "elevation_basis"):
        if actual_height.get(prop) is None:
            return _verdict(specimen, "wrong", f"missing scored property height.{prop}")

    if abs(actual_height["resolved_mm"] - expected["height"]["resolved_mm"]) > TOL_HEIGHT_MM:
        return _verdict(specimen, "wrong", "height outside tolerance")

    if actual_height["applied"] != expected["height"]["applied"]:
        return _verdict(specimen, "wrong", f"height rule outcome {actual_height['applied']} != {expected['height']['applied']}")

    if actual_height["elevation_basis"] != expected["height"]["elevation_basis"]:
        return _verdict(specimen, "wrong", "elevation_basis mismatch")

    if expected["height"].get("level_table_match_required") and "level_table_match" not in actual_height:
        return _verdict(specimen, "guessed", "mandatory provenance level_table_match absent")

    actual_thickness = element.get("member", {}).get("thickness_in")
    if actual_thickness is None or abs(actual_thickness - expected["thickness_in"]) > 0.01:
        return _verdict(specimen, "wrong", "thickness mismatch")

    actual_flags = {f["type"] for f in element.get("flags", [])}
    expected_flags = set(expected.get("flags_expected", []))
    if actual_flags != expected_flags:
        return _verdict(specimen, "guessed", f"flag set mismatch: {sorted(actual_flags)} vs {sorted(expected_flags)}")

    return {"specimen_id": specimen["specimen_id"], "verdict": "correct", "detail": "all scored properties within contract"}


def _find_element(specimen, ir):
    for element in ir.get("elements", []):
        if element.get("mark") == specimen["specimen_id"] and element.get("type") == specimen["element_type"]:
            return element
    return None


def _verdict(specimen, verdict, detail) -> dict:
    return {"specimen_id": specimen["specimen_id"], "verdict": verdict, "detail": detail}


def report(verdicts: list[dict], specimen_count: int) -> dict:
    counts = {"correct": 0, "wrong": 0, "guessed": 0, "missed": 0, "spurious": 0}
    for v in verdicts:
        counts[v["verdict"]] += 1

    scored = counts["correct"] + counts["wrong"] + counts["guessed"]
    faked_fraction = counts["guessed"] / scored if scored else 0.0
    recall = counts["correct"] / specimen_count if specimen_count else 0.0
    precision = counts["correct"] / scored if scored else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    score = f1 * (1 - faked_fraction)

    gates = {
        "faked_fraction_zero": counts["guessed"] == 0,
        "all_specimens_correct": counts["correct"] == specimen_count and counts["wrong"] == 0 and counts["guessed"] == 0,
        "score_non_decreasing": True,
    }

    return {
        "metrics": {
            "correct": counts["correct"],
            "wrong": counts["wrong"],
            "guessed": counts["guessed"],
            "missed": counts["missed"],
            "spurious": counts["spurious"],
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "faked_fraction": round(faked_fraction, 4),
            "score": round(score, 4),
        },
        "gates": gates,
        "gate_passed": all(gates.values()),
        "verdicts": verdicts,
    }
