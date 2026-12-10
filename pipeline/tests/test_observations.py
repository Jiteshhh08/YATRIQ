from __future__ import annotations

import csv
import json

import pytest

from pipeline.ingest_observations import main as ingest_main
from pipeline.observations import (
    OBSERVATION_COLUMNS,
    TRAINING_TARGETS,
    match_observations,
    validate_observations,
)


def _row(**overrides: str) -> dict:
    row = {column: "" for column in OBSERVATION_COLUMNS}
    row.update(
        {
            "data_type": "observed",
            "service_date": "2026-12-14",
            "direction": "down",
            "station_id": "st-dadar",
            "station_name": "Dadar",
            "scheduled_arrival": "2026-12-14T21:57:00+05:30",
            "actual_arrival": "2026-12-14T21:59:30+05:30",
            "arrival_reported": "true",
            "run_status": "completed",
            "source_id": "field-dadar-2026-12",
            "observed_by": "jj",
        }
    )
    row.update(overrides)
    return row


def _validate(*rows: dict):
    return validate_observations(list(rows), header=OBSERVATION_COLUMNS)


def _real_release(services: list[dict] | None = None) -> dict:
    if services is None:
        services = [
            {
                "serviceId": "WR-DOWN-20261214-0810",
                "direction": "down",
                "serviceDate": "2026-12-14",
                "events": [
                    {
                        "stationId": "st-dadar",
                        "stationSequence": 9,
                        "scheduledArrival": "2026-12-14T21:57:00+05:30",
                        "scheduledDeparture": "2026-12-14T21:58:00+05:30",
                    }
                ],
            }
        ]
    return {"dataType": "scheduled", "isSynthetic": False, "services": services}


def test_valid_observation_computes_delay_and_flags_unresolved_service() -> None:
    result = _validate(_row())

    assert result.ok
    assert len(result.records) == 1
    record = result.records[0]
    assert record["arrival_delay_minutes"] == 2.5
    assert record["departure_delay_minutes"] is None
    assert record["training_usable"] is False
    assert {issue.code for issue in result.warnings} == {"SERVICE_ID_UNRESOLVED"}


def test_service_id_makes_row_training_usable() -> None:
    result = _validate(_row(service_id="WR-DOWN-20261214-0810", station_sequence="9"))

    assert result.ok
    assert result.records[0]["training_usable"] is True
    assert result.stats()["trainingUsableRowCount"] == 1


def test_scheduled_data_type_is_rejected() -> None:
    result = _validate(_row(data_type="synthetic_scheduled"))

    assert not result.ok
    assert result.errors[0].code == "DATA_TYPE_NOT_OBSERVED"


def test_timestamp_without_offset_is_rejected() -> None:
    result = _validate(_row(actual_arrival="2026-12-14T21:59:30"))

    assert not result.ok
    assert result.errors[0].code == "INVALID_TIMESTAMP"


def test_missing_actual_time_is_an_error_unless_cancelled() -> None:
    failed = _validate(_row(actual_arrival=""))
    assert not failed.ok
    assert failed.errors[0].code == "MISSING_ACTUAL_TIME"

    cancelled = _validate(_row(actual_arrival="", run_status="cancelled"))
    assert cancelled.ok
    assert cancelled.records[0]["training_usable"] is False


def test_duplicate_station_event_is_rejected() -> None:
    result = _validate(_row(service_id="WR-DOWN-20261214-0810"), _row(service_id="WR-DOWN-20261214-0810"))

    assert not result.ok
    assert any(issue.code == "DUPLICATE_OBSERVATION" for issue in result.errors)


def test_implausible_delay_is_an_error() -> None:
    result = _validate(_row(actual_arrival="2026-12-15T04:00:00+05:30"))

    assert not result.ok
    assert any(issue.code == "IMPLAUSIBLE_DELAY" for issue in result.errors)


def test_early_running_is_only_a_warning() -> None:
    result = _validate(_row(actual_arrival="2026-12-14T21:54:00+05:30"))

    assert result.ok
    assert result.status == "passed_with_warnings"
    assert any(issue.code == "EARLY_RUNNING" for issue in result.warnings)
    assert result.records[0]["arrival_delay_minutes"] == -3.0


def test_report_keeps_training_blocked_and_reports_progress() -> None:
    report = _validate(_row(service_id="WR-DOWN-20261214-0810")).to_report()

    assert report["dataType"] == "observed"
    assert report["counts"]["rowCount"] == 1
    assert report["delayMinutes"]["arrival"]["sampleCount"] == 1
    assert report["training"]["readyForTraining"] is False
    assert report["training"]["targets"] == TRAINING_TARGETS
    assert any("labelled events" in blocker for blocker in report["training"]["blockers"])


def test_matching_refuses_a_synthetic_timetable() -> None:
    validation = _validate(_row())

    with pytest.raises(ValueError, match="synthetic"):
        match_observations(validation.records, {"dataType": "synthetic_scheduled", "isSynthetic": True})


def test_matching_fills_service_and_sequence_from_verified_timetable() -> None:
    validation = _validate(_row())
    matching = match_observations(validation.records, _real_release())

    assert matching["summary"]["matchedRows"] == 1
    matched = matching["matched"][0]
    assert matched["service_id"] == "WR-DOWN-20261214-0810"
    assert matched["station_sequence"] == 9
    assert matched["match"]["offsetSeconds"] == 0


def test_matching_reports_rows_outside_tolerance() -> None:
    validation = _validate(_row(scheduled_arrival="2026-12-14T22:30:00+05:30", actual_arrival="2026-12-14T22:31:00+05:30"))
    matching = match_observations(validation.records, _real_release())

    assert matching["summary"]["unmatchedRows"] == 1
    assert matching["summary"]["matchedRows"] == 0


def test_matching_reports_ambiguous_services() -> None:
    services = [
        {
            "serviceId": service_id,
            "direction": "down",
            "serviceDate": "2026-12-14",
            "events": [
                {
                    "stationId": "st-dadar",
                    "stationSequence": 9,
                    "scheduledArrival": scheduled,
                    "scheduledDeparture": scheduled,
                }
            ],
        }
        for service_id, scheduled in (
            ("WR-DOWN-A", "2026-12-14T21:57:00+05:30"),
            ("WR-DOWN-B", "2026-12-14T21:57:20+05:30"),
        )
    ]
    validation = _validate(_row())
    matching = match_observations(validation.records, _real_release(services))

    assert matching["summary"]["ambiguousRows"] == 1
    assert matching["ambiguous"][0]["candidates"] == ["WR-DOWN-A", "WR-DOWN-B"]


def test_cli_writes_report(tmp_path) -> None:
    input_path = tmp_path / "observations.csv"
    with input_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=OBSERVATION_COLUMNS)
        writer.writeheader()
        writer.writerow(_row(service_id="WR-DOWN-20261214-0810", station_sequence="9"))

    report_path = tmp_path / "report.json"
    exit_code = ingest_main(["--input", str(input_path), "--report", str(report_path)])

    assert exit_code == 0
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["status"] == "passed"
    assert report["counts"]["rowCount"] == 1
    assert report["timetableMatched"] is False


def test_cli_refuses_synthetic_timetable(tmp_path, capsys) -> None:
    input_path = tmp_path / "observations.csv"
    with input_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=OBSERVATION_COLUMNS)
        writer.writeheader()
        writer.writerow(_row())

    timetable_path = tmp_path / "release.json"
    timetable_path.write_text(
        json.dumps({"dataType": "synthetic_scheduled", "isSynthetic": True, "services": []}),
        encoding="utf-8",
    )
    report_path = tmp_path / "report.json"

    exit_code = ingest_main(
        ["--input", str(input_path), "--timetable", str(timetable_path), "--report", str(report_path)]
    )

    assert exit_code == 2
    assert "synthetic" in capsys.readouterr().err
    assert not report_path.exists()
