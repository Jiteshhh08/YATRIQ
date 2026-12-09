import json

from app.training import assess_training_readiness, main


def observed_record(**overrides):
    record = {
        "data_type": "observed",
        "service_id": "SVC-1",
        "service_date": "2026-11-02",
        "station_id": "st-dadar",
        "scheduled_arrival": "2026-11-02T08:30:00+05:30",
        "actual_arrival": "2026-11-02T08:34:00+05:30",
    }
    record.update(overrides)
    return record


def test_empty_input_is_blocked():
    report = assess_training_readiness([])
    assert report["readyForTraining"] is False
    assert report["blockers"]


def test_scheduled_only_rows_are_blocked():
    rows = [observed_record(data_type="scheduled"), observed_record(data_type="synthetic_scheduled")]
    report = assess_training_readiness(rows)
    assert report["readyForTraining"] is False
    assert report["counts"]["validObservedRows"] == 0
    assert report["counts"]["invalidRows"] == 2
    assert "synthetic" in report["blockers"][0].lower() or "actual" in report["blockers"][0].lower()


def test_synthetic_observed_rows_are_blocked():
    report = assess_training_readiness([observed_record(data_type="synthetic_observed")])
    assert report["readyForTraining"] is False
    assert report["counts"]["validObservedRows"] == 0


def test_valid_observed_rows_produce_labels():
    report = assess_training_readiness(
        [
            observed_record(),
            observed_record(
                station_id="st-bandra",
                scheduled_arrival="2026-11-02T08:45:00+05:30",
                actual_arrival="2026-11-02T08:45:00+05:30",
            ),
        ]
    )
    assert report["readyForTraining"] is True
    assert report["counts"]["validObservedRows"] == 2
    assert report["counts"]["services"] == 1
    assert report["labelSummary"]["minDelayMinutes"] == 0
    assert report["labelSummary"]["maxDelayMinutes"] == 4
    assert report["dateRange"] == {"from": "2026-11-02", "to": "2026-11-02"}


def test_missing_fields_are_reported_not_dropped_silently():
    report = assess_training_readiness([observed_record(actual_arrival=None)])
    assert report["readyForTraining"] is False
    assert report["counts"]["invalidRows"] == 1
    assert "missing fields" in report["invalidRowSample"][0]["reason"]


def test_implausible_delay_is_rejected():
    report = assess_training_readiness(
        [observed_record(actual_arrival="2026-11-03T22:30:00+05:30")]
    )
    assert report["readyForTraining"] is False
    assert "implausible" in report["invalidRowSample"][0]["reason"]


def test_timestamp_without_offset_is_rejected():
    report = assess_training_readiness(
        [observed_record(actual_arrival="2026-11-02T08:34:00")]
    )
    assert report["readyForTraining"] is False
    assert "invalid timestamp" in report["invalidRowSample"][0]["reason"]


def test_cli_reports_blocker_and_exit_code(tmp_path, capsys):
    input_path = tmp_path / "records.json"
    input_path.write_text(json.dumps([observed_record(data_type="scheduled")]), encoding="utf-8")

    exit_code = main(["--input", str(input_path)])
    printed = json.loads(capsys.readouterr().out)

    assert exit_code == 1
    assert printed["readyForTraining"] is False
