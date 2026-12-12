import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import observed_model
from app.features import OBSERVED_FEATURE_NAMES
from app.main import app

RELEASE_ID = "whereismytrain-test-holdout"
TRAIN_ID = "whereismytrain-test-train"


def make_release(*, prediction_available: bool = True, release_id: str = RELEASE_ID) -> dict:
    events = [
        {
            "stationId": "st-churchgate",
            "stationName": "Churchgate",
            "stationSequence": 1,
            "scheduledArrival": None,
            "scheduledDeparture": "2026-08-23T05:00:00+05:30",
            "dataType": "observed",
        },
        {
            "stationId": "st-marine-lines",
            "stationName": "Marine Lines",
            "stationSequence": 2,
            "scheduledArrival": "2026-08-23T05:02:00+05:30",
            "scheduledDeparture": "2026-08-23T05:03:00+05:30",
            "dataType": "observed",
            "observedArrival": "2026-08-23T05:04:00+05:30",
            "observedDelayMinutes": 2.0,
        },
        {
            "stationId": "st-charni-road",
            "stationName": "Charni Road",
            "stationSequence": 3,
            "scheduledArrival": "2026-08-23T05:05:00+05:30",
            "scheduledDeparture": None,
            "dataType": "observed",
            "observedArrival": "2026-08-23T05:10:00+05:30",
            "observedDelayMinutes": 5.0,
        },
    ]
    return {
        "releaseId": release_id,
        "dataType": "observed",
        "dataTypeLabel": "Third-party observed running (historical, not live)",
        "isSynthetic": False,
        "predictionAvailable": prediction_available,
        "predictionUnavailableReason": (
            None if prediction_available else "Observed model artefact is missing."
        ),
        "predictionMode": "observed_historical",
        "predictionNotice": "Retrospective historical estimate on a closed holdout.",
        "observedEventCount": 2,
        "services": [
            {
                "serviceId": "OBS-90001-2026-08-23",
                "trainNumber": "90001",
                "routeId": "wr-churchgate-andheri",
                "direction": "down",
                "serviceDate": "2026-08-23",
                "dataType": "observed",
                "events": events,
            }
        ],
    }


def make_artifact(**overrides) -> dict:
    artifact = {
        "modelName": "observed-median-delay",
        "modelVersion": "1.0.0",
        "modelType": "l1_median_regression_irls",
        "predictionStatus": "observed_historical",
        "isSimulation": False,
        "isSynthetic": False,
        "trainedAt": "2026-12-12T00:00:00+00:00",
        "target": "arrivalDelayMinutes",
        "targetDefinition": "max(0, actual arrival - scheduled arrival) at the target station",
        "releaseId": RELEASE_ID,
        "holdoutReleaseId": RELEASE_ID,
        "trainingReleaseId": TRAIN_ID,
        "trainingDateRange": {"from": "2026-01-01", "to": "2026-08-22"},
        "holdoutDateRange": {"from": "2026-08-23", "to": "2026-08-31"},
        "featureNames": list(OBSERVED_FEATURE_NAMES),
        "features": [
            {"name": name, "mean": 0.0, "scale": 1.0, "coefficient": 0.0}
            for name in OBSERVED_FEATURE_NAMES
        ],
        "intercept": 5.0,
        "predictionClipMinutes": [0.0, 180.0],
        "trainMedianFeature": {
            "name": "train_median_delay_minutes",
            "minimumSamples": 20,
            "globalTrainMedian": 2.0,
            "trainMedians": {"90001": 3.5},
            "trainMedianSampleCounts": {"90001": 42},
        },
        "metrics": {
            "model": {
                "test": {
                    "maeMinutes": 2.559,
                    "rmseMinutes": 5.276,
                    "medianAbsoluteErrorMinutes": 1.444,
                    "sampleCount": 1638,
                }
            },
            "baselines": {
                "zeroDelay": {"maeMinutes": 2.987},
                "globalMedian": {"maeMinutes": 2.701},
                "stationPeakMedian": {"maeMinutes": 2.617},
            },
            "improvement": {"maeMinutes": 0.058, "percent": 2.22},
            "split": {
                "trainingDateRange": {"from": "2026-01-01", "to": "2026-08-22"},
                "holdoutDateRange": {"from": "2026-08-23", "to": "2026-08-31"},
            },
        },
        "source": {
            "sourceId": "whereismytrain-hf-indian-railways-runs",
            "sourceUrl": "https://huggingface.co/datasets/yadavsaurabh/indian-railways-runs",
            "licence": "GPL-3.0 (dataset card); redistribution not relied on",
        },
        "limitations": ["Third-party historical data, not an official railway record."],
        "notice": "RETROSPECTIVE HISTORICAL ESTIMATE. Not live.",
    }
    artifact.update(overrides)
    return artifact


@pytest.fixture
def observed_files(tmp_path: Path, monkeypatch):
    release_path = tmp_path / "observed_release.json"
    model_path = tmp_path / "observed_delay_model.json"
    release_path.write_text(json.dumps(make_release()), encoding="utf-8")
    model_path.write_text(json.dumps(make_artifact()), encoding="utf-8")
    monkeypatch.setenv("YATRIQ_OBSERVED_RELEASE", str(release_path))
    monkeypatch.setenv("YATRIQ_OBSERVED_MODEL", str(model_path))
    monkeypatch.setenv("YATRIQ_DATA_RELEASE", str(release_path))
    observed_model.reset_cache()
    yield release_path, model_path
    observed_model.reset_cache()


def write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_observed_unavailable_without_artifact(monkeypatch, tmp_path):
    monkeypatch.setenv("YATRIQ_OBSERVED_RELEASE", str(tmp_path / "missing_release.json"))
    monkeypatch.setenv("YATRIQ_OBSERVED_MODEL", str(tmp_path / "missing_model.json"))
    observed_model.reset_cache()

    status = observed_model.observed_status()

    assert status["available"] is False
    assert status["mode"] == "observed_historical"
    assert status["isSimulation"] is False
    assert "artefact" in status["reason"]


def test_observed_status_reports_evaluated_model(observed_files):
    status = observed_model.observed_status()

    assert status["available"] is True
    assert status["releaseId"] == RELEASE_ID
    assert status["model"]["metrics"]["maeMinutes"] == 2.559
    assert status["model"]["baselines"]["stationPeakMedian"] == 2.617
    assert status["model"]["metrics"]["sampleCount"] == 1638


def test_observed_prediction_is_labelled_and_uses_train_median(observed_files):
    result = observed_model.predict_for_service(
        "OBS-90001-2026-08-23", "2026-08-23", "st-charni-road"
    )

    assert result["predictionStatus"] == "observed_historical"
    assert result["mode"] == "observed_historical"
    assert result["isSimulation"] is False
    assert result["isSynthetic"] is False
    assert result["isObserved"] is True
    assert result["releaseId"] == RELEASE_ID
    assert result["prediction"]["delayMinutes"] == 5.0
    assert result["features"]["trainMedianSource"] == "train_median"
    assert result["features"]["trainMedianDelayMinutes"] == 3.5


def test_observed_release_with_prediction_disabled_is_unavailable(observed_files):
    release_path, _model_path = observed_files
    write_json(release_path, make_release(prediction_available=False))
    observed_model.reset_cache()

    status = observed_model.observed_status()

    assert status["available"] is False
    assert "missing" in status["reason"].lower()


def test_model_for_another_release_is_rejected(observed_files):
    _release_path, model_path = observed_files
    write_json(
        model_path,
        make_artifact(releaseId="some-other-release", holdoutReleaseId="some-other-release"),
    )
    observed_model.reset_cache()

    status = observed_model.observed_status()

    assert status["available"] is False
    assert "different holdout" in status["reason"]


def test_feature_contract_mismatch_is_rejected(observed_files):
    _release_path, model_path = observed_files
    artifact = make_artifact()
    artifact["features"] = artifact["features"][:-1]
    write_json(model_path, artifact)
    observed_model.reset_cache()

    assert observed_model.observed_status()["available"] is False


def test_origin_station_is_not_a_prediction_target(observed_files):
    with pytest.raises(observed_model.OriginNotPredictable):
        observed_model.predict_for_service(
            "OBS-90001-2026-08-23", "2026-08-23", "st-churchgate"
        )


def test_unknown_service_and_date_are_rejected(observed_files):
    with pytest.raises(observed_model.UnknownService):
        observed_model.predict_for_service("OBS-NOPE", "2026-08-23", "st-charni-road")

    with pytest.raises(observed_model.UnsupportedServiceDate):
        observed_model.predict_for_service(
            "OBS-90001-2026-08-23", "2026-08-24", "st-charni-road"
        )


def test_observed_endpoints_route_only_observed_mode(observed_files):
    client = TestClient(app)

    status = client.get("/observed")
    assert status.status_code == 200
    assert status.json()["available"] is True

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["activeMode"] == "observed_historical"
    assert health.json()["observedAvailable"] is True

    ready = client.get("/ready")
    assert ready.status_code == 200
    assert ready.json()["mode"] == "observed_historical"

    model = client.get("/model")
    assert model.status_code == 200
    body = model.json()
    assert body["predictionAvailable"] is True
    assert body["predictionStatus"] == "observed_historical"

    prediction = client.post(
        "/predict",
        json={
            "serviceId": "OBS-90001-2026-08-23",
            "serviceDate": "2026-08-23",
            "targetStationId": "st-charni-road",
        },
    )
    assert prediction.status_code == 200
    payload = prediction.json()
    assert payload["mode"] == "observed_historical"
    assert payload["isSimulation"] is False
    assert payload["prediction"]["delayMinutes"] == 5.0


def test_simulation_release_never_uses_the_observed_model(observed_files, monkeypatch):
    # Point the active release back at the synthetic fixture while a valid
    # observed model remains configured. The prediction surface must not fall
    # back to the observed model for a synthetic release.
    del observed_files
    synthetic = (
        Path(__file__).resolve().parents[2] / "data/processed/timetable_release.json"
    )
    monkeypatch.setenv("YATRIQ_DATA_RELEASE", str(synthetic))
    observed_model.reset_cache()

    client = TestClient(app)
    health = client.get("/health")
    assert health.json()["activeMode"] == "simulation"

    model = client.get("/model")
    body = model.json()
    assert body["mode"] == "simulation"
    assert body["predictionStatus"] == "simulation"
