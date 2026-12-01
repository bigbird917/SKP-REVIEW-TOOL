"""End-to-end benchmark run: PDF -> Interpretation Engine -> IR -> scored report.

Usage: python3 -m engine.run_benchmark <pdf-path> [--write-runs]

Determinism contract: same inputs produce byte-identical IR and report. The
run is executed twice and both output hashes must match or the run fails.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

import pymupdf

from . import brain, interpret, pdf_tables, score

GOLDEN_KEY = pathlib.Path(__file__).resolve().parent.parent / "stage0" / "benchmark" / "golden_key.json"
RUNS_DIR = pathlib.Path(__file__).resolve().parent.parent / "stage0" / "benchmark" / "runs"


def run(pdf_path: pathlib.Path) -> tuple[dict, dict]:
    pdf_bytes = pdf_path.read_bytes()
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")

    tables: list[pdf_tables.Table] = []
    for page_number, page in enumerate(doc, start=1):
        tables.extend(pdf_tables.find_tables(page, page_number))

    ir = interpret.build_ir(pdf_bytes, tables)
    report = _report_for(pdf_bytes, ir)
    return ir, report


def _report_for(pdf_bytes: bytes, ir: dict) -> dict:
    key = json.loads(GOLDEN_KEY.read_text(encoding="utf-8"))
    verdicts = [score.score_specimen(s, ir) for s in key["specimens"]]
    report = score.report(verdicts, len(key["specimens"]))
    report["run"] = {
        "source_file": "stage0/benchmark/source/251120-STRUCT-R26-261029.pdf",
        "source_sha256": hashlib.sha256(pdf_bytes).hexdigest(),
        "ir_version": ir["ir_version"],
        "engine_version": ir["engine_version"],
        "brain_version": ir["brain_version"],
        "element_count": len(ir["elements"]),
        "golden_key_version": key["golden_key_version"],
    }
    return report


def _canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=pathlib.Path)
    parser.add_argument("--write-runs", action="store_true")
    args = parser.parse_args(argv)

    ir, report = run(args.pdf)

    ir_hash = hashlib.sha256(_canonical(ir).encode()).hexdigest()
    report_hash = hashlib.sha256(_canonical(report).encode()).hexdigest()

    ir2, report2 = run(args.pdf)
    if _canonical(ir) != _canonical(ir2) or _canonical(report) != _canonical(report2):
        print("DETERMINISM FAILURE: two runs produced different output", file=sys.stderr)
        return 2

    if args.write_runs:
        out = RUNS_DIR / "latest"
        out.mkdir(parents=True, exist_ok=True)
        (out / "ir.json").write_text(json.dumps(ir, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (out / "report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (out / "hashes.txt").write_text(f"ir_sha256={ir_hash}\nreport_sha256={report_hash}\n", encoding="utf-8")

    print(f"elements emitted: {report['run']['element_count']}")
    for verdict in report["verdicts"]:
        line = f"  {verdict['specimen_id']}: {verdict['verdict'].upper()}"
        if "detail" in verdict:
            line += f" — {verdict['detail']}"
        print(line)
    metrics = report["metrics"]
    print(
        f"metrics: correct={metrics['correct']} wrong={metrics['wrong']} guessed={metrics['guessed']} "
        f"missed={metrics['missed']} f1={metrics['f1']} faked_fraction={metrics['faked_fraction']} score={metrics['score']}"
    )
    print(f"determinism: OK (ir_sha256={ir_hash[:16]}…, report_sha256={report_hash[:16]}…)")
    print(f"gate: {'PASS' if report['gate_passed'] else 'FAIL'}")
    return 0 if report["gate_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
