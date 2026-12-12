"""CLI: validate a scheduled timetable CSV and build a versioned release.

Usage:
    python -m pipeline.build_release \
        --input data/synthetic/western-line-timetable.csv \
        --metadata data/synthetic/metadata.json \
        --output data/processed/timetable_release.json
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

from .release import build_release, default_generated_at, write_release
from .validate import validate_timetable

REQUIRED_METADATA_FIELDS = (
    "sourceId",
    "publisher",
    "provenance",
    "licence",
    "actualOrScheduled",
    "geographicCoverage",
    "timeRange",
    "granularity",
)


def _load_csv(path: Path) -> tuple[list[dict], list[str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        header = reader.fieldnames or []
        return list(reader), header


def _load_metadata(path: Path) -> dict:
    metadata = json.loads(path.read_text(encoding="utf-8"))
    missing = [field for field in REQUIRED_METADATA_FIELDS if not metadata.get(field)]
    if missing:
        raise ValueError(f"metadata file is missing required field(s): {', '.join(missing)}")
    unexpected = [field for field in metadata if field not in {*REQUIRED_METADATA_FIELDS, "sourceUrl", "retrievedOn", "commercialUse", "knownLimitations"}]
    if unexpected:
        raise ValueError(f"metadata file has unexpected field(s): {', '.join(unexpected)}")
    return metadata


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a timetable CSV and build the YATRIQ data release.")
    parser.add_argument("--input", type=Path, default=Path("data/synthetic/western-line-timetable.csv"))
    parser.add_argument("--metadata", type=Path, default=Path("data/synthetic/metadata.json"))
    parser.add_argument("--output", type=Path, default=Path("data/processed/timetable_release.json"))
    parser.add_argument("--report", type=Path, default=Path("data/processed/data_quality_report.json"))
    parser.add_argument("--release-id", default=None)
    parser.add_argument(
        "--generated-at",
        default=None,
        help="ISO 8601 timestamp for reproducible builds; defaults to now.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero when validation produces warnings.",
    )
    args = parser.parse_args(argv)

    if not args.input.exists():
        print(f"ERROR: timetable file not found: {args.input}", file=sys.stderr)
        return 2

    try:
        metadata = _load_metadata(args.metadata)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2

    rows, header = _load_csv(args.input)
    validation = validate_timetable(rows, header=header)

    for issue in validation.errors:
        location = f" (row {issue.row})" if issue.row else ""
        print(f"ERROR [{issue.code}]{location}: {issue.message}", file=sys.stderr)
    for issue in validation.warnings:
        location = f" (row {issue.row})" if issue.row else ""
        print(f"WARNING [{issue.code}]{location}: {issue.message}", file=sys.stderr)

    if not validation.ok:
        print(
            f"Validation failed with {len(validation.errors)} error(s); no release was written.",
            file=sys.stderr,
        )
        return 1

    if args.strict and validation.warnings:
        print("Strict mode: warnings are treated as failures; no release was written.", file=sys.stderr)
        return 1

    generated_at = (
        datetime.fromisoformat(args.generated_at) if args.generated_at else default_generated_at()
    )
    first_date = validation.records[0]["service_date"].isoformat()
    release_id = args.release_id or f"{metadata['sourceId']}-{first_date}"

    release = build_release(
        validation=validation,
        source_metadata=metadata,
        release_id=release_id,
        generated_at=generated_at,
    )
    write_release(release, args.output, args.report)

    summary = {
        "releaseId": release_id,
        "output": str(args.output),
        "report": str(args.report),
        "dataType": release["dataType"],
        "isSynthetic": release["isSynthetic"],
        "status": release["quality"]["status"],
        "counts": release["quality"]["counts"],
        "warnings": len(validation.warnings),
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
