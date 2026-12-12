"""Shared constants and parsing helpers for timetable data."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

# India has used a fixed UTC+05:30 offset since 1945 and observes no DST.
# A fixed offset keeps parsing reproducible on platforms without an IANA
# timezone database installed.
IST = timezone(timedelta(hours=5, minutes=30), name="IST")

SOURCE_COLUMNS = (
    "source_id",
    "timetable_version",
    "route_id",
    "route_name",
    "direction",
    "towards",
    "service_id",
    "service_date",
    "station_id",
    "station_name",
    "station_sequence",
    "scheduled_arrival",
    "scheduled_departure",
    "data_type",
)

REQUIRED_COLUMNS = tuple(
    column
    for column in SOURCE_COLUMNS
    if column not in {"scheduled_arrival", "scheduled_departure"}
)

ALLOWED_DIRECTIONS = {"up", "down"}

# Scheduled data types the timetable importer is allowed to ingest.
SCHEDULED_DATA_TYPES = {"scheduled", "synthetic_scheduled"}

# Any of these substrings in a data_type marks a row as non-scheduled.
UNSUPPORTED_DATA_TYPE_MARKERS = ("observed", "actual", "predicted", "simulated_run")


def parse_datetime(value: str) -> datetime:
    """Parse an ISO 8601 timestamp that must include an explicit offset."""
    parsed = datetime.fromisoformat(value.strip())
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include an explicit UTC offset")
    return parsed.astimezone(IST)


def parse_date(value: str) -> date:
    return date.fromisoformat(value.strip())


def format_datetime(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.astimezone(IST).isoformat()


def format_date(value: date) -> str:
    return value.isoformat()
