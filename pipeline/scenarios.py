"""Build a transparent, deterministic what-if scenario comparison.

This module does not create railway observations. It replays the *scheduled*
events of the labelled synthetic fixture under documented delay assumptions and
compares a no-incident baseline with two incident scenarios. The output exists
to make corridor delay propagation and its assumptions inspectable.

It refuses any non-synthetic release so scenario results can never be attached
to a real timetable. Every output is marked synthetic and simulation-only.
"""

from __future__ import annotations

import argparse
import json
import statistics
from datetime import datetime
from pathlib import Path
from typing import Mapping

from .schema import format_datetime

SCENARIO_SCHEMA_VERSION = "1.0.0"
GENERATOR_VERSION = "1.0.0"
DATA_TYPE = "synthetic_scenario"
DEFAULT_REPORT_ID = "sim-what-if-andheri-v1"
DEFAULT_RELEASE = Path("data/processed/timetable_release.json")
DEFAULT_OUTPUT = Path("data/processed/scenario_report.json")

# Documented illustrative assumptions. They are not estimates from Mumbai
# railway operations and must be changed only with a written rationale.
PARAMETERS = {
    "baseDelayMinutes": 0.5,
    "peakExtraMinutes": 1.5,
    "carryoverRatio": 0.35,
    "maximumDelayMinutes": 60.0,
    "lateThresholdMinutes": 1.0,
}
MORNING_PEAK = range(7, 11)
EVENING_PEAK = range(17, 21)

SCENARIOS = (
    {
        "scenarioId": "baseline",
        "label": "No incident",
        "description": "Documented base and peak delay assumptions with no incident.",
        "incidentDelayMinutes": 0.0,
        "incidentDecayPerStation": 0.0,
    },
    {
        "scenarioId": "minor-incident",
        "label": "5-minute incident",
        "description": "A 5-minute incident at the reference station that decays along the corridor.",
        "incidentDelayMinutes": 5.0,
        "incidentDecayPerStation": 0.5,
    },
    {
        "scenarioId": "major-incident",
        "label": "15-minute incident",
        "description": "A 15-minute incident at the reference station that decays along the corridor.",
        "incidentDelayMinutes": 15.0,
        "incidentDecayPerStation": 0.5,
    },
)

LIMITATIONS = [
    "Scenario delays are generated from documented assumptions, not observed on any railway.",
    "The synthetic timetable repeats one generated service day; it is not a real timetable.",
    "The incident station and decay rules are illustrative, not calibrated to Mumbai operations.",
    "Results show how the assumptions propagate; they are not forecasts or real performance.",
    "The comparison is not suitable for operational, safety, or passenger-information use.",
]

NOTICE = (
    "Simulation only. This what-if comparison replays a synthetic timetable under "
    "documented assumptions; it is not an observed delay record and does not describe "
    "Mumbai railway performance."
)


class ScenarioError(ValueError):
    """Raised when scenario preconditions are not met."""


def _is_peak(hour: int) -> bool:
    return hour in MORNING_PEAK or hour in EVENING_PEAK


def _ordered_events(service: Mapping) -> list[dict]:
    events = sorted(service.get("events", []), key=lambda event: event["stationSequence"])
    if not events:
        raise ScenarioError(f"Service '{service.get('serviceId')}' has no events.")
    return events


def _p90(sorted_values: list[float]) -> float | None:
    if not sorted_values:
        return None
    index = max(0, min(len(sorted_values) - 1, int(0.9 * (len(sorted_values) - 1))))
    return sorted_values[index]


def _summary(delays: list[float], service_count: int) -> dict:
    ordered = sorted(delays)
    if not ordered:
        return {
            "serviceCount": service_count,
            "arrivalCount": 0,
            "meanDelayMinutes": None,
            "medianDelayMinutes": None,
            "p90DelayMinutes": None,
            "maxDelayMinutes": None,
            "lateArrivals": 0,
            "excessMinutes": 0.0,
        }
    threshold = PARAMETERS["lateThresholdMinutes"]
    return {
        "serviceCount": service_count,
        "arrivalCount": len(ordered),
        "meanDelayMinutes": round(statistics.fmean(ordered), 2),
        "medianDelayMinutes": round(statistics.median(ordered), 2),
        "p90DelayMinutes": round(_p90(ordered), 2),
        "maxDelayMinutes": round(max(ordered), 2),
        "lateArrivals": sum(1 for value in ordered if value >= threshold),
        "excessMinutes": round(sum(ordered), 1),
    }


def resolve_incident_station(release: Mapping) -> tuple[str, str]:
    """Return a deterministic reference station id and name."""
    stations = release.get("stations", [])
    for station in stations:
        if station.get("name") == "Dadar":
            return station["stationId"], station["name"]

    route_stations = [
        entry
        for entry in release.get("routeStations", [])
        if entry.get("direction") == "down"
    ]
    if route_stations:
        ordered = sorted(route_stations, key=lambda entry: entry["stationSequence"])
        chosen = ordered[len(ordered) // 2]
        for station in stations:
            if station.get("stationId") == chosen["stationId"]:
                return chosen["stationId"], station.get("name", chosen["stationId"])
        return chosen["stationId"], chosen["stationId"]

    raise ScenarioError("Release has no stations to use as an incident reference.")


def _release_generated_at(release: Mapping) -> datetime:
    """Use the release timestamp so repeated builds produce identical output."""
    value = release.get("generatedAt")
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            pass
    raise ScenarioError(
        "Release has no valid 'generatedAt' timestamp; a deterministic scenario "
        "report cannot be built."
    )


def _scenario_series(
    release: Mapping,
    scenario: Mapping,
    incident_station_id: str,
) -> tuple[list[float], dict[str, list[float]], int]:
    delays: list[float] = []
    by_station: dict[str, list[float]] = {}
    services = release.get("services", [])
    if not services:
        raise ScenarioError("Release contains no services.")

    for service in services:
        events = _ordered_events(service)
        incident_index = next(
            (
                index
                for index, event in enumerate(events)
                if event["stationId"] == incident_station_id
            ),
            None,
        )
        previous_delay = 0.0
        for index, event in enumerate(events):
            scheduled_arrival = event.get("scheduledArrival")
            if not scheduled_arrival:
                continue
            hour = int(scheduled_arrival[11:13])
            delay = (
                PARAMETERS["baseDelayMinutes"]
                + (PARAMETERS["peakExtraMinutes"] if _is_peak(hour) else 0.0)
                + PARAMETERS["carryoverRatio"] * previous_delay
            )
            if (
                incident_index is not None
                and index >= incident_index
                and scenario["incidentDelayMinutes"] > 0
            ):
                delay += scenario["incidentDelayMinutes"] * (
                    scenario["incidentDecayPerStation"] ** (index - incident_index)
                )
            delay = round(
                min(PARAMETERS["maximumDelayMinutes"], max(0.0, delay)),
                1,
            )
            previous_delay = delay
            delays.append(delay)
            by_station.setdefault(event["stationId"], []).append(delay)

    return delays, by_station, len(services)


def build_scenario_report(
    release: Mapping,
    *,
    generated_at: datetime | None = None,
    incident_station_id: str | None = None,
    report_id: str = DEFAULT_REPORT_ID,
) -> dict:
    """Return a deterministic what-if report for a synthetic release."""
    if release.get("isSynthetic") is not True or release.get("dataType") != "synthetic_scheduled":
        raise ScenarioError(
            "Refusing to run corridor scenarios on a non-synthetic release. "
            "The scenario builder only accepts the labelled synthetic fixture."
        )

    default_station_id, default_station_name = resolve_incident_station(release)
    station_id = incident_station_id or default_station_id
    station_name = next(
        (
            station.get("name")
            for station in release.get("stations", [])
            if station.get("stationId") == station_id
        ),
        default_station_name,
    )

    scenario_results = []
    summaries: dict[str, dict] = {}
    for scenario in SCENARIOS:
        delays, by_station, service_count = _scenario_series(release, scenario, station_id)
        summary = _summary(delays, service_count)
        summaries[scenario["scenarioId"]] = summary
        scenario_results.append(
            {
                "scenarioId": scenario["scenarioId"],
                "label": scenario["label"],
                "description": scenario["description"],
                "incidentStationId": station_id if scenario["incidentDelayMinutes"] else None,
                "incidentStationName": station_name if scenario["incidentDelayMinutes"] else None,
                "incidentDelayMinutes": scenario["incidentDelayMinutes"],
                "incidentDecayPerStation": scenario["incidentDecayPerStation"],
                "summary": summary,
                "byStation": [
                    {
                        "stationId": key,
                        "stationName": next(
                            (
                                station.get("name")
                                for station in release.get("stations", [])
                                if station.get("stationId") == key
                            ),
                            key,
                        ),
                        "sampleCount": len(values),
                        "meanDelayMinutes": round(statistics.fmean(values), 2),
                        "medianDelayMinutes": round(statistics.median(values), 2),
                        "p90DelayMinutes": round(_p90(sorted(values)), 2),
                        "maxDelayMinutes": round(max(values), 2),
                    }
                    for key, values in sorted(
                        by_station.items(),
                        key=lambda item: -len(item[1]),
                    )
                ],
            }
        )

    baseline = summaries["baseline"]
    comparison = {
        "baselineId": "baseline",
        "deltas": [
            {
                "scenarioId": scenario["scenarioId"],
                "label": scenario["label"],
                "meanDelayDeltaMinutes": round(
                    (summaries[scenario["scenarioId"]]["meanDelayMinutes"] or 0)
                    - (baseline["meanDelayMinutes"] or 0),
                    2,
                ),
                "p90DeltaMinutes": round(
                    (summaries[scenario["scenarioId"]]["p90DelayMinutes"] or 0)
                    - (baseline["p90DelayMinutes"] or 0),
                    2,
                ),
                "lateArrivalsDelta": summaries[scenario["scenarioId"]]["lateArrivals"]
                - baseline["lateArrivals"],
                "excessMinutesDelta": round(
                    summaries[scenario["scenarioId"]]["excessMinutes"] - baseline["excessMinutes"],
                    1,
                ),
            }
            for scenario in SCENARIOS
        ],
    }

    # Default to the release timestamp so the report is reproducible for a given
    # release instead of changing on every run.
    generated_at = generated_at or _release_generated_at(release)
    return {
        "schemaVersion": SCENARIO_SCHEMA_VERSION,
        "generatorVersion": GENERATOR_VERSION,
        "reportId": report_id,
        "generatedAt": format_datetime(generated_at),
        "releaseId": release.get("releaseId"),
        "routeId": (release.get("routes") or [{}])[0].get("routeId"),
        "releaseChecksum": release.get("quality", {}).get("datasetChecksum"),
        "dataType": DATA_TYPE,
        "dataTypeLabel": "Synthetic corridor scenario (not observed)",
        "isSynthetic": True,
        "isSimulation": True,
        "targetDefinition": "arrivalDelayMinutes relative to scheduled arrival",
        "incidentStation": {
            "stationId": station_id,
            "stationName": station_name,
        },
        "parameters": dict(PARAMETERS),
        "assumptions": [
            "Each arrival inherits a fraction of the previous arrival's delay.",
            "Morning peak hours 07:00-10:59 and evening peak hours 17:00-20:59 add extra delay.",
            "An incident starts at the reference station and decays by a fixed ratio per stop.",
            "Delays are floored at zero and capped at the documented maximum.",
        ],
        "scenarios": scenario_results,
        "comparison": comparison,
        "limitations": list(LIMITATIONS),
        "notice": NOTICE,
    }


def load_release(path: Path) -> dict:
    try:
        release = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ScenarioError(
            f"Release not found at '{path}'. Run 'python -m pipeline.build_release' first."
        ) from error
    except json.JSONDecodeError as error:
        raise ScenarioError(f"Release at '{path}' is not valid JSON: {error}") from error
    if not isinstance(release, dict):
        raise ScenarioError("Release must be a JSON object.")
    return release


def write_scenario_report(
    release_path: Path,
    output_path: Path,
    *,
    generated_at: datetime | None = None,
    incident_station_id: str | None = None,
    report_id: str = DEFAULT_REPORT_ID,
) -> dict:
    report = build_scenario_report(
        load_release(release_path),
        generated_at=generated_at,
        incident_station_id=incident_station_id,
        report_id=report_id,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build a deterministic what-if scenario report for the synthetic timetable."
    )
    parser.add_argument("--release", type=Path, default=DEFAULT_RELEASE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--incident-station", default=None)
    parser.add_argument("--report-id", default=DEFAULT_REPORT_ID)
    args = parser.parse_args(argv)

    try:
        report = write_scenario_report(
            args.release,
            args.output,
            incident_station_id=args.incident_station,
            report_id=args.report_id,
        )
    except ScenarioError as error:
        print(f"ERROR: {error}")
        return 2

    baseline = next(item for item in report["scenarios"] if item["scenarioId"] == "baseline")
    major = next(item for item in report["scenarios"] if item["scenarioId"] == "major-incident")
    print(
        "Wrote scenario report for "
        f"{baseline['summary']['arrivalCount']} arrival events across "
        f"{baseline['summary']['serviceCount']} synthetic services."
    )
    print(
        "Mean delay: baseline "
        f"{baseline['summary']['meanDelayMinutes']} min, major incident "
        f"{major['summary']['meanDelayMinutes']} min."
    )
    print("These are documented scenario assumptions, not railway observations.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
