"""Offline readiness checks for delay-model training.

This module deliberately does not train a model. Phase 0 established that the
repository has no permitted, validated actual-running labels, and the project
rules forbid training a real delay model without them. The function below
validates a candidate record set and reports exactly what is missing.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Iterable, Mapping

REQUIRED_FIELDS = (
    "data_type",
    "service_id",
    "service_date",
    "station_id",
    "scheduled_arrival",
    "actual_arrival",
)

OBSERVED_DATA_TYPES = {"observed", "actual"}


class InsufficientDataError(ValueError):
    """Raised when a record set cannot support supervised delay modelling."""


def _parse_timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(str(value).strip())
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include an explicit UTC offset")
    return parsed


def assess_training_readiness(records: Iterable[Mapping]) -> dict:
    """Return a structured readiness report without training anything."""
    records = list(records)
    blockers: list[str] = []
    invalid_rows: list[dict] = []
    valid: list[dict] = []
    labels: list[float] = []
    data_types: Counter = Counter()

    if not records:
        blockers.append("No candidate records were supplied.")
        return _report(records, valid, labels, data_types, blockers, invalid_rows)

    for index, record in enumerate(records):
        row_number = index + 1
        missing = [field for field in REQUIRED_FIELDS if record.get(field) in (None, "")]
        if missing:
            invalid_rows.append({"row": row_number, "reason": f"missing fields: {', '.join(missing)}"})
            continue

        data_type = str(record["data_type"]).strip().lower()
        data_types[data_type] += 1
        if data_type not in OBSERVED_DATA_TYPES:
            invalid_rows.append(
                {
                    "row": row_number,
                    "reason": (
                        f"data_type '{data_type}' is not a verified actual observation; "
                        "scheduled, predicted, and synthetic rows cannot be training labels"
                    ),
                }
            )
            continue

        try:
            scheduled = _parse_timestamp(record["scheduled_arrival"])
            actual = _parse_timestamp(record["actual_arrival"])
        except (TypeError, ValueError) as error:
            invalid_rows.append({"row": row_number, "reason": f"invalid timestamp: {error}"})
            continue

        delay_minutes = round((actual - scheduled).total_seconds() / 60, 1)
        if abs(delay_minutes) > 12 * 60:
            invalid_rows.append(
                {"row": row_number, "reason": f"implausible delay of {delay_minutes} minutes"}
            )
            continue

        valid.append(
            {
                "service_id": record["service_id"],
                "service_date": str(record["service_date"]),
                "station_id": record["station_id"],
                "delay_minutes": delay_minutes,
            }
        )
        labels.append(delay_minutes)

    if not valid:
        blockers.append(
            "No rows carry verified actual-running labels; scheduled and synthetic rows are rejected."
        )

    return _report(records, valid, labels, data_types, blockers, invalid_rows)


def _report(
    records: list[Mapping],
    valid: list[dict],
    labels: list[float],
    data_types: Counter,
    blockers: list[str],
    invalid_rows: list[dict],
) -> dict:
    dates = sorted({row["service_date"] for row in valid})
    report = {
        "readyForTraining": not blockers,
        "blockers": blockers,
        "counts": {
            "inputRows": len(records),
            "validObservedRows": len(valid),
            "invalidRows": len(invalid_rows),
            "services": len({row["service_id"] for row in valid}),
            "stations": len({row["station_id"] for row in valid}),
        },
        "declaredDataTypes": dict(data_types),
        "dateRange": {
            "from": dates[0] if dates else None,
            "to": dates[-1] if dates else None,
        },
        "labelSummary": {
            "meanDelayMinutes": round(sum(labels) / len(labels), 2) if labels else None,
            "minDelayMinutes": min(labels) if labels else None,
            "maxDelayMinutes": max(labels) if labels else None,
            "sampleCount": len(labels),
        },
        "invalidRowSample": invalid_rows[:20],
        "note": (
            "Readiness only. No model was trained; target definition, leakage checks, "
            "chronological splits, and baseline comparison must be implemented as a separate "
            "reviewed task once valid labels exist."
        ),
    }
    return report


def load_records(path: Path) -> list[Mapping]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, dict) and "records" in payload:
        payload = payload["records"]
    if not isinstance(payload, list):
        raise ValueError("input must be a JSON array of records or an object with a 'records' array")
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check whether delay-model training is possible.")
    parser.add_argument("--input", type=Path, required=True, help="JSON file of observed event records.")
    args = parser.parse_args(argv)

    try:
        records = load_records(args.input)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2

    report = assess_training_readiness(records)
    print(json.dumps(report, indent=2))
    return 0 if report["readyForTraining"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
