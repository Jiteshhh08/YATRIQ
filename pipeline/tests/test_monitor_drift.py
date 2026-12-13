from __future__ import annotations

import json

import pytest

from pipeline.monitor_drift import DriftError, compute_drift, load_delays


def _delays(values: list[float]) -> list[dict]:
    return [{"arrivalDelayMinutes": value} for value in values]


def test_identical_distributions_are_stable() -> None:
    reference = [float(value % 10) for value in range(200)]
    report = compute_drift(reference, list(reference))

    assert report["psi"] == 0
    assert report["status"] == "stable"
    assert report["meanShiftMinutes"] == 0
    assert report["medianShiftMinutes"] == 0
    assert len(report["bins"]) == report["binCount"]


def test_large_shift_is_significant() -> None:
    reference = [float(value % 3) for value in range(200)]
    current = [8.0 + float(value % 3) for value in range(200)]
    report = compute_drift(reference, current)

    assert report["psi"] >= report["thresholds"]["significantShift"]
    assert report["status"] == "significant_shift"
    assert report["meanShiftMinutes"] > 0
    assert report["medianShiftMinutes"] > 0


def test_small_samples_are_flagged_as_insufficient() -> None:
    report = compute_drift([1.0] * 10, [1.0] * 10)
    assert report["status"] == "insufficient_data"


def test_load_delays_reads_row_arrays_and_skips_blanks(tmp_path) -> None:
    path = tmp_path / "delays.json"
    path.write_text(
        json.dumps(
            {
                "observations": [
                    {"arrivalDelayMinutes": 2},
                    {"arrivalDelayMinutes": None},
                    {"arrivalDelayMinutes": "4.5"},
                    {"other": 1},
                ]
            }
        ),
        encoding="utf-8",
    )

    assert load_delays(path) == [2.0, 4.5]


def test_missing_field_is_rejected(tmp_path) -> None:
    path = tmp_path / "delays.json"
    path.write_text(json.dumps(_delays([1.0, 2.0])), encoding="utf-8")

    with pytest.raises(DriftError, match="No finite numeric"):
        load_delays(path, field="not_present")
