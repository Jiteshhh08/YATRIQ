from __future__ import annotations

import pytest

from pipeline.analyse_observed import ObservedAnalysisError, analyse_release


def _event(sequence: int, arrival: str | None, delay: float | None) -> dict:
    return {
        "stationId": f"st-{sequence}",
        "stationName": f"Station {sequence}",
        "stationSequence": sequence,
        "scheduledArrival": arrival,
        "scheduledDeparture": None,
        "observedDelayMinutes": delay,
    }


def _release() -> dict:
    return {
        "releaseId": "test-observed-release",
        "dataType": "observed",
        "isSynthetic": False,
        "services": [
            {
                "serviceId": "OBS-1",
                "serviceDate": "2026-08-23",
                "direction": "down",
                "events": [
                    _event(1, None, None),
                    _event(2, "2026-08-23T09:00:00+05:30", 2),
                    _event(3, "2026-08-23T09:05:00+05:30", 3),
                    _event(4, "2026-08-23T09:10:00+05:30", None),
                    _event(5, "2026-08-23T09:15:00+05:30", 5),
                ],
            },
            {
                "serviceId": "OBS-2",
                "serviceDate": "2026-08-24",
                "direction": "up",
                "events": [
                    _event(1, "2026-08-24T18:00:00+05:30", 1),
                    _event(2, "2026-08-24T18:05:00+05:30", 0.5),
                ],
            },
        ],
    }


def test_propagation_pairs_skip_unreported_gaps() -> None:
    report = analyse_release(_release())
    propagation = report["propagation"]

    assert propagation["pairCount"] == 2
    assert propagation["medianChangeMinutes"] == 0.25
    assert propagation["persistenceShare"] == 1.0
    assert propagation["pearsonCorrelation"] == pytest.approx(1.0)
    assert set(propagation["byDirection"]) == {"down", "up"}


def test_time_patterns_use_reported_delays_only() -> None:
    report = analyse_release(_release())

    hours = {row["hour"]: row for row in report["byScheduledHour"]}
    assert hours["09"]["sampleCount"] == 3
    assert hours["09"]["medianDelayMinutes"] == 3
    assert hours["18"]["sampleCount"] == 2

    weekdays = {row["weekday"]: row for row in report["byWeekday"]}
    assert weekdays["Sunday"]["sampleCount"] == 3
    assert weekdays["Monday"]["sampleCount"] == 2
    assert report["observedEventCount"] == 5


def test_non_observed_release_is_rejected() -> None:
    release = _release()
    release["dataType"] = "scheduled"
    with pytest.raises(ObservedAnalysisError, match="non-observed"):
        analyse_release(release)


def test_release_without_delays_is_rejected() -> None:
    release = _release()
    for service in release["services"]:
        for event in service["events"]:
            event["observedDelayMinutes"] = None
    with pytest.raises(ObservedAnalysisError, match="no reported delay"):
        analyse_release(release)
