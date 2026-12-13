from __future__ import annotations

from datetime import date, datetime

import pytest

from pipeline.release import build_release
from pipeline.scenarios import ScenarioError, build_scenario_report
from pipeline.schema import IST, SOURCE_COLUMNS
from pipeline.synthetic import generate_rows, metadata
from pipeline.validate import validate_timetable


def _release() -> dict:
    validation = validate_timetable(generate_rows(), header=SOURCE_COLUMNS)
    return build_release(
        validation=validation,
        source_metadata=metadata(date(2026, 12, 14)),
        release_id="test-scenario-release",
        generated_at=datetime(2026, 12, 12, 12, 0, tzinfo=IST),
    )


def _by_id(report: dict) -> dict[str, dict]:
    return {scenario["scenarioId"]: scenario for scenario in report["scenarios"]}


def test_scenario_report_is_deterministic_and_labelled() -> None:
    release = _release()
    first = build_scenario_report(
        release,
        generated_at=datetime(2026, 12, 12, 12, 0, tzinfo=IST),
    )
    second = build_scenario_report(
        release,
        generated_at=datetime(2026, 12, 12, 12, 0, tzinfo=IST),
    )

    assert first == second
    assert first["dataType"] == "synthetic_scenario"
    assert first["isSynthetic"] is True
    assert first["isSimulation"] is True
    assert "not observed" in first["dataTypeLabel"].lower()
    assert "not an observed delay record" in first["notice"]
    assert [scenario["scenarioId"] for scenario in first["scenarios"]] == [
        "baseline",
        "minor-incident",
        "major-incident",
    ]
    assert set(_by_id(first)) == {"baseline", "minor-incident", "major-incident"}


def test_incident_severity_increases_delay() -> None:
    report = build_scenario_report(_release())
    scenarios = _by_id(report)

    baseline = scenarios["baseline"]["summary"]["meanDelayMinutes"]
    minor = scenarios["minor-incident"]["summary"]["meanDelayMinutes"]
    major = scenarios["major-incident"]["summary"]["meanDelayMinutes"]

    assert baseline is not None and minor is not None and major is not None
    assert baseline < minor < major
    assert scenarios["baseline"]["incidentStationId"] is None
    assert scenarios["major-incident"]["incidentStationId"] == report["incidentStation"]["stationId"]


def test_delay_propagates_past_the_incident_station() -> None:
    report = build_scenario_report(_release())
    scenarios = _by_id(report)
    station_id = report["incidentStation"]["stationId"]

    def station_row(scenario: dict) -> dict:
        return next(row for row in scenario["byStation"] if row["stationId"] == station_id)

    baseline = station_row(scenarios["baseline"])
    major = station_row(scenarios["major-incident"])

    assert major["medianDelayMinutes"] > baseline["medianDelayMinutes"]
    assert major["sampleCount"] > 0


def test_comparison_deltas_match_scenario_summaries() -> None:
    report = build_scenario_report(_release())
    scenarios = _by_id(report)
    baseline = scenarios["baseline"]["summary"]

    for delta in report["comparison"]["deltas"]:
        summary = scenarios[delta["scenarioId"]]["summary"]
        assert delta["meanDelayDeltaMinutes"] == pytest.approx(
            summary["meanDelayMinutes"] - baseline["meanDelayMinutes"]
        )
        assert delta["lateArrivalsDelta"] == summary["lateArrivals"] - baseline["lateArrivals"]


def test_default_timestamp_comes_from_release() -> None:
    release = _release()
    first = build_scenario_report(release)
    second = build_scenario_report(release)

    assert first == second
    assert first["generatedAt"] == release["generatedAt"]


def test_release_without_timestamp_is_rejected() -> None:
    release = _release()
    release.pop("generatedAt")
    with pytest.raises(ScenarioError, match="generatedAt"):
        build_scenario_report(release)


def test_scenario_builder_refuses_real_release() -> None:
    release = _release()
    release["isSynthetic"] = False
    with pytest.raises(ScenarioError, match="non-synthetic"):
        build_scenario_report(release)
