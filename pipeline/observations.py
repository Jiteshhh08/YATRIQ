"""Validate actual-running observations collected outside the railway operator.

Observed data is kept separate from the scheduled timetable release. Nothing in
this module copies an observed time back into a schedule, and no value is
invented when an event was not recorded.

Two stages are supported:

1. ``validate_observations`` checks a CSV of field observations on its own.
2. ``match_observations`` joins validated observations to a real (non-synthetic)
   timetable release so each row gains a ``service_id`` and a scheduled time.

Only validated rows that also match a verified timetable can become training
labels. This module does not train a model.
"""

from __future__ import annotations

import math
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Iterable, Mapping, Sequence

from .schema import ALLOWED_DIRECTIONS, IST, format_date, format_datetime, parse_date, parse_datetime
from .validate import Issue

OBSERVATION_COLUMNS = (
    "data_type",
    "service_id",
    "service_date",
    "direction",
    "station_id",
    "station_name",
    "station_sequence",
    "scheduled_arrival",
    "scheduled_departure",
    "actual_arrival",
    "actual_departure",
    "arrival_reported",
    "departure_reported",
    "run_status",
    "source_id",
    "observed_by",
    "notes",
)

REQUIRED_COLUMNS = (
    "data_type",
    "service_date",
    "direction",
    "station_id",
    "station_name",
    "source_id",
    "observed_by",
)

# Only first-hand observations may become labels.
OBSERVED_DATA_TYPES = {"observed", "actual"}

# Reasons a station event may legitimately lack an actual time.
RUN_STATUSES = {
    "completed",
    "cancelled",
    "partially_cancelled",
    "diverted",
    "skipped",
    "unknown",
}

TRUE_VALUES = {"true", "1", "yes", "y", "t"}
FALSE_VALUES = {"false", "0", "no", "n", "f", ""}

DEFAULT_MATCH_TOLERANCE_MINUTES = 3
MAX_PLAUSIBLE_DELAY_MINUTES = 180
MIN_REASONABLE_DELAY_MINUTES = -2

# Project targets agreed before collection. They are reporting thresholds, not
# a claim that reaching them guarantees a usable model.
TRAINING_TARGETS = {
    "minimumLabelledEvents": 1000,
    "minimumServiceDates": 10,
    "minimumStations": 2,
}


@dataclass
class ObservationValidationResult:
    records: list[dict] = field(default_factory=list)
    errors: list[Issue] = field(default_factory=list)
    warnings: list[Issue] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    @property
    def status(self) -> str:
        if self.errors:
            return "failed"
        if self.warnings:
            return "passed_with_warnings"
        return "passed"

    def stats(self) -> dict:
        arrival_delays = [r["arrival_delay_minutes"] for r in self.records if r["arrival_delay_minutes"] is not None]
        departure_delays = [
            r["departure_delay_minutes"] for r in self.records if r["departure_delay_minutes"] is not None
        ]
        return {
            "rowCount": len(self.records),
            "serviceCount": len({(r["service_id"], r["service_date"]) for r in self.records if r["service_id"]}),
            "stationCount": len({r["station_id"] for r in self.records}),
            "dateCount": len({r["service_date"] for r in self.records}),
            "directionCounts": dict(Counter(r["direction"] for r in self.records)),
            "arrivalLabelCount": len(arrival_delays),
            "departureLabelCount": len(departure_delays),
            "trainingUsableRowCount": sum(1 for r in self.records if r["training_usable"]),
            "errorCount": len(self.errors),
            "warningCount": len(self.warnings),
        }

    def to_report(self, *, matching: dict | None = None) -> dict:
        stats = self.stats()
        report = {
            "schemaVersion": "1.0.0",
            "dataType": "observed",
            "status": self.status,
            "counts": stats,
            "delayMinutes": {
                "arrival": _delay_summary(
                    [r["arrival_delay_minutes"] for r in self.records if r["arrival_delay_minutes"] is not None]
                ),
                "departure": _delay_summary(
                    [r["departure_delay_minutes"] for r in self.records if r["departure_delay_minutes"] is not None]
                ),
            },
            "matching": matching,
            "training": readiness_summary(self.records, stats),
            "issues": [
                issue.to_dict() for issue in [*self.errors, *self.warnings]
            ],
            "limitations": [
                "Observation-only dataset; scheduled times are never used as actual times.",
                "Cancelled and skipped services are reported, not imputed.",
                "A matched timetable version is required before any row can be a training label.",
            ],
        }
        return report


def _delay_summary(values: list[float]) -> dict:
    if not values:
        return {"sampleCount": 0, "meanMinutes": None, "medianMinutes": None, "p95Minutes": None, "minMinutes": None, "maxMinutes": None}
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, math.ceil(0.95 * len(ordered)) - 1))
    return {
        "sampleCount": len(ordered),
        "meanMinutes": round(statistics.fmean(ordered), 2),
        "medianMinutes": round(statistics.median(ordered), 2),
        "p95Minutes": round(ordered[index], 2),
        "minMinutes": round(ordered[0], 2),
        "maxMinutes": round(ordered[-1], 2),
    }


def readiness_summary(records: Iterable[Mapping], stats: Mapping | None = None) -> dict:
    """Report progress against the agreed collection targets.

    This is a progress indicator for field collection. The authoritative gate
    remains ``ml-service/app/training.py``, which is run after matching.
    """
    records = list(records)
    stats = dict(stats or {})
    labelled = int(stats.get("trainingUsableRowCount") or 0)
    dates = len({str(r.get("service_date")) for r in records if r.get("training_usable")})
    stations = len({r.get("station_id") for r in records if r.get("training_usable")})

    blockers: list[str] = []
    if labelled < TRAINING_TARGETS["minimumLabelledEvents"]:
        blockers.append(
            f"{labelled} labelled events collected; target is "
            f"{TRAINING_TARGETS['minimumLabelledEvents']}."
        )
    if dates < TRAINING_TARGETS["minimumServiceDates"]:
        blockers.append(
            f"{dates} service dates collected; target is {TRAINING_TARGETS['minimumServiceDates']}."
        )
    if stations < TRAINING_TARGETS["minimumStations"]:
        blockers.append(
            f"{stations} stations collected; target is {TRAINING_TARGETS['minimumStations']}."
        )

    return {
        "readyForTraining": not blockers,
        "counts": {
            "labelledEvents": labelled,
            "serviceDates": dates,
            "stations": stations,
        },
        "targets": dict(TRAINING_TARGETS),
        "blockers": blockers,
        "note": (
            "Collection progress only. The final gate is the record-level readiness "
            "check in ml-service/app/training.py after timetable matching."
        ),
    }


def _parse_flag(value: str) -> bool | None:
    normalised = value.strip().lower()
    if normalised in TRUE_VALUES:
        return True
    if normalised in FALSE_VALUES:
        return False
    return None


def _reported_value(raw_flag: str, actual: datetime | None) -> bool:
    """Unset means "not stated"; a recorded time then counts as directly observed."""
    parsed = _parse_flag(raw_flag)
    if parsed is None:
        return actual is not None
    if raw_flag.strip() == "":
        return actual is not None
    return parsed


def validate_observations(
    rows: Iterable[Mapping[str, str]],
    header: Sequence[str] | None = None,
) -> ObservationValidationResult:
    """Validate raw observation rows and return normalised records."""
    result = ObservationValidationResult()
    rows = list(rows)

    if header is not None:
        missing = [column for column in REQUIRED_COLUMNS if column not in header]
        unexpected = [column for column in header if column not in OBSERVATION_COLUMNS]
        if missing:
            _issue(result.errors, "MISSING_COLUMN", f"Missing required column(s): {', '.join(missing)}")
        if unexpected:
            _issue(
                result.warnings,
                "UNEXPECTED_COLUMN",
                f"Ignored column(s) not in the observation schema: {', '.join(unexpected)}",
            )

    if not rows:
        _issue(result.errors, "EMPTY_INPUT", "Observation file contains no data rows.")
        return result

    for offset, raw in enumerate(rows):
        row_number = offset + 2  # header occupies line 1
        values = {
            column: "" if raw.get(column) is None else str(raw.get(column)).strip()
            for column in OBSERVATION_COLUMNS
        }
        if not any(values.values()):
            continue

        missing = [column for column in REQUIRED_COLUMNS if not values[column]]
        if missing:
            _issue(
                result.errors,
                "MISSING_REQUIRED_FIELD",
                f"Required field(s) empty: {', '.join(missing)}.",
                row_number,
            )
            continue

        if not values["service_id"]:
            _issue(
                result.warnings,
                "SERVICE_ID_UNRESOLVED",
                "service_id is empty; timetable matching must resolve it before the row can be a label.",
                row_number,
            )

        data_type = values["data_type"].lower()
        if data_type not in OBSERVED_DATA_TYPES:
            _issue(
                result.errors,
                "DATA_TYPE_NOT_OBSERVED",
                "This file accepts first-hand observations only; "
                f"row declares data_type '{data_type}'.",
                row_number,
            )
            continue

        direction = values["direction"].lower()
        if direction not in ALLOWED_DIRECTIONS:
            _issue(
                result.errors,
                "INVALID_DIRECTION",
                f"Direction '{values['direction']}' must be one of {sorted(ALLOWED_DIRECTIONS)}.",
                row_number,
            )
            continue

        try:
            service_date = parse_date(values["service_date"])
        except ValueError:
            _issue(
                result.errors,
                "INVALID_SERVICE_DATE",
                f"service_date '{values['service_date']}' is not an ISO date.",
                row_number,
            )
            continue

        sequence: int | None = None
        if values["station_sequence"]:
            try:
                sequence = int(values["station_sequence"])
                if sequence < 1:
                    raise ValueError
            except ValueError:
                _issue(
                    result.errors,
                    "INVALID_SEQUENCE",
                    f"station_sequence '{values['station_sequence']}' is not a positive integer.",
                    row_number,
                )
                continue

        run_status = values["run_status"].lower() or "unknown"
        if run_status not in RUN_STATUSES:
            _issue(
                result.warnings,
                "UNKNOWN_RUN_STATUS",
                f"run_status '{values['run_status']}' is not recognised; treated as 'unknown'.",
                row_number,
            )
            run_status = "unknown"

        timestamps: dict[str, datetime | None] = {}
        timestamp_error = False
        for column in ("scheduled_arrival", "scheduled_departure", "actual_arrival", "actual_departure"):
            if not values[column]:
                timestamps[column] = None
                continue
            try:
                timestamps[column] = parse_datetime(values[column])
            except ValueError as error:
                _issue(
                    result.errors,
                    "INVALID_TIMESTAMP",
                    f"{column} '{values[column]}' is invalid: {error}.",
                    row_number,
                )
                timestamp_error = True
        if timestamp_error:
            continue

        scheduled_arrival = timestamps["scheduled_arrival"]
        scheduled_departure = timestamps["scheduled_departure"]
        actual_arrival = timestamps["actual_arrival"]
        actual_departure = timestamps["actual_departure"]

        if scheduled_arrival is None and scheduled_departure is None:
            _issue(
                result.errors,
                "MISSING_SCHEDULED_TIME",
                "A row needs at least one scheduled arrival or departure to compare against.",
                row_number,
            )
            continue

        cancelled = run_status == "cancelled"
        event_error = False
        for kind, scheduled, actual in (
            ("arrival", scheduled_arrival, actual_arrival),
            ("departure", scheduled_departure, actual_departure),
        ):
            if scheduled is None and actual is not None:
                _issue(
                    result.errors,
                    "ACTUAL_WITHOUT_SCHEDULE",
                    f"{kind} actual time recorded without a {kind} scheduled time.",
                    row_number,
                )
                event_error = True
            if scheduled is not None and actual is None and not cancelled:
                _issue(
                    result.errors,
                    "MISSING_ACTUAL_TIME",
                    f"{kind} scheduled time recorded but no {kind} actual time; "
                    "use run_status 'cancelled' when the service did not run.",
                    row_number,
                )
                event_error = True
            if scheduled is not None and actual is not None and cancelled:
                _issue(
                    result.warnings,
                    "CANCELLED_WITH_ACTUAL",
                    f"{kind} actual time recorded for a row marked cancelled.",
                    row_number,
                )
        if event_error:
            continue

        arrival_delay = None
        if scheduled_arrival is not None and actual_arrival is not None:
            arrival_delay = round((actual_arrival - scheduled_arrival).total_seconds() / 60, 1)
        departure_delay = None
        if scheduled_departure is not None and actual_departure is not None:
            departure_delay = round((actual_departure - scheduled_departure).total_seconds() / 60, 1)

        delay_ok = True
        for kind, delay in (("arrival", arrival_delay), ("departure", departure_delay)):
            if delay is None:
                continue
            if delay < MIN_REASONABLE_DELAY_MINUTES:
                _issue(
                    result.warnings,
                    "EARLY_RUNNING",
                    f"{kind} is {abs(delay):.1f} min before the scheduled time; verify the clock and the matched service.",
                    row_number,
                )
            elif delay > MAX_PLAUSIBLE_DELAY_MINUTES:
                _issue(
                    result.errors,
                    "IMPLAUSIBLE_DELAY",
                    f"{kind} delay of {delay:.1f} min exceeds {MAX_PLAUSIBLE_DELAY_MINUTES} min; "
                    "check for a mismatched service or clock error.",
                    row_number,
                )
                delay_ok = False

        if not delay_ok:
            continue

        for kind, flag_column, actual in (
            ("arrival", "arrival_reported", actual_arrival),
            ("departure", "departure_reported", actual_departure),
        ):
            raw_flag = values[flag_column]
            flag = _parse_flag(raw_flag)
            if flag is None:
                _issue(
                    result.errors,
                    "INVALID_REPORTED_FLAG",
                    f"{flag_column} '{raw_flag}' must be true or false.",
                    row_number,
                )
                delay_ok = False
            elif raw_flag == "" and actual is not None:
                # An unset flag with a recorded time means the observer saw it.
                continue
            elif flag is False and actual is not None:
                _issue(
                    result.warnings,
                    "UNREPORTED_TIME_PRESENT",
                    f"{kind} actual time present but {flag_column} is false; "
                    "keep the time only if you observed it directly.",
                    row_number,
                )
        if not delay_ok:
            continue

        for kind, value in (("arrival", actual_arrival), ("departure", actual_departure)):
            if value is None:
                continue
            delta_days = (value.astimezone(IST).date() - service_date).days
            if delta_days not in (0, 1):
                _issue(
                    result.errors,
                    "TIMESTAMP_OUTSIDE_SERVICE_DATE",
                    f"{kind} timestamp {value.isoformat()} is outside service_date "
                    f"{service_date} (midnight rollover up to one day is allowed).",
                    row_number,
                )
                delay_ok = False
        if not delay_ok:
            continue

        # A label needs a resolved service and an observed arrival delay.
        training_usable = bool(
            values["service_id"] and scheduled_arrival is not None and actual_arrival is not None
        )

        records: list[dict] = result.records
        records.append(
            {
                "data_type": data_type,
                "service_id": values["service_id"],
                "service_date": service_date,
                "direction": direction,
                "station_id": values["station_id"],
                "station_name": values["station_name"],
                "station_sequence": sequence,
                "scheduled_arrival": scheduled_arrival,
                "scheduled_departure": scheduled_departure,
                "actual_arrival": actual_arrival,
                "actual_departure": actual_departure,
                "arrival_reported": _reported_value(values["arrival_reported"], actual_arrival),
                "departure_reported": _reported_value(values["departure_reported"], actual_departure),
                "arrival_delay_minutes": arrival_delay,
                "departure_delay_minutes": departure_delay,
                "run_status": run_status,
                "source_id": values["source_id"],
                "observed_by": values["observed_by"],
                "notes": values["notes"],
                "training_usable": training_usable,
                "row_number": row_number,
            }
        )

    _check_duplicates(result.records, result)
    _check_station_names(result.records, result)
    _check_service_metadata(result.records, result)

    result.records.sort(
        key=lambda record: (
            record["service_date"],
            record["direction"],
            record["station_id"],
            record["scheduled_arrival"] or record["scheduled_departure"],
        )
    )
    return result


def _issue(
    collection: list[Issue],
    code: str,
    message: str,
    row: int | None = None,
    severity: str = "error",
) -> None:
    collection.append(Issue(code=code, message=message, severity=severity, row=row))


def _check_duplicates(records: Iterable[dict], result: ObservationValidationResult) -> None:
    seen: dict[tuple, int] = {}
    for record in records:
        key = (
            record["service_id"] or "",
            record["service_date"],
            record["station_id"],
            record["direction"],
            record["scheduled_arrival"] or record["scheduled_departure"],
        )
        if key in seen:
            _issue(
                result.errors,
                "DUPLICATE_OBSERVATION",
                f"Same station event already recorded on row {seen[key]}.",
                record["row_number"],
            )
        else:
            seen[key] = record["row_number"]


def _check_station_names(records: Iterable[dict], result: ObservationValidationResult) -> None:
    names: dict[str, str] = {}
    for record in records:
        station_id = record["station_id"]
        existing = names.get(station_id)
        if existing is not None and existing != record["station_name"]:
            _issue(
                result.errors,
                "STATION_NAME_CONFLICT",
                f"station_id '{station_id}' is used for both '{existing}' and '{record['station_name']}'.",
                record["row_number"],
            )
        names.setdefault(station_id, record["station_name"])


def _check_service_metadata(records: Iterable[dict], result: ObservationValidationResult) -> None:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        if record["service_id"]:
            grouped[record["service_id"]].append(record)

    for service_id, events in grouped.items():
        for field_name in ("service_date", "direction", "source_id"):
            unique = {str(event[field_name]) for event in events}
            if len(unique) > 1:
                _issue(
                    result.errors,
                    "SERVICE_METADATA_CONFLICT",
                    f"Service '{service_id}' has inconsistent {field_name} values: {sorted(unique)}.",
                    events[0]["row_number"],
                )


def _record_payload(record: Mapping) -> dict:
    return {
        "data_type": record["data_type"],
        "service_id": record["service_id"],
        "service_date": format_date(record["service_date"]),
        "direction": record["direction"],
        "station_id": record["station_id"],
        "station_name": record["station_name"],
        "station_sequence": record["station_sequence"],
        "scheduled_arrival": format_datetime(record["scheduled_arrival"]),
        "scheduled_departure": format_datetime(record["scheduled_departure"]),
        "actual_arrival": format_datetime(record["actual_arrival"]),
        "actual_departure": format_datetime(record["actual_departure"]),
        "arrival_reported": record["arrival_reported"],
        "departure_reported": record["departure_reported"],
        "arrival_delay_minutes": record["arrival_delay_minutes"],
        "departure_delay_minutes": record["departure_delay_minutes"],
        "run_status": record["run_status"],
        "source_id": record["source_id"],
        "observed_by": record["observed_by"],
        "notes": record["notes"],
        "training_usable": record["training_usable"],
    }


def match_observations(
    records: Sequence[Mapping],
    release: Mapping,
    tolerance_minutes: int = DEFAULT_MATCH_TOLERANCE_MINUTES,
) -> dict:
    """Match validated observations to a real timetable release.

    Matching is by service date, direction, station and scheduled time. Locals
    carry no public run number, so the timetable supplies ``service_id`` and
    ``station_sequence``; nothing is guessed beyond the stated tolerance.
    """
    data_type = str(release.get("dataType") or "").lower()
    if release.get("isSynthetic") or data_type == "synthetic_scheduled":
        raise ValueError(
            "refusing to match observations to a synthetic timetable: "
            "synthetic schedules cannot supply training labels"
        )
    if data_type != "scheduled":
        raise ValueError(
            f"refusing to match observations to dataType '{data_type or 'unknown'}': "
            "a verified, real timetable release is required"
        )

    index: dict[tuple, list[dict]] = defaultdict(list)
    for service in release.get("services", []):
        for event in service.get("events", []):
            for kind in ("arrival", "departure"):
                value = event.get(f"scheduled{kind.capitalize()}")
                if not value:
                    continue
                index[(service["serviceDate"], service["direction"], event["stationId"], kind)].append(
                    {
                        "service_id": service["serviceId"],
                        "station_sequence": event["stationSequence"],
                        "scheduled": parse_datetime(value),
                    }
                )

    tolerance_seconds = tolerance_minutes * 60
    matched: list[dict] = []
    unmatched: list[dict] = []
    ambiguous: list[dict] = []

    for record in records:
        if record.get("station_sequence") is not None and record.get("service_id"):
            # Already resolved against a timetable; keep it.
            matched.append({**_record_payload(record), "match": {"source": "prefilled", "offsetSeconds": 0}})
            continue

        if record["scheduled_arrival"] is not None:
            kind, observed = "arrival", record["scheduled_arrival"]
        elif record["scheduled_departure"] is not None:
            kind, observed = "departure", record["scheduled_departure"]
        else:
            unmatched.append({**_record_payload(record), "reason": "no scheduled time to match on"})
            continue

        key = (format_date(record["service_date"]), record["direction"], record["station_id"], kind)
        candidates = index.get(key, [])
        scored = sorted(
            (
                (abs((candidate["scheduled"] - observed).total_seconds()), candidate)
                for candidate in candidates
                if abs((candidate["scheduled"] - observed).total_seconds()) <= tolerance_seconds
            ),
            key=lambda pair: pair[0],
        )

        if not scored:
            unmatched.append(
                {
                    **_record_payload(record),
                    "reason": f"no scheduled {kind} within {tolerance_minutes} min at this station and direction",
                }
            )
            continue

        best_offset, best = scored[0]
        if len(scored) > 1 and scored[1][0] - best_offset < 60:
            ambiguous.append(
                {
                    **_record_payload(record),
                    "reason": "two scheduled services within one minute; record the vehicle or resolve manually",
                    "candidates": [candidate["service_id"] for _, candidate in scored[:5]],
                }
            )
            continue

        matched_record = {
            **_record_payload(record),
            "service_id": best["service_id"],
            "station_sequence": best["station_sequence"],
            "match": {
                "source": "timetable",
                "event": kind,
                "offsetSeconds": round(best_offset),
                "toleranceMinutes": tolerance_minutes,
            },
        }
        matched.append(matched_record)

    total = len(matched) + len(unmatched) + len(ambiguous)
    return {
        "toleranceMinutes": tolerance_minutes,
        "summary": {
            "inputRows": total,
            "matchedRows": len(matched),
            "unmatchedRows": len(unmatched),
            "ambiguousRows": len(ambiguous),
            "matchRate": round(len(matched) / total, 4) if total else None,
        },
        "matched": matched,
        "unmatched": unmatched,
        "ambiguous": ambiguous,
    }
