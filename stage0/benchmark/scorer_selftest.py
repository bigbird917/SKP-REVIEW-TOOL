"""Scorer self-test: locks the verdict semantics of benchmark_contract.md using
the CS-5 specimen from golden_key.json. Exit code 0 = scorer conforms."""

import copy
import json
import pathlib
import sys

TOL_HEIGHT_MM = 25.0


def score(expected, actual):
    height = expected["height"]
    actual_height = actual.get("height", {})
    for prop in ("resolved_mm", "applied", "elevation_basis"):
        if prop not in actual_height:
            return "wrong"
    if abs(actual_height["resolved_mm"] - height["resolved_mm"]) > TOL_HEIGHT_MM:
        return "wrong"
    if actual_height["applied"] != height["applied"]:
        return "wrong"
    if actual_height["elevation_basis"] != height["elevation_basis"]:
        return "wrong"
    if height.get("level_table_match_required") and "level_table_match" not in actual_height:
        return "guessed"
    if set(actual.get("flags", [])) != set(expected.get("flags_expected", [])):
        return "guessed"
    return "correct"


def main():
    key_path = pathlib.Path(__file__).parent / "golden_key.json"
    key = json.loads(key_path.read_text(encoding="utf-8"))
    specimen = key["specimens"][0]
    assert specimen["specimen_id"] == "CS-5"
    expected = specimen["expected"]

    resolved_mm = expected["height"]["resolved_mm"]

    cases = [
        (
            "dimensionally exact with mandatory provenance stamps scores correct",
            {
                "height": {
                    "resolved_mm": resolved_mm,
                    "applied": "stated_dimension",
                    "elevation_basis": "top_of_concrete",
                    "level_table_match": "none",
                },
                "flags": [],
            },
            "correct",
        ),
        (
            "same slab built without level_table_match provenance scores guessed, not correct",
            {
                "height": {
                    "resolved_mm": resolved_mm,
                    "applied": "stated_dimension",
                    "elevation_basis": "top_of_concrete",
                },
                "flags": [],
            },
            "guessed",
        ),
        (
            "elevation 150 mm off scores wrong, never close enough",
            {
                "height": {
                    "resolved_mm": resolved_mm + 150.0,
                    "applied": "stated_dimension",
                    "elevation_basis": "top_of_concrete",
                    "level_table_match": "none",
                },
                "flags": [],
            },
            "wrong",
        ),
        (
            "height taken from brain_default instead of the schedule scores wrong",
            {
                "height": {
                    "resolved_mm": resolved_mm,
                    "applied": "brain_default",
                    "elevation_basis": "top_of_concrete",
                    "level_table_match": "none",
                },
                "flags": ["height_from_default"],
            },
            "wrong",
        ),
    ]

    failures = []

    flag_expected = copy.deepcopy(expected)
    flag_expected["flags_expected"] = ["simplification_opening_uncut"]
    unraised = {
        "height": {
            "resolved_mm": resolved_mm,
            "applied": "stated_dimension",
            "elevation_basis": "top_of_concrete",
            "level_table_match": "none",
        },
        "flags": [],
    }
    got = score(flag_expected, unraised)
    status = "PASS" if got == "guessed" else "FAIL"
    print(f"{status}  unraised expected flag scores guessed: want=guessed got={got}")
    if got != "guessed":
        failures.append("unraised expected flag scores guessed")

    for name, actual, want in cases:
        got = score(expected, actual)
        status = "PASS" if got == want else "FAIL"
        print(f"{status}  {name}: want={want} got={got}")
        if got != want:
            failures.append(name)

    if failures:
        print(f"\n{len(failures)} scorer case(s) failed", file=sys.stderr)
        return 1
    print("\nscorer conforms to benchmark_contract.md verdict semantics")
    return 0


if __name__ == "__main__":
    sys.exit(main())
