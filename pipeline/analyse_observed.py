"""Explore delay propagation and recurring time patterns in observed data.

This is a retrospective analysis helper for a configured **observed** release.
It reads only reported observed delays; blanks stay blanks and are never filled
from the schedule. It refuses scheduled or synthetic releases.

The output is descriptive. It does not prove causality, does not train a model,
and does not turn third-party data into an official railway record.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Mapping

DEFAULT_RELEASE = Path("data/processed/observed_release.json")
DEFAULT_OUTPUT = Path("data/processed/observed_patterns_report.json")
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
PERSISTENCE_TOLERANCE_MINUTES = 1.0

LIMITATIONS = [
    "Applies only to a configured observed release; blanks are absence of evidence.",
    "Third-party historical data, not an official railway record or a live feed.",
    "Coverage is partial and uneven, so station and hour samples are unequal.",
    "Descriptive association only; this is not causal inference or a forecast.",
]


class ObservedAnalysisError(ValueError):
    """Raised when the observed release cannot be analysed."""


def _is_number(value) -> bool:
    if value is None or isinstance(value, bool):
        return False
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def _p90(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(0.9 * (len(ordered) - 1))))
    return ordered[index]


def _summarise(values: list[float]) -> dict:
    if not values:
        return {
            "sampleCount": 0,
            "meanDelayMinutes": None,
            "medianDelayMinutes": None,
            "p90DelayMinutes": None,
        }
    return {
        "sampleCount": len(values),
        "meanDelayMinutes": round(statistics.fmean(values), 2),
        "medianDelayMinutes": round(statistics.median(values), 2),
        "p90DelayMinutes": round(_p90(values), 2),
    }


def _ordered_events(service: Mapping) -> list[dict]:
    return sorted(service.get("events", []), key=lambda event: event["stationSequence"])


def analyse_release(release: Mapping) -> dict:
    if release.get("dataType") != "observed":
        raise ObservedAnalysisError(
            "Refusing to analyse a non-observed release. Scheduled and synthetic "
            "times are not actual-running observations."
        )

    services = release.get("services", [])
    if not services:
        raise ObservedAnalysisError("Observed release contains no services.")

    pairs: list[tuple[float, float]] = []
    pairs_by_direction: dict[str, list[tuple[float, float]]] = defaultdict(list)
    by_hour: dict[str, list[float]] = defaultdict(list)
    by_weekday: dict[str, list[float]] = defaultdict(list)
    observed_count = 0

    for service in services:
        events = _ordered_events(service)
        previous_index = None
        previous_value = None
        service_weekday = None
        try:
            service_weekday = WEEKDAYS[date.fromisoformat(service["serviceDate"]).weekday()]
        except (KeyError, ValueError):
            service_weekday = None

        for index, event in enumerate(events):
            if not _is_number(event.get("observedDelayMinutes")):
                continue
            value = float(event["observedDelayMinutes"])
            observed_count += 1

            if previous_index is not None and index == previous_index + 1:
                pairs.append((previous_value, value))
                direction = service.get("direction")
                if direction in {"up", "down"}:
                    pairs_by_direction[direction].append((previous_value, value))

            previous_index = index
            previous_value = value

            timestamp = event.get("scheduledArrival") or event.get("scheduledDeparture")
            if timestamp:
                by_hour[timestamp[11:13]].append(value)
            if service_weekday:
                by_weekday[service_weekday].append(value)

    if observed_count == 0:
        raise ObservedAnalysisError("Observed release has no reported delay values.")

    changes = [current - previous for previous, current in pairs]
    persistence = sum(
        1
        for previous, current in pairs
        if current >= previous - PERSISTENCE_TOLERANCE_MINUTES
    )
    try:
        correlation = (
            round(statistics.correlation([p for p, _ in pairs], [c for _, c in pairs]), 4)
            if len(pairs) >= 2
            else None
        )
    except statistics.StatisticsError:
        correlation = None

    direction_reports = {}
    for direction, direction_pairs in pairs_by_direction.items():
        direction_changes = [current - previous for previous, current in direction_pairs]
        direction_reports[direction] = {
            "pairCount": len(direction_pairs),
            "persistenceShare": round(
                sum(
                    1
                    for previous, current in direction_pairs
                    if current >= previous - PERSISTENCE_TOLERANCE_MINUTES
                )
                / len(direction_pairs),
                4,
            )
            if direction_pairs
            else None,
            "medianChangeMinutes": round(statistics.median(direction_changes), 2)
            if direction_changes
            else None,
        }

    return {
        "releaseId": release.get("releaseId"),
        "dataType": "observed",
        "isSynthetic": False,
        "isSimulation": False,
        "serviceCount": len(services),
        "observedEventCount": observed_count,
        "targetDefinition": "observedDelayMinutes = max(0, actual arrival - scheduled arrival)",
        "propagation": {
            "pairDefinition": (
                "Two adjacent reported stops in one service; a gap breaks the pair."
            ),
            "pairCount": len(pairs),
            "pearsonCorrelation": correlation,
            "medianChangeMinutes": round(statistics.median(changes), 2)
            if changes
            else None,
            "meanChangeMinutes": round(statistics.fmean(changes), 2) if changes else None,
            "persistenceShare": round(persistence / len(pairs), 4) if pairs else None,
            "persistenceToleranceMinutes": PERSISTENCE_TOLERANCE_MINUTES,
            "byDirection": direction_reports,
        },
        "byScheduledHour": [
            {"hour": hour, **_summarise(values)}
            for hour, values in sorted(by_hour.items())
        ],
        "byWeekday": [
            {"weekday": weekday, **_summarise(by_weekday[weekday])}
            for weekday in WEEKDAYS
            if weekday in by_weekday
        ],
        "coverageNote": (
            "Only reported observed stops are analysed. Consecutive-pair statistics "
            "exclude pairs separated by an unreported stop."
        ),
        "limitations": list(LIMITATIONS),
    }


def load_release(path: Path) -> dict:
    try:
        release = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ObservedAnalysisError(
            f"Observed release not found at '{path}'. Build it locally first; see OBSERVED_MODEL.md."
        ) from error
    except json.JSONDecodeError as error:
        raise ObservedAnalysisError(f"Observed release at '{path}' is not valid JSON: {error}") from error
    if not isinstance(release, dict):
        raise ObservedAnalysisError("Observed release must be a JSON object.")
    return release


def write_analysis(release_path: Path, output_path: Path) -> dict:
    report = analyse_release(load_release(release_path))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Analyse delay propagation and time patterns in an observed release."
    )
    parser.add_argument("--release", type=Path, default=DEFAULT_RELEASE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)

    try:
        report = write_analysis(args.release, args.output)
    except ObservedAnalysisError as error:
        print(f"ERROR: {error}")
        return 2

    propagation = report["propagation"]
    print(
        f"Analysed {report['observedEventCount']} observed delays from "
        f"{report['serviceCount']} services."
    )
    print(
        f"Adjacent pairs: {propagation['pairCount']}; correlation "
        f"{propagation['pearsonCorrelation']}; persistence share "
        f"{propagation['persistenceShare']}."
    )
    print("Third-party historical data; descriptive only, not official or live.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
