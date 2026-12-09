"""Deterministic generator for the synthetic Western Line timetable fixture.

The fixture exists so the ingestion pipeline, API, and UI can be exercised
end to end without an approved dataset. It is not a railway timetable. Every
row is labelled ``synthetic_scheduled`` and every service id starts with
``SYN-`` so it cannot be mistaken for a real observation.
"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import date, datetime, timedelta
from pathlib import Path

from .schema import IST, SOURCE_COLUMNS

DEFAULT_OUTPUT = Path("data/synthetic/western-line-timetable.csv")
DEFAULT_METADATA = Path("data/synthetic/metadata.json")
DEFAULT_SERVICE_DATE = "2026-12-14"
DATA_TYPE = "synthetic_scheduled"
SOURCE_ID = "synthetic-wr-andheri-v1"
TIMETABLE_VERSION = "synthetic-2026-winter-v1"
ROUTE_ID = "wr-churchgate-andheri"
ROUTE_NAME = "Western Line: Churchgate–Andheri"

# Real station names and their order on the Western Line. All timings are
# generated; the offsets are approximate and are not a published timetable.
STATIONS = (
    ("st-churchgate", "Churchgate", 0),
    ("st-marine-lines", "Marine Lines", 2),
    ("st-charni-road", "Charni Road", 4),
    ("st-grant-road", "Grant Road", 6),
    ("st-mumbai-central", "Mumbai Central", 9),
    ("st-mahalaxmi", "Mahalaxmi", 11),
    ("st-lower-parel", "Lower Parel", 13),
    ("st-prabhadevi", "Prabhadevi", 15),
    ("st-dadar", "Dadar", 18),
    ("st-matunga-road", "Matunga Road", 20),
    ("st-mahim-junction", "Mahim Junction", 22),
    ("st-bandra", "Bandra", 26),
    ("st-khar-road", "Khar Road", 28),
    ("st-santacruz", "Santacruz", 31),
    ("st-vile-parle", "Vile Parle", 33),
    ("st-andheri", "Andheri", 36),
)

DIRECTIONS = {
    "down": "Andheri",
    "up": "Churchgate",
}


def _headway_minutes(hour: int) -> int:
    if 7 <= hour <= 10 or 17 <= hour <= 20:
        return 7
    if hour == 6:
        return 12
    if 11 <= hour <= 16:
        return 12
    if 21 <= hour <= 23:
        return 15
    return 20


def _departure_minutes(seed: int) -> list[tuple[int, int]]:
    """Return (minute_of_day, second_offset) for one direction."""
    departures: list[tuple[int, int]] = []
    minute = 4 * 60 + 10
    index = 0
    while minute <= 24 * 60 + 50:
        hour = (minute // 60) % 24
        second_offset = (index * 37 + seed) % 60
        departures.append((minute, second_offset))
        minute += _headway_minutes(hour)
        index += 1
    return departures


def _service_events(
    service_date: date,
    start_minute: int,
    start_second: int,
    direction: str,
) -> list[dict]:
    offset_total = STATIONS[-1][2]
    ordered = STATIONS if direction == "down" else tuple(reversed(STATIONS))
    start = datetime(service_date.year, service_date.month, service_date.day, tzinfo=IST) + timedelta(
        minutes=start_minute, seconds=start_second
    )
    events = []
    previous_departure: datetime | None = None
    cumulative_from_origin = 0

    for index, (station_id, station_name, down_offset) in enumerate(ordered):
        position = down_offset if direction == "down" else offset_total - down_offset
        if index == 0:
            arrival = None
            departure = start
            cumulative_from_origin = 0
        else:
            run_minutes = position - cumulative_from_origin
            cumulative_from_origin = position
            arrival = previous_departure + timedelta(minutes=run_minutes)
            departure = arrival + timedelta(minutes=1) if index < len(ordered) - 1 else None

        events.append(
            {
                "station_id": station_id,
                "station_name": station_name,
                "station_sequence": index + 1,
                "scheduled_arrival": arrival,
                "scheduled_departure": departure,
            }
        )
        previous_departure = departure

    return events


def generate_rows(service_date: date = date(2026, 12, 14)) -> list[dict]:
    rows: list[dict] = []
    for direction_index, direction in enumerate(("down", "up")):
        departures = _departure_minutes(seed=7 if direction == "down" else 29)
        for service_index, (minute, second) in enumerate(departures, start=1):
            service_id = f"SYN-WR-{direction.upper()}-{service_index:04d}"
            events = _service_events(service_date, minute, second, direction)
            for event in events:
                rows.append(
                    {
                        "source_id": SOURCE_ID,
                        "timetable_version": TIMETABLE_VERSION,
                        "route_id": ROUTE_ID,
                        "route_name": ROUTE_NAME,
                        "direction": direction,
                        "towards": DIRECTIONS[direction],
                        "service_id": service_id,
                        "service_date": service_date.isoformat(),
                        "station_id": event["station_id"],
                        "station_name": event["station_name"],
                        "station_sequence": event["station_sequence"],
                        "scheduled_arrival": event["scheduled_arrival"].isoformat()
                        if event["scheduled_arrival"]
                        else "",
                        "scheduled_departure": event["scheduled_departure"].isoformat()
                        if event["scheduled_departure"]
                        else "",
                        "data_type": DATA_TYPE,
                    }
                )
    return rows


def metadata(service_date: date) -> dict:
    return {
        "sourceId": SOURCE_ID,
        "publisher": "YATRIQ project (generated fixture)",
        "provenance": "Deterministically generated by pipeline/synthetic.py. Not scraped, downloaded, or derived from a railway operator.",
        "sourceUrl": None,
        "retrievedOn": "2026-12-09",
        "licence": "Synthetic fixture generated for this repository; contains no real railway records.",
        "commercialUse": "Not applicable to synthetic test data.",
        "geographicCoverage": "Churchgate–Andheri segment of the Western Line, Mumbai. Station names are real; all services and times are synthetic.",
        "timeRange": f"{service_date.isoformat()} (single synthetic weekday)",
        "granularity": "Scheduled station event",
        "actualOrScheduled": "scheduled (synthetic)",
        "knownLimitations": [
            "All departure times, running times, and service counts are generated.",
            "Does not model cancellations, platform changes, or real operational constraints.",
            "Not suitable for training, evaluating, or claiming delay-prediction performance.",
        ],
    }


def write_fixture(
    csv_path: Path = DEFAULT_OUTPUT,
    metadata_path: Path = DEFAULT_METADATA,
    service_date: date = date(2026, 12, 14),
) -> dict:
    rows = generate_rows(service_date)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=SOURCE_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    metadata_path.parent.mkdir(parents=True, exist_ok=True)
    metadata_path.write_text(json.dumps(metadata(service_date), indent=2) + "\n", encoding="utf-8")
    return {
        "csvPath": str(csv_path),
        "metadataPath": str(metadata_path),
        "rowCount": len(rows),
        "serviceCount": len({row["service_id"] for row in rows}),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the labelled synthetic timetable fixture.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--metadata", type=Path, default=DEFAULT_METADATA)
    parser.add_argument("--service-date", default=DEFAULT_SERVICE_DATE)
    args = parser.parse_args()

    summary = write_fixture(
        csv_path=args.output,
        metadata_path=args.metadata,
        service_date=date.fromisoformat(args.service_date),
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
