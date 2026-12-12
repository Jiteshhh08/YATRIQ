"""Build a versioned, read-only data release from validated timetable rows."""

from __future__ import annotations

import hashlib
import json
import statistics
from collections import Counter, defaultdict
from datetime import datetime
from typing import Iterable, Mapping

from .schema import IST, format_date, format_datetime
from .validate import ValidationResult

RELEASE_SCHEMA_VERSION = "1.0.0"


def _canonical_records(records: Iterable[Mapping]) -> list[dict]:
    """Serialise normalised records deterministically for checksums and output."""
    serialised = []
    for record in records:
        serialised.append(
            {
                "source_id": record["source_id"],
                "timetable_version": record["timetable_version"],
                "route_id": record["route_id"],
                "route_name": record["route_name"],
                "direction": record["direction"],
                "towards": record["towards"],
                "service_id": record["service_id"],
                "service_date": format_date(record["service_date"]),
                "station_id": record["station_id"],
                "station_name": record["station_name"],
                "station_sequence": record["station_sequence"],
                "scheduled_arrival": format_datetime(record["scheduled_arrival"]),
                "scheduled_departure": format_datetime(record["scheduled_departure"]),
                "data_type": record["data_type"],
            }
        )
    return serialised


def compute_checksum(records: Iterable[Mapping]) -> str:
    payload = json.dumps(
        _canonical_records(records),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _service_summary(events: list[dict]) -> dict:
    ordered = sorted(events, key=lambda event: event["station_sequence"])
    first = ordered[0]
    last = ordered[-1]
    origin_departure = first["scheduled_departure"]
    terminus_arrival = last["scheduled_arrival"]
    duration = None
    if origin_departure and terminus_arrival:
        duration = round((terminus_arrival - origin_departure).total_seconds() / 60)

    return {
        "serviceId": first["service_id"],
        "routeId": first["route_id"],
        "direction": first["direction"],
        "towards": first["towards"],
        "serviceDate": format_date(first["service_date"]),
        "timetableVersion": first["timetable_version"],
        "dataType": first["data_type"],
        "originStationId": first["station_id"],
        "destinationStationId": last["station_id"],
        "firstDeparture": format_datetime(origin_departure),
        "lastArrival": format_datetime(terminus_arrival),
        "durationMinutes": duration,
        "stationCount": len(ordered),
        "events": [
            {
                "stationId": event["station_id"],
                "stationName": event["station_name"],
                "stationSequence": event["station_sequence"],
                "scheduledArrival": format_datetime(event["scheduled_arrival"]),
                "scheduledDeparture": format_datetime(event["scheduled_departure"]),
                "dataType": event["data_type"],
            }
            for event in ordered
        ],
    }


def _headway_stats(departures: list[datetime]) -> dict | None:
    if len(departures) < 2:
        return None
    ordered = sorted(departures)
    gaps = [
        round((later - earlier).total_seconds() / 60, 1)
        for earlier, later in zip(ordered, ordered[1:])
        if later > earlier
    ]
    if not gaps:
        return None
    gaps.sort()
    return {
        "sampleCount": len(gaps),
        "minMinutes": gaps[0],
        "medianMinutes": round(statistics.median(gaps), 1),
        "meanMinutes": round(statistics.fmean(gaps), 1),
        "maxMinutes": gaps[-1],
    }


def _ordered_station_ids(services: list[dict]) -> list[str]:
    """Topologically order stations across mixed stopping patterns.

    Real timetables contain express and short-turn services, so no single
    service necessarily visits every station. Each service contributes directed
    edges between consecutive stops; a stable topological sort recovers the
    shared line order.
    """
    nodes: set[str] = set()
    edges: dict[str, set[str]] = defaultdict(set)
    for service in services:
        ids = [event["stationId"] for event in service["events"]]
        nodes.update(ids)
        for earlier, later in zip(ids, ids[1:]):
            if earlier != later:
                edges[earlier].add(later)

    indegree = {node: 0 for node in nodes}
    for targets in edges.values():
        for target in targets:
            indegree[target] += 1

    ready = sorted(node for node, degree in indegree.items() if degree == 0)
    order: list[str] = []
    while ready:
        node = ready.pop(0)
        order.append(node)
        for target in sorted(edges[node]):
            indegree[target] -= 1
            if indegree[target] == 0:
                ready.append(target)
                ready.sort()

    if len(order) == len(nodes):
        return order

    # Defensive fallback: longest pattern, then any unplaced stations by name.
    longest = max(services, key=lambda service: len(service["events"]), default=None)
    ordered = [event["stationId"] for event in longest["events"]] if longest else []
    ordered.extend(sorted(nodes - set(ordered)))
    return ordered


def _build_quality(
    validation: ValidationResult,
    services: list[dict],
    checksum: str,
    generated_at: datetime,
    headway_station_ids: Mapping[str, str] | None = None,
) -> dict:
    records = validation.records
    by_direction: dict[str, list[dict]] = defaultdict(list)
    for service in services:
        by_direction[service["direction"]].append(service)

    direction_quality = {}
    departures_by_hour: dict[str, dict[str, int]] = {}
    headway_station_ids = headway_station_ids or {}
    for direction, direction_services in sorted(by_direction.items()):
        service_departures = [
            datetime.fromisoformat(service["firstDeparture"])
            for service in direction_services
            if service["firstDeparture"]
        ]
        reference_station = headway_station_ids.get(direction)
        headway_departures: list[datetime] = []
        if reference_station:
            headway_departures = [
                datetime.fromisoformat(event["scheduledDeparture"])
                for service in direction_services
                for event in service["events"]
                if event["scheduledDeparture"] and event["stationId"] == reference_station
            ]
        if not headway_departures:
            # Fall back to service origins when no reference station is set or
            # when it has no scheduled departures in this release.
            reference_station = None
            headway_departures = service_departures
        arrivals = [
            datetime.fromisoformat(service["lastArrival"])
            for service in direction_services
            if service["lastArrival"]
        ]
        direction_quality[direction] = {
            "serviceCount": len(direction_services),
            "firstDeparture": format_datetime(min(service_departures)) if service_departures else None,
            "lastArrival": format_datetime(max(arrivals)) if arrivals else None,
            "headwayReferenceStationId": reference_station,
            "headwayMinutes": _headway_stats(headway_departures),
        }
        hour_counts: Counter = Counter(
            departure.strftime("%H") for departure in service_departures
        )
        departures_by_hour[direction] = dict(sorted(hour_counts.items()))

    dates = sorted({record["service_date"] for record in records})
    midnight_crossings = 0
    for service in services:
        if not service["firstDeparture"] or not service["lastArrival"]:
            continue
        if datetime.fromisoformat(service["lastArrival"]).date() > datetime.fromisoformat(service["firstDeparture"]).date():
            midnight_crossings += 1

    return {
        "status": validation.status,
        "validatedAt": generated_at.isoformat(),
        "datasetChecksum": checksum,
        "counts": {
            "rowCount": len(records),
            "serviceCount": len(services),
            "stationCount": len({record["station_id"] for record in records}),
            "routeCount": len({record["route_id"] for record in records}),
            "observedEventCount": 0,
        },
        "dateRange": {
            "from": format_date(dates[0]) if dates else None,
            "to": format_date(dates[-1]) if dates else None,
        },
        "directions": direction_quality,
        "departuresByHour": departures_by_hour,
        "midnightCrossingServiceCount": midnight_crossings,
        "issues": {
            "errors": [issue.to_dict() for issue in validation.errors],
            "warnings": [issue.to_dict() for issue in validation.warnings],
        },
    }


def build_release(
    validation: ValidationResult,
    source_metadata: Mapping,
    release_id: str,
    generated_at: datetime,
    data_type: str | None = None,
) -> dict:
    """Assemble the release document consumed by the API and frontend."""
    if not validation.ok:
        raise ValueError("Cannot build a release from timetable data with validation errors.")

    records = validation.records
    grouped: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        grouped[record["service_id"]].append(record)

    services = [
        _service_summary(events)
        for events in sorted(grouped.values(), key=lambda events: events[0]["service_id"])
    ]
    services.sort(key=lambda service: (service["serviceDate"], service["direction"], service["firstDeparture"] or ""))

    checksum = compute_checksum(records)
    resolved_data_type = data_type or records[0]["data_type"]

    routes: dict[str, dict] = {}
    for record in records:
        route = routes.setdefault(
            record["route_id"],
            {
                "routeId": record["route_id"],
                "name": record["route_name"],
            },
        )
        route["directions"] = route.get("directions", set()) | {record["direction"]}

    coverage_note = str(
        source_metadata.get("coverageNote")
        or "Coverage is limited to the routes and stations in this release; it is not the full Mumbai suburban network."
    )

    route_list = []
    route_stations = []
    for route_id, route in sorted(routes.items()):
        directions = []
        for direction in sorted(route["directions"]):
            direction_services = [
                service
                for service in services
                if service["routeId"] == route_id and service["direction"] == direction
            ]
            ordered_ids = _ordered_station_ids(direction_services)
            station_by_id = {
                event["stationId"]: event
                for service in direction_services
                for event in service["events"]
            }
            stations = [
                {
                    "stationId": station_id,
                    "stationName": station_by_id[station_id]["stationName"],
                    "stationSequence": sequence,
                }
                for sequence, station_id in enumerate(ordered_ids, start=1)
            ]
            towards = direction_services[0]["towards"] if direction_services else None
            directions.append(
                {
                    "direction": direction,
                    "towards": towards,
                    "stationCount": len(stations),
                }
            )
            for station in stations:
                route_stations.append(
                    {
                        "routeId": route_id,
                        "direction": direction,
                        "stationId": station["stationId"],
                        "stationSequence": station["stationSequence"],
                    }
                )
        route_list.append(
            {
                "routeId": route_id,
                "name": route["name"],
                "stationCount": max(
                    (direction["stationCount"] for direction in directions), default=0
                ),
                "directions": directions,
                "coverageNote": coverage_note,
            }
        )

    stations = {}
    for record in records:
        station = stations.setdefault(
            record["station_id"],
            {"stationId": record["station_id"], "name": record["station_name"], "routeIds": set()},
        )
        station["routeIds"].add(record["route_id"])
    station_list = [
        {
            "stationId": station["stationId"],
            "name": station["name"],
            "routeIds": sorted(station["routeIds"]),
        }
        for station in sorted(stations.values(), key=lambda item: item["stationId"])
    ]

    is_synthetic = resolved_data_type.startswith("synthetic")
    limitations = [
        "Contains scheduled timetable values only; there are no actual train-running observations.",
        "Delay statistics, model training, and predictions are disabled until validated observed data exists.",
        f"Coverage: {coverage_note}",
    ]
    if is_synthetic:
        limitations.insert(
            0,
            "SYNTHETIC fixture: station names describe the Western Line, but every service and time is generated, not a real railway record.",
        )
    for item in source_metadata.get("knownLimitations") or []:
        limitations.append(str(item))

    return {
        "schemaVersion": RELEASE_SCHEMA_VERSION,
        "releaseId": release_id,
        "generatedAt": generated_at.isoformat(),
        "dataType": resolved_data_type,
        "isSynthetic": is_synthetic,
        "dataTypeLabel": (
            "SYNTHETIC scheduled timetable (not observed)"
            if is_synthetic
            else "Scheduled timetable (not observed)"
        ),
        "timetableVersion": records[0]["timetable_version"],
        "serviceDates": sorted({format_date(record["service_date"]) for record in records}),
        "source": dict(source_metadata),
        "predictionAvailable": False,
        "predictionUnavailableReason": (
            "No validated actual-running observations are configured. A delay model cannot be "
            "trained or served without observed labels."
        ),
        "observedEventCount": 0,
        "limitations": limitations,
        "routes": route_list,
        "stations": station_list,
        "routeStations": route_stations,
        "services": services,
        "quality": _build_quality(
            validation,
            services,
            checksum,
            generated_at,
            headway_station_ids=source_metadata.get("headwayStationIds"),
        ),
    }


def write_release(release: Mapping, output_path, report_path=None) -> None:
    import pathlib

    target = pathlib.Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(release, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if report_path is not None:
        report_target = pathlib.Path(report_path)
        report_target.parent.mkdir(parents=True, exist_ok=True)
        report = {
            "releaseId": release["releaseId"],
            "dataType": release["dataType"],
            "isSynthetic": release["isSynthetic"],
            "source": release["source"],
            "quality": release["quality"],
            "limitations": release["limitations"],
        }
        report_target.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def default_generated_at() -> datetime:
    return datetime.now(IST).replace(microsecond=0)
