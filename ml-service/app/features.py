"""Feature extraction shared by simulation training and inference.

Only information available from the scheduled timetable is used. Observed
delays, future stations, and simulated hidden state are excluded. The feature
order is part of the model artefact contract; changing it requires retraining.
"""

from __future__ import annotations

import math
from datetime import datetime
from typing import Mapping, Sequence

FEATURE_NAMES = (
    "station_sequence",
    "station_progress",
    "station_progress_squared",
    "scheduled_minute_sin",
    "scheduled_minute_cos",
    "is_peak",
    "is_morning_peak",
    "is_evening_peak",
    "is_down_direction",
    "scheduled_dwell_minutes",
    "segment_run_minutes",
    "service_duration_minutes",
    "station_count",
    "peak_progress",
    "morning_progress",
    "evening_progress",
    "is_terminus",
    *(f"station_{sequence}" for sequence in range(2, 17)),
    *(f"peak_station_{sequence}" for sequence in range(2, 17)),
)

# The observed model adds one leakage-safe feature: the historical median delay
# for the same train number. Scheduled features remain in the same order so the
# two contracts are easy to compare.
OBSERVED_EXTRA_FEATURE_NAMES = ("train_median_delay_minutes",)
OBSERVED_FEATURE_NAMES = FEATURE_NAMES + OBSERVED_EXTRA_FEATURE_NAMES

# The generated fixture has 16 stations. This is a normalisation constant for
# the feature only; it is not a claim about other corridors.
REFERENCE_STATION_COUNT = 16


class FeatureError(ValueError):
    """Raised when an event cannot produce the model's expected features."""


def _parse(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise FeatureError("timestamps must include an explicit UTC offset")
    return parsed


def _minutes_between(later: datetime | None, earlier: datetime | None) -> float:
    if later is None or earlier is None:
        return 0.0
    return max(0.0, (later - earlier).total_seconds() / 60.0)


def _is_morning_peak(hour: int) -> bool:
    return 7 <= hour <= 10


def _is_evening_peak(hour: int) -> bool:
    return 17 <= hour <= 20


def build_context(
    service: Mapping,
    events: Sequence[Mapping],
    station_id: str,
) -> dict:
    """Build the raw feature context for one service and target station.

    ``events`` must be ordered by ``stationSequence``. The target event must
    have a scheduled arrival; origin departures are not prediction targets.
    """
    ordered = sorted(events, key=lambda event: event["stationSequence"])
    target_index = next(
        (index for index, event in enumerate(ordered) if event["stationId"] == station_id),
        None,
    )
    if target_index is None:
        raise FeatureError(f"Station '{station_id}' is not part of this service.")

    target = ordered[target_index]
    scheduled_arrival = _parse(target.get("scheduledArrival"))
    if scheduled_arrival is None:
        raise FeatureError(
            "The origin station has no scheduled arrival and cannot be a prediction target."
        )

    scheduled_departure = _parse(target.get("scheduledDeparture"))
    previous_departure = (
        _parse(ordered[target_index - 1].get("scheduledDeparture"))
        if target_index > 0
        else None
    )
    first_departure = _parse(ordered[0].get("scheduledDeparture"))
    last_arrival = _parse(ordered[-1].get("scheduledArrival"))
    station_count = len(ordered)

    return {
        "direction": service["direction"],
        "stationSequence": target["stationSequence"],
        "stationCount": station_count,
        "scheduledArrival": scheduled_arrival,
        "scheduledDeparture": scheduled_departure,
        "previousScheduledDeparture": previous_departure,
        "scheduledDwellMinutes": _minutes_between(scheduled_departure, scheduled_arrival),
        "segmentRunMinutes": _minutes_between(scheduled_arrival, previous_departure),
        "serviceDurationMinutes": _minutes_between(last_arrival, first_departure),
    }


def feature_vector(context: Mapping) -> list[float]:
    """Return the ordered numeric feature vector for a context."""
    arrival = context.get("scheduledArrival")
    if arrival is None:
        raise FeatureError("a scheduled arrival is required for prediction")
    minute_of_day = arrival.hour * 60 + arrival.minute
    angle = 2 * math.pi * minute_of_day / (24 * 60)
    station_count = int(context["stationCount"])
    progress = context["stationSequence"] / station_count if station_count else 0.0
    morning = _is_morning_peak(arrival.hour)
    evening = _is_evening_peak(arrival.hour)
    peak = morning or evening

    return [
        float(context["stationSequence"]),
        float(progress),
        float(progress * progress),
        math.sin(angle),
        math.cos(angle),
        1.0 if peak else 0.0,
        1.0 if morning else 0.0,
        1.0 if evening else 0.0,
        1.0 if context["direction"] == "down" else 0.0,
        float(context["scheduledDwellMinutes"]),
        float(context["segmentRunMinutes"]),
        float(context["serviceDurationMinutes"]),
        float(station_count / REFERENCE_STATION_COUNT),
        (1.0 if peak else 0.0) * progress,
        (1.0 if morning else 0.0) * progress,
        (1.0 if evening else 0.0) * progress,
        1.0 if context["stationSequence"] == station_count else 0.0,
        *(
            1.0 if context["stationSequence"] == sequence else 0.0
            for sequence in range(2, 17)
        ),
        *(
            (1.0 if peak else 0.0)
            if context["stationSequence"] == sequence
            else 0.0
            for sequence in range(2, 17)
        ),
    ]


def feature_row_from_observation(observation: Mapping) -> list[float]:
    """Reconstruct features from a serialised simulation observation."""
    return feature_vector(
        {
            "direction": observation["direction"],
            "stationSequence": observation["stationSequence"],
            "stationCount": observation["stationCount"],
            "scheduledArrival": _parse(observation["scheduledArrival"]),
            "scheduledDeparture": _parse(observation["scheduledDeparture"]),
            "scheduledDwellMinutes": observation.get("scheduledDwellMinutes", 0.0),
            "segmentRunMinutes": observation.get("segmentRunMinutes", 0.0),
            "serviceDurationMinutes": observation.get("serviceDurationMinutes", 0.0),
        }
    )
