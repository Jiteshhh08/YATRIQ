import json

from fastapi.testclient import TestClient

from app import simulation_model
from app.main import app

client = TestClient(app)


def test_health_is_ok():
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "yatriq-ml-service"
    assert body["simulationAvailable"] is True


def test_readiness_reports_simulation_mode_for_the_synthetic_release():
    response = client.get("/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["ready"] is True
    assert body["mode"] == "simulation"
    assert body["observedReady"] is False


def test_model_info_is_honest_about_simulation():
    response = client.get("/model")
    assert response.status_code == 200
    body = response.json()
    assert body["predictionAvailable"] is True
    assert body["mode"] == "simulation"
    assert body["predictionStatus"] == "simulation"
    assert body["observed"]["available"] is False
    assert body["simulation"]["available"] is True
    assert body["simulation"]["isSimulation"] is True


def test_simulation_info_is_labelled():
    response = client.get("/simulation")
    assert response.status_code == 200
    body = response.json()
    assert body["available"] is True
    assert body["mode"] == "simulation"
    assert body["isSimulation"] is True
    assert body["model"]["name"] == "simulation-ridge-delay"
    assert body["metrics"]["maeMinutes"] > 0
    assert "simulation" in body["notice"].lower()


def test_predict_returns_labelled_simulation_value():
    response = client.post(
        "/predict",
        json={
            "serviceId": "SYN-WR-DOWN-0001",
            "serviceDate": "2026-12-14",
            "targetStationId": "st-dadar",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["predictionStatus"] == "simulation"
    assert body["isSimulation"] is True
    assert body["isSynthetic"] is True
    assert body["mode"] == "simulation"
    assert body["target"]["stationName"] == "Dadar"
    assert isinstance(body["prediction"]["delayMinutes"], float)
    assert body["prediction"]["predictedArrival"].startswith("2026-12-14T")
    assert "SIMULATION ONLY" in body["notice"]
    assert body["model"]["metrics"]["sampleCount"] > 0


def test_predict_rejects_unknown_service():
    response = client.post(
        "/predict",
        json={
            "serviceId": "DOES-NOT-EXIST",
            "serviceDate": "2026-12-14",
            "targetStationId": "st-dadar",
        },
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "UNKNOWN_SERVICE"


def test_predict_rejects_station_not_on_service():
    response = client.post(
        "/predict",
        json={
            "serviceId": "SYN-WR-DOWN-0001",
            "serviceDate": "2026-12-14",
            "targetStationId": "st-nowhere",
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "STATION_NOT_ON_SERVICE"


def test_predict_rejects_unsupported_service_date():
    response = client.post(
        "/predict",
        json={
            "serviceId": "SYN-WR-DOWN-0001",
            "serviceDate": "2026-12-15",
            "targetStationId": "st-dadar",
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "UNSUPPORTED_SERVICE_DATE"


def test_predict_validates_payload():
    response = client.post("/predict", json={"serviceId": "SYN-WR-DOWN-0001"})
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "INVALID_REQUEST"
    assert body["error"]["details"]


def test_predict_rejects_unknown_fields():
    response = client.post(
        "/predict",
        json={
            "serviceId": "SYN-WR-DOWN-0001",
            "serviceDate": "2026-12-14",
            "targetStationId": "st-dadar",
            "predictedDelayMinutes": 5,
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_unknown_route_uses_error_contract():
    response = client.get("/does-not-exist")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_real_release_disables_simulation(tmp_path, monkeypatch):
    real_release = tmp_path / "real_release.json"
    real_release.write_text(
        json.dumps(
            {
                "releaseId": "real-release",
                "isSynthetic": False,
                "dataType": "scheduled",
                "services": [],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("YATRIQ_DATA_RELEASE", str(real_release))
    simulation_model.reset_cache()

    status = client.get("/simulation").json()
    assert status["available"] is False
    assert "real timetable" in status["reason"].lower()

    response = client.post(
        "/predict",
        json={
            "serviceId": "SYN-WR-DOWN-0001",
            "serviceDate": "2026-12-14",
            "targetStationId": "st-dadar",
        },
    )
    assert response.status_code == 503
    assert response.json()["predictionStatus"] == "unavailable"

    simulation_model.reset_cache()
