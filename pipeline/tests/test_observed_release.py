from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from pipeline.observed import (
    DOWN_CODES,
    STATIONS,
    UP_CODES,
    ObservedDataError,
    build_observed_release,
    normalise_run,
)
from pipeline.schema import IST

RELEASE_ID = "whereismytrain-wr-ccg-adh-train-2026-01-01-2026-08-22"
SERVICE_DATE = "2026-08-23"


def _source_rows(
    *,
    start: datetime | None = None,
    delays: dict[str, float] | None = None,
    blank_actual: set[str] | None = None,
    reverse: bool = False,
    include_all_stations: bool = True,
) -> list[dict]:
    start = start or datetime(2026, 8, 23, 5, 0, tzinfo=IST)
    delays = delays if delays is not None else {}
    blank_actual = blank_actual or set()
    order = UP_CODES if reverse else DOWN_CODES
    if not include_all_stations:
        order = order[:-1]

    rows = []
    arrival = start
    for index, code in enumerate(order):
        if index > 0:
            arrival = arrival + timedelta(minutes=2)
        departure = arrival + timedelta(minutes=1) if index < len(order) - 1 else None
        scheduled_arrival = None if index == 0 else arrival
        row = {
            "date": "23 Aug 2026",
            "train_no": "90001",
            "station_code": code,
            "sch_arrival": "" if scheduled_arrival is None else scheduled_arrival.strftime("%H:%M"),
            "sch_arrival_date": "" if scheduled_arrival is None else scheduled_arrival.strftime("%d %b %Y"),
            "sch_departure": "" if departure is None else departure.strftime("%H:%M"),
            "sch_departure_date": "" if departure is None else departure.strftime("%d %b %Y"),
            "act_arrival": "",
            "act_arrival_date": "",
            "reported": "",
        }
        if index > 0 and code in delays:
            actual = scheduled_arrival + timedelta(minutes=delays[code])
            row["reported"] = "1"
            if code not in blank_actual:
                row["act_arrival"] = actual.strftime("%H:%M")
                row["act_arrival_date"] = actual.strftime("%d %b %Y")
        rows.append(row)
        if departure is not None:
            arrival = departure
    return rows


def _model_artifact(**overrides) -> dict:
    artifact = {
        "modelName": "observed-median-delay",
        "modelVersion": "1.0.0",
        "modelType": "l1_median_regression_irls",
        "predictionStatus": "observed_historical",
        "isSimulation": False,
        "releaseId": RELEASE_ID,
        "holdoutReleaseId": RELEASE_ID,
        "trainedAt": "2026-12-12T00:00:00+00:00",
        "target": "arrivalDelayMinutes",
        "trainingDateRange": {"from": "2026-01-01", "to": "2026-08-22"},
        "holdoutDateRange": {"from": "2026-08-23", "to": "2026-08-31"},
        "metrics": {
            "model": {"test": {"maeMinutes": 2.559, "rmseMinutes": 5.276, "sampleCount": 1638}},
            "baselines": {"zeroDelay": {"maeMinutes": 2.987}, "stationPeakMedian": {"maeMinutes": 2.617}},
        },
        "notice": "RETROSPECTIVE HISTORICAL ESTIMATE. Not live.",
    }
    artifact.update(overrides)
    return artifact


def _build(rows, **kwargs):
    return build_observed_release(
        {("90001", SERVICE_DATE): rows},
        from_date=datetime.fromisoformat("2026-08-23").date(),
        to_date=datetime.fromisoformat("2026-08-31").date(),
        release_id=RELEASE_ID,
        generated_at=datetime(2026, 12, 12, tzinfo=IST),
        **kwargs,
    )


def test_release_is_labelled_observed_and_withholds_prediction_without_a_model():
    delays = {code: 2.0 for code, _station_id, _name in STATIONS[1:]}
    result = _build(_source_rows(delays=delays))

    release = result.release
    assert release["dataType"] == "observed"
    assert release["isSynthetic"] is False
    assert release["predictionAvailable"] is False
    assert release["predictionMode"] == "observed_historical"
    assert release["predictionModel"] is None
    assert "evaluated" in release["predictionUnavailableReason"]
    assert release["observedEventCount"] == 15
    assert release["quality"]["coverage"]["coverageRate"] == 1.0
    assert "GPL-3.0" in release["source"]["licence"]
    assert release["source"]["sourceId"] == "whereismytrain-hf-indian-railways-runs"
    assert len(release["routeStations"]) == 32
    assert release["services"][0]["serviceId"] == f"OBS-90001-{SERVICE_DATE}"


def test_origin_is_excluded_and_delay_is_derived_from_actual_arrival():
    rows = _source_rows(delays={"MEL": 3.0, "DDR": 7.0})
    result = _build(rows)
    service = result.release["services"][0]

    origin = next(event for event in service["events"] if event["stationId"] == "st-churchgate")
    assert "observedDelayMinutes" not in origin
    assert "observedArrival" not in origin

    marine = next(event for event in service["events"] if event["stationId"] == "st-marine-lines")
    assert marine["observedDelayMinutes"] == 3.0

    labels = {row["stationId"]: row for row in result.observations}
    assert "st-churchgate" not in labels
    assert labels["st-marine-lines"]["arrivalDelayMinutes"] == 3.0
    assert labels["st-dadar"]["arrivalDelayMinutes"] == 7.0
    assert len(result.observations) == 2


def test_reported_but_blank_actual_is_absence_of_evidence_not_on_time():
    rows = _source_rows(
        delays={"MEL": 2.0, "CYR": 2.0},
        blank_actual={"CYR"},
    )
    result = _build(rows)

    assert result.cleaning["rawReportedArrivalCount"] == 2
    assert result.cleaning["reported_without_actual"] == 1
    assert result.release["observedEventCount"] == 1
    marine = next(
        event
        for event in result.release["services"][0]["events"]
        if event["stationId"] == "st-marine-lines"
    )
    charni = next(
        event
        for event in result.release["services"][0]["events"]
        if event["stationId"] == "st-charni-road"
    )
    assert marine["observedDelayMinutes"] == 2.0
    assert "observedDelayMinutes" not in charni


def test_implausible_segment_jump_is_excluded():
    # A 200-minute delay is under the per-stop cap but far beyond the scheduled
    # gap, so it is discarded instead of being learned as a normal delay.
    rows = _source_rows(delays={"MEL": 2.0, "CYR": 200.0, "GTR": 2.0})
    result = _build(rows)

    assert result.cleaning["segment_jump"] == 1
    charni = next(
        event
        for event in result.release["services"][0]["events"]
        if event["stationId"] == "st-charni-road"
    )
    assert "observedDelayMinutes" not in charni
    assert result.release["observedEventCount"] == 2


def test_non_full_corridor_run_is_rejected():
    service, _observations, cleaning = normalise_run(
        "90001",
        SERVICE_DATE,
        _source_rows(include_all_stations=False),
        release_id=RELEASE_ID,
        generated_at=datetime(2026, 12, 12, tzinfo=IST),
    )

    assert service is None
    assert cleaning["excludedRun"] == "not_full_corridor"


def test_up_direction_uses_the_reversed_corridor_order():
    rows = _source_rows(reverse=True, delays={"MM": 1.0})
    result = _build(rows)
    service = result.release["services"][0]

    assert service["direction"] == "up"
    assert service["events"][0]["stationId"] == "st-andheri"
    assert service["events"][-1]["stationId"] == "st-churchgate"
    assert "observedDelayMinutes" not in service["events"][0]
    assert result.release["observedEventCount"] == 1


def test_empty_window_raises_instead_of_inventing_runs():
    with pytest.raises(ObservedDataError):
        build_observed_release(
            {},
            from_date=datetime.fromisoformat("2026-08-23").date(),
            to_date=datetime.fromisoformat("2026-08-31").date(),
            release_id=RELEASE_ID,
            generated_at=datetime(2026, 12, 12, tzinfo=IST),
        )


def test_prediction_is_enabled_only_for_a_matching_evaluated_artifact():
    delays = {code: 2.0 for code, _station_id, _name in STATIONS[1:]}
    enabled = _build(_source_rows(delays=delays), model_artifact=_model_artifact())
    assert enabled.release["predictionAvailable"] is True
    assert enabled.release["predictionModel"]["modelName"] == "observed-median-delay"
    assert enabled.release["predictionModel"]["metrics"]["maeMinutes"] == 2.559

    wrong_release = _build(
        _source_rows(delays=delays),
        model_artifact=_model_artifact(releaseId="different-release"),
    )
    assert wrong_release.release["predictionAvailable"] is False

    simulated = _build(
        _source_rows(delays=delays),
        model_artifact=_model_artifact(predictionStatus="simulation", isSimulation=True),
    )
    assert simulated.release["predictionAvailable"] is False

    no_evaluation = _model_artifact()
    no_evaluation["metrics"] = {"model": {"test": {}}}
    unfrozen = _build(_source_rows(delays=delays), model_artifact=no_evaluation)
    assert unfrozen.release["predictionAvailable"] is False
