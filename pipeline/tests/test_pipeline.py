from __future__ import annotations

import random
from datetime import date, datetime

from pipeline.release import build_release, compute_checksum
from pipeline.schema import IST, SOURCE_COLUMNS
from pipeline.synthetic import generate_rows, metadata
from pipeline.validate import validate_timetable


def _one_service_rows() -> list[dict]:
    return [dict(row) for row in generate_rows()[:16]]


def _validate(rows: list[dict]):
    return validate_timetable(rows, header=SOURCE_COLUMNS)


def test_full_synthetic_fixture_is_valid() -> None:
    result = _validate(generate_rows())

    assert result.ok, [issue.message for issue in result.errors]
    assert result.status == "passed"
    assert result.stats()["serviceCount"] == 248
    assert result.stats()["stationCount"] == 16
    assert all(record["data_type"] == "synthetic_scheduled" for record in result.records)


def test_release_marks_synthetic_and_disables_prediction() -> None:
    validation = _validate(generate_rows())
    generated_at = datetime(2026, 12, 9, 12, 0, tzinfo=IST)

    release = build_release(
        validation=validation,
        source_metadata=metadata(date(2026, 12, 14)),
        release_id="test-release",
        generated_at=generated_at,
    )

    assert release["dataType"] == "synthetic_scheduled"
    assert release["isSynthetic"] is True
    assert release["predictionAvailable"] is False
    assert release["observedEventCount"] == 0
    assert release["quality"]["counts"]["observedEventCount"] == 0
    assert release["quality"]["counts"]["serviceCount"] == 248
    assert release["quality"]["midnightCrossingServiceCount"] > 0
    assert release["source"]["actualOrScheduled"] == "scheduled (synthetic)"
    assert {route["routeId"] for route in release["routes"]} == {"wr-churchgate-andheri"}
    assert len(release["routeStations"]) == 32
    assert any("SYNTHETIC" in limitation.upper() for limitation in release["limitations"])


def test_release_headways_and_direction_span() -> None:
    validation = _validate(generate_rows())
    release = build_release(
        validation=validation,
        source_metadata=metadata(date(2026, 12, 14)),
        release_id="test-release",
        generated_at=datetime(2026, 12, 9, 12, 0, tzinfo=IST),
    )
    directions = release["quality"]["directions"]
    assert set(directions) == {"down", "up"}
    for direction in directions.values():
        headway = direction["headwayMinutes"]
        assert headway is not None
        assert headway["medianMinutes"] >= 7
        assert direction["firstDeparture"] is not None
        assert direction["lastArrival"] is not None


def test_release_uses_configured_headway_station() -> None:
    validation = _validate(generate_rows())
    source = metadata(date(2026, 12, 14))
    source["headwayStationIds"] = {"down": "st-dadar", "up": "st-dadar"}

    release = build_release(
        validation=validation,
        source_metadata=source,
        release_id="test-release",
        generated_at=datetime(2026, 12, 9, 12, 0, tzinfo=IST),
    )

    for direction in release["quality"]["directions"].values():
        assert direction["headwayReferenceStationId"] == "st-dadar"
        assert direction["headwayMinutes"]["sampleCount"] > 0


def test_checksum_is_independent_of_row_order() -> None:
    rows = generate_rows()
    shuffled = [dict(row) for row in rows]
    random.Random(7).shuffle(shuffled)

    first = _validate(rows)
    second = _validate(shuffled)

    assert first.ok and second.ok
    assert compute_checksum(first.records) == compute_checksum(second.records)


def test_observed_data_is_rejected() -> None:
    rows = _one_service_rows()
    rows[0]["data_type"] = "observed"

    result = _validate(rows)

    assert not result.ok
    assert any(issue.code == "DATA_TYPE_NOT_SCHEDULED" for issue in result.errors)


def test_missing_required_field_is_rejected() -> None:
    rows = _one_service_rows()
    rows[0]["station_name"] = ""

    result = _validate(rows)

    assert not result.ok
    assert any(issue.code == "MISSING_REQUIRED_FIELD" for issue in result.errors)


def test_backwards_time_is_rejected() -> None:
    rows = _one_service_rows()
    rows[2]["scheduled_arrival"] = "2026-12-14T04:05:00+05:30"
    rows[2]["scheduled_departure"] = "2026-12-14T04:06:00+05:30"

    result = _validate(rows)

    assert not result.ok
    assert any(issue.code == "BACKWARDS_TIME" for issue in result.errors)


def test_non_contiguous_sequence_is_rejected() -> None:
    rows = _one_service_rows()
    del rows[5]

    result = _validate(rows)

    assert not result.ok
    assert any(issue.code == "NON_CONTIGUOUS_SEQUENCE" for issue in result.errors)


def test_timestamp_without_offset_is_rejected() -> None:
    rows = _one_service_rows()
    rows[1]["scheduled_arrival"] = "2026-12-14T04:12:00"

    result = _validate(rows)

    assert not result.ok
    assert any(issue.code == "INVALID_TIMESTAMP" for issue in result.errors)


def test_terminal_columns_are_enforced() -> None:
    rows = _one_service_rows()
    rows[0]["scheduled_arrival"] = "2026-12-14T04:09:00+05:30"

    result = _validate(rows)

    assert not result.ok
    assert any(issue.code == "ORIGIN_HAS_ARRIVAL" for issue in result.errors)


def test_duplicate_station_in_service_is_rejected() -> None:
    rows = _one_service_rows()
    rows[4]["station_id"] = rows[3]["station_id"]

    result = _validate(rows)

    assert not result.ok
    assert any(issue.code == "DUPLICATE_STATION_IN_SERVICE" for issue in result.errors)


def test_mixed_data_types_are_rejected() -> None:
    rows = _one_service_rows()
    rows[0]["data_type"] = "scheduled"

    result = _validate(rows)

    assert not result.ok
    assert any(issue.code == "MIXED_DATA_TYPES" for issue in result.errors)
