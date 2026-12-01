"""Scorer self-test: locks the verdict semantics of benchmark_contract.md by
running engine.score.score_specimen against synthetic IR outputs of the CS-5
specimen. Exit code 0 = scorer conforms."""

import copy
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from engine.score import score_specimen


def ir_with(height, flags=(), thickness_in=5):
    return {
        "elements": [
            {
                "mark": "CS-5",
                "type": "slab",
                "member": {"thickness_in": thickness_in},
                "height": height,
                "flags": [{"type": f, "severity": "info"} for f in flags],
            }
        ]
    }


def main():
    key = json.loads((pathlib.Path(__file__).parent / "golden_key.json").read_text(encoding="utf-8"))
    specimen = key["specimens"][0]
    expected = specimen["expected"]
    resolved = expected["height"]["resolved_mm"]

    full_height = {
        "resolved_mm": resolved,
        "applied": "stated_dimension",
        "elevation_basis": "top_of_concrete",
        "level_table_match": "none",
    }

    cases = [
        (
            "dimensionally exact with mandatory provenance stamps scores correct",
            ir_with(full_height),
            "correct",
        ),
        (
            "same slab built without level_table_match provenance scores guessed, not correct",
            ir_with({k: v for k, v in full_height.items() if k != "level_table_match"}),
            "guessed",
        ),
        (
            "elevation 150 mm off scores wrong, never close enough",
            ir_with({**full_height, "resolved_mm": resolved + 150.0}),
            "wrong",
        ),
        (
            "height taken from brain_default instead of the schedule scores wrong",
            ir_with({**full_height, "applied": "brain_default"}, flags=["height_from_default"]),
            "wrong",
        ),
        (
            "missing scored property scores wrong",
            ir_with({**full_height, "resolved_mm": None}),
            "wrong",
        ),
        (
            "unraised expected flag scores guessed",
            None,
            "guessed",
        ),
    ]

    flag_specimen = copy.deepcopy(specimen)
    flag_specimen["expected"]["flags_expected"] = ["simplification_opening_uncut"]

    failures = []

    def check(name, got, want):
        status = "PASS" if got == want else "FAIL"
        print(f"{status}  {name}: want={want} got={got}")
        if got != want:
            failures.append(name)

    for name, ir, want in cases:
        if ir is None:
            continue
        check(name, score_specimen(specimen, ir)["verdict"], want)

    check(
        "unraised expected flag scores guessed",
        score_specimen(flag_specimen, ir_with(full_height))["verdict"],
        "guessed",
    )

    if failures:
        print(f"\n{len(failures)} scorer case(s) failed", file=sys.stderr)
        return 1
    print("\nscorer conforms to benchmark_contract.md verdict semantics")
    return 0


if __name__ == "__main__":
    sys.exit(main())
