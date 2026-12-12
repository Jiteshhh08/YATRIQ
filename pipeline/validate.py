"""Validation of scheduled timetable rows.

Every issue carries a stable code so the API, tests, and quality report can
refer to it without depending on free-text messages.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable, Mapping, Sequence

from .schema import (
    ALLOWED_DIRECTIONS,
    REQUIRED_COLUMNS,
    SCHEDULED_DATA_TYPES,
    SOURCE_COLUMNS,
    UNSUPPORTED_DATA_TYPE_MARKERS,
    IST,
    parse_date,
    parse_datetime,
)

MAX_DWELL_MINUTES = 30
MAX_SEGMENT_MINUTES = 60
MAX_SERVICE_HOURS = 8


@dataclass(frozen=True)
class Issue:
    code: str
    message: str
    severity: str = "error"
    row: int | None = None

    def to_dict(self) -> dict:
        payload: dict = {
            "code": self.code,
            "message": self.message,
            "severity": self.severity,
        }
        if self.row is not None:
            payload["row"] = self.row
        return payload


@dataclass
class ValidationResult:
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
        data_types = sorted({record["data_type"] for record in self.records})
        return {
            "rowCount": len(self.records),
            "serviceCount": len({(record["service_id"], record["service_date"]) for record in self.records}),
            "stationCount": len({record["station_id"] for record in self.records}),
            "routeCount": len({record["route_id"] for record in self.records}),
            "dataTypes": data_types,
            "errorCount": len(self.errors),
            "warningCount": len(self.warnings),
        }


def _issue(
    collection: list[Issue],
    code: str,
    message: str,
    row: int | None = None,
    severity: str = "error",
) -> None:
    collection.append(Issue(code=code, message=message, severity=severity, row=row))


def validate_timetable(
    rows: Iterable[Mapping[str, str]],
    header: Sequence[str] | None = None,
) -> ValidationResult:
    """Validate raw timetable rows and return normalised records."""
    result = ValidationResult()
    rows = list(rows)

    if header is not None:
        missing = [column for column in SOURCE_COLUMNS if column not in header]
        unexpected = [column for column in header if column not in SOURCE_COLUMNS]
        if missing:
            _issue(result.errors, "MISSING_COLUMN", f"Missing required column(s): {', '.join(missing)}")
        if unexpected:
            _issue(
                result.errors,
                "UNEXPECTED_COLUMN",
                f"Unexpected column(s): {', '.join(unexpected)}",
            )

    if not rows:
        _issue(result.errors, "EMPTY_INPUT", "Timetable file contains no data rows.")
        return result

    records: list[dict] = []
    data_types: set[str] = set()

    for offset, raw in enumerate(rows):
        row_number = offset + 2  # header occupies line 1
        values: dict[str, str] = {}
        complete = True

        for column in SOURCE_COLUMNS:
            raw_value = raw.get(column)
            value = "" if raw_value is None else str(raw_value).strip()
            values[column] = value
            if column in REQUIRED_COLUMNS and not value:
                _issue(
                    result.errors,
                    "MISSING_REQUIRED_FIELD",
                    f"Required field '{column}' is empty.",
                    row_number,
                )
                complete = False

        if not complete:
            continue

        data_type = values["data_type"].lower()
        data_types.add(data_type)
        if data_type not in SCHEDULED_DATA_TYPES:
            if any(marker in data_type for marker in UNSUPPORTED_DATA_TYPE_MARKERS):
                _issue(
                    result.errors,
                    "DATA_TYPE_NOT_SCHEDULED",
                    "The timetable importer only accepts scheduled data; "
                    f"row declares data_type '{data_type}'.",
                    row_number,
                )
            else:
                _issue(
                    result.errors,
                    "UNKNOWN_DATA_TYPE",
                    f"Unknown data_type '{data_type}'. Expected one of {sorted(SCHEDULED_DATA_TYPES)}.",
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

        timestamps: dict[str, datetime | None] = {}
        timestamp_error = False
        for column in ("scheduled_arrival", "scheduled_departure"):
            raw_value = values[column]
            if not raw_value:
                timestamps[column] = None
                continue
            try:
                timestamps[column] = parse_datetime(raw_value)
            except ValueError as error:
                _issue(
                    result.errors,
                    "INVALID_TIMESTAMP",
                    f"{column} '{raw_value}' is invalid: {error}.",
                    row_number,
                )
                timestamp_error = True
        if timestamp_error:
            continue

        if timestamps["scheduled_arrival"] is None and timestamps["scheduled_departure"] is None:
            _issue(
                result.errors,
                "MISSING_EVENT_TIME",
                "A station row needs at least one scheduled arrival or departure.",
                row_number,
            )
            continue

        records.append(
            {
                "source_id": values["source_id"],
                "timetable_version": values["timetable_version"],
                "route_id": values["route_id"],
                "route_name": values["route_name"],
                "direction": direction,
                "towards": values["towards"],
                "service_id": values["service_id"],
                "service_date": service_date,
                "station_id": values["station_id"],
                "station_name": values["station_name"],
                "station_sequence": sequence,
                "scheduled_arrival": timestamps["scheduled_arrival"],
                "scheduled_departure": timestamps["scheduled_departure"],
                "data_type": data_type,
                "row_number": row_number,
            }
        )

    if len(data_types) > 1:
        _issue(
            result.errors,
            "MIXED_DATA_TYPES",
            f"A timetable file must declare one data_type; found {sorted(data_types)}.",
        )

    _validate_stations(records, result)
    _validate_services(records, result)
    _check_sequence_consistency(records, result)

    result.records = sorted(
        records,
        key=lambda record: (
            record["service_date"],
            record["service_id"],
            record["station_sequence"],
        ),
    )
    return result


def _validate_stations(records: Iterable[dict], result: ValidationResult) -> None:
    station_names: dict[str, str] = {}
    name_to_ids: dict[str, set[str]] = defaultdict(set)
    route_names: dict[str, str] = {}

    for record in records:
        station_id = record["station_id"]
        name = record["station_name"]
        if station_id in station_names and station_names[station_id] != name:
            _issue(
                result.errors,
                "STATION_NAME_CONFLICT",
                f"station_id '{station_id}' is used for both '{station_names[station_id]}' and '{name}'.",
                record["row_number"],
            )
        station_names.setdefault(station_id, name)
        name_to_ids[name].add(station_id)

        route_id = record["route_id"]
        if route_id in route_names and route_names[route_id] != record["route_name"]:
            _issue(
                result.errors,
                "ROUTE_NAME_CONFLICT",
                f"route_id '{route_id}' has inconsistent route_name values.",
                record["row_number"],
            )
        route_names.setdefault(route_id, record["route_name"])

    for name, ids in name_to_ids.items():
        if len(ids) > 1:
            _issue(
                result.errors,
                "DUPLICATE_STATION_NAME",
                f"Station name '{name}' maps to multiple station_id values: {sorted(ids)}.",
            )


def _validate_services(records: Iterable[dict], result: ValidationResult) -> None:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        grouped[record["service_id"]].append(record)

    for service_id, events in grouped.items():
        events = sorted(events, key=lambda event: event["station_sequence"])
        first = events[0]
        for field in ("route_id", "route_name", "direction", "towards", "service_date", "data_type", "timetable_version", "source_id"):
            unique_values = {str(event[field]) for event in events}
            if len(unique_values) > 1:
                _issue(
                    result.errors,
                    "SERVICE_METADATA_CONFLICT",
                    f"Service '{service_id}' has inconsistent {field} values: {sorted(unique_values)}.",
                    first["row_number"],
                )

        sequences = [event["station_sequence"] for event in events]
        if sequences != list(range(1, len(events) + 1)):
            _issue(
                result.errors,
                "NON_CONTIGUOUS_SEQUENCE",
                f"Service '{service_id}' station_sequence must be contiguous from 1.",
                first["row_number"],
            )

        seen_stations: set[str] = set()
        for event in events:
            if event["station_id"] in seen_stations:
                _issue(
                    result.errors,
                    "DUPLICATE_STATION_IN_SERVICE",
                    f"Service '{service_id}' visits station '{event['station_id']}' more than once.",
                    event["row_number"],
                )
            seen_stations.add(event["station_id"])

        if first["scheduled_arrival"] is not None:
            _issue(
                result.errors,
                "ORIGIN_HAS_ARRIVAL",
                f"Service '{service_id}' origin row must not have a scheduled arrival.",
                first["row_number"],
            )
        if first["scheduled_departure"] is None:
            _issue(
                result.errors,
                "ORIGIN_MISSING_DEPARTURE",
                f"Service '{service_id}' origin row must have a scheduled departure.",
                first["row_number"],
            )

        last = events[-1]
        if last["scheduled_departure"] is not None:
            _issue(
                result.errors,
                "TERMINUS_HAS_DEPARTURE",
                f"Service '{service_id}' terminus row must not have a scheduled departure.",
                last["row_number"],
            )
        if last["scheduled_arrival"] is None:
            _issue(
                result.errors,
                "TERMINUS_MISSING_ARRIVAL",
                f"Service '{service_id}' terminus row must have a scheduled arrival.",
                last["row_number"],
            )

        for index, event in enumerate(events):
            arrival: datetime | None = event["scheduled_arrival"]
            departure: datetime | None = event["scheduled_departure"]
            if 0 < index < len(events) - 1 and (arrival is None or departure is None):
                _issue(
                    result.errors,
                    "MISSING_INTERMEDIATE_TIME",
                    f"Service '{service_id}' intermediate row at '{event['station_id']}' "
                    "must have both arrival and departure.",
                    event["row_number"],
                )

            if arrival is not None and departure is not None:
                dwell_minutes = (departure - arrival).total_seconds() / 60
                if dwell_minutes < 0:
                    _issue(
                        result.errors,
                        "NEGATIVE_DWELL",
                        f"Service '{service_id}' departs '{event['station_id']}' before it arrives.",
                        event["row_number"],
                    )
                elif dwell_minutes > MAX_DWELL_MINUTES:
                    _issue(
                        result.warnings,
                        "LONG_DWELL",
                        f"Service '{service_id}' dwells {dwell_minutes:.0f} min at '{event['station_id']}'.",
                        event["row_number"],
                        severity="warning",
                    )

            for value in (arrival, departure):
                if value is None:
                    continue
                local_date = value.astimezone(IST).date()
                delta_days = (local_date - event["service_date"]).days
                if delta_days not in (0, 1):
                    _issue(
                        result.errors,
                        "TIMESTAMP_OUTSIDE_SERVICE_DATE",
                        f"Service '{service_id}' timestamp {value.isoformat()} is outside "
                        f"service_date {event['service_date']} (including midnight rollover).",
                        event["row_number"],
                    )

        for previous, current in zip(events, events[1:]):
            leaving = previous["scheduled_departure"] or previous["scheduled_arrival"]
            arriving = current["scheduled_arrival"] or current["scheduled_departure"]
            if leaving is None or arriving is None:
                continue
            run_minutes = (arriving - leaving).total_seconds() / 60
            if run_minutes < 0:
                _issue(
                    result.errors,
                    "BACKWARDS_TIME",
                    f"Service '{service_id}' times go backwards between "
                    f"'{previous['station_id']}' and '{current['station_id']}'.",
                    current["row_number"],
                )
            elif run_minutes > MAX_SEGMENT_MINUTES:
                _issue(
                    result.warnings,
                    "LONG_SEGMENT",
                    f"Service '{service_id}' segment from '{previous['station_id']}' to "
                    f"'{current['station_id']}' takes {run_minutes:.0f} min.",
                    current["row_number"],
                    severity="warning",
                )

        origin_departure = first["scheduled_departure"]
        terminus_arrival = last["scheduled_arrival"]
        if origin_departure and terminus_arrival:
            duration_hours = (terminus_arrival - origin_departure).total_seconds() / 3600
            if duration_hours > MAX_SERVICE_HOURS:
                _issue(
                    result.warnings,
                    "LONG_SERVICE",
                    f"Service '{service_id}' runs for {duration_hours:.1f} hours.",
                    first["row_number"],
                    severity="warning",
                )


def _check_sequence_consistency(records: Iterable[dict], result: ValidationResult) -> None:
    services: dict[tuple[str, str], set[str]] = defaultdict(set)

    for record in records:
        key = (record["route_id"], record["direction"])
        services[key].add(record["service_id"])

    for key, service_ids in services.items():
        patterns: Counter = Counter()
        for service_id in service_ids:
            pattern = tuple(
                sorted(
                    (event["station_sequence"], event["station_id"])
                    for event in records
                    if event["service_id"] == service_id
                )
            )
            patterns[pattern] += 1
        if len(patterns) > 1:
            _issue(
                result.warnings,
                "MIXED_STATION_PATTERNS",
                f"Route '{key[0]}' direction '{key[1]}' has {len(patterns)} station patterns "
                f"across {len(service_ids)} services.",
                severity="warning",
            )
