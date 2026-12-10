"""CLI: validate field observations and optionally match them to a timetable.

Usage:
    python -m pipeline.ingest_observations \
        --input data/observations/western-line-observations.csv \
        --timetable data/processed/timetable_release.json \
        --report data/observations/observations_quality_report.json \
        --output data/observations/labelled_observations.json

Without ``--timetable`` only the observation file is validated. A synthetic
timetable is rejected for matching; it cannot supply training labels.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

from .observations import match_observations, validate_observations
from .schema import IST, format_date, format_datetime

DEFAULT_OUTPUT = Path("data/observations/labelled_observations.json")
DEFAULT_REPORT = Path("data/observations/observations_quality_report.json")


def _load_csv(path: Path) -> tuple[list[dict], list[str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        header = reader.fieldnames or []
        return list(reader), header


def _serialise(records: list[dict]) -> list[dict]:
    payload = []
    for record in records:
        payload.append(
            {
                "data_type": record["data_type"],
                "service_id": record.get("service_id", ""),
                "service_date": format_date(record["service_date"]),
                "direction": record["direction"],
                "station_id": record["station_id"],
                "station_name": record["station_name"],
                "station_sequence": record.get("station_sequence"),
                "scheduled_arrival": format_datetime(record["scheduled_arrival"]),
                "scheduled_departure": format_datetime(record["scheduled_departure"]),
                "actual_arrival": format_datetime(record["actual_arrival"]),
                "actual_departure": format_datetime(record["actual_departure"]),
                "arrival_delay_minutes": record["arrival_delay_minutes"],
                "departure_delay_minutes": record["departure_delay_minutes"],
                "run_status": record["run_status"],
                "source_id": record["source_id"],
                "observed_by": record["observed_by"],
                "notes": record["notes"],
            }
        )
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate field observations of actual train running times."
    )
    parser.add_argument("--input", type=Path, required=True, help="CSV of field observations.")
    parser.add_argument(
        "--timetable",
        type=Path,
        default=None,
        help="Verified (non-synthetic) timetable release used to resolve service_id.",
    )
    parser.add_argument("--tolerance", type=int, default=3, help="Match tolerance in minutes.")
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero when validation produces warnings.",
    )
    args = parser.parse_args(argv)

    if not args.input.exists():
        print(f"ERROR: observation file not found: {args.input}", file=sys.stderr)
        return 2
    if args.tolerance < 0:
        print("ERROR: --tolerance must be zero or positive.", file=sys.stderr)
        return 2

    rows, header = _load_csv(args.input)
    validation = validate_observations(rows, header=header)

    for issue in validation.errors:
        location = f" (row {issue.row})" if issue.row else ""
        print(f"ERROR [{issue.code}]{location}: {issue.message}", file=sys.stderr)
    for issue in validation.warnings:
        location = f" (row {issue.row})" if issue.row else ""
        print(f"WARNING [{issue.code}]{location}: {issue.message}", file=sys.stderr)

    if not validation.ok:
        print(
            f"Validation failed with {len(validation.errors)} error(s); no output was written.",
            file=sys.stderr,
        )
        return 1

    if args.strict and validation.warnings:
        print("Strict mode: warnings are treated as failures; no output was written.", file=sys.stderr)
        return 1

    matching = None
    matched_records: list[dict] = []
    if args.timetable is not None:
        if not args.timetable.exists():
            print(f"ERROR: timetable release not found: {args.timetable}", file=sys.stderr)
            return 2
        try:
            release = json.loads(args.timetable.read_text(encoding="utf-8"))
            matching = match_observations(validation.records, release, tolerance_minutes=args.tolerance)
        except (OSError, ValueError, json.JSONDecodeError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        matched_records = matching["matched"]

    report = validation.to_report(matching=matching)
    report["generatedAt"] = datetime.now(tz=IST).isoformat()
    report["inputFile"] = str(args.input)
    report["timetableMatched"] = matching is not None

    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    if matched_records:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(
                {
                    "schemaVersion": "1.0.0",
                    "dataType": "observed",
                    "isSynthetic": False,
                    "generatedAt": report["generatedAt"],
                    "matching": matching["summary"],
                    "records": _serialise(matched_records),
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    summary = {
        "status": report["status"],
        "report": str(args.report),
        "output": str(args.output) if matched_records else None,
        "counts": report["counts"],
        "arrivalDelayMinutes": report["delayMinutes"]["arrival"],
        "matching": matching["summary"] if matching else None,
        "readyForTraining": report["training"]["readyForTraining"],
        "trainingBlockers": report["training"]["blockers"],
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
