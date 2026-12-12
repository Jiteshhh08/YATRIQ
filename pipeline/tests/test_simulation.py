from __future__ import annotations

from datetime import date, datetime

import pytest

from pipeline.release import build_release
from pipeline.schema import IST, SOURCE_COLUMNS
from pipeline.simulation import SimulationError, simulate_release
from pipeline.synthetic import generate_rows, metadata
from pipeline.validate import validate_timetable


def _release() -> dict:
    validation = validate_timetable(generate_rows(), header=SOURCE_COLUMNS)
    return build_release(
        validation=validation,
        source_metadata=metadata(date(2026, 12, 14)),
        release_id="test-simulation-release",
        generated_at=datetime(2026, 12, 12, 12, 0, tzinfo=IST),
    )


def test_simulation_is_deterministic_and_labelled() -> None:
    release = _release()
    first, first_meta = simulate_release(release, seed=7)
    second, _ = simulate_release(release, seed=7)

    assert first == second
    assert len(first) > 0
    assert all(row["dataType"] == "synthetic_simulated" for row in first)
    assert all(row["isSimulation"] is True for row in first)
    assert all(row["isSynthetic"] is True for row in first)
    assert all(row["simulationId"] == first_meta["simulationId"] for row in first)
    assert first_meta["isSimulation"] is True
    assert first_meta["dataType"] == "synthetic_simulated"
    assert "not observed" in first_meta["dataTypeLabel"].lower()


def test_simulation_counts_and_delay_arithmetic() -> None:
    release = _release()
    rows, metadata_payload = simulate_release(release, seed=11)

    service_count = len(release["services"])
    # One arrival observation for every station except the origin.
    assert len(rows) == service_count * 15
    assert metadata_payload["counts"]["observationCount"] == len(rows)
    assert metadata_payload["counts"]["serviceCount"] == service_count

    for row in rows:
        scheduled = datetime.fromisoformat(row["scheduledArrival"])
        actual = datetime.fromisoformat(row["actualArrival"])
        assert row["arrivalDelayMinutes"] == round(
            (actual - scheduled).total_seconds() / 60, 1
        )
        assert -2.0 <= row["arrivalDelayMinutes"] <= 45.0
        assert row["scheduledArrival"] is not None


def test_simulation_refuses_real_release() -> None:
    release = _release()
    release["isSynthetic"] = False
    with pytest.raises(SimulationError, match="non-synthetic"):
        simulate_release(release)
