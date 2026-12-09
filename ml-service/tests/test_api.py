from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_is_ok():
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "yatriq-ml-service"


def test_readiness_reports_not_ready():
    response = client.get("/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["ready"] is False
    assert len(body["reasons"]) == 2


def test_model_info_is_honest():
    response = client.get("/model")
    assert response.status_code == 200
    body = response.json()
    assert body["predictionAvailable"] is False
    assert body["model"] is None
    assert "observed" in body["reason"].lower()


def test_predict_refuses_to_fabricate():
    response = client.post(
        "/predict",
        json={
            "serviceId": "SYN-WR-DOWN-0001",
            "serviceDate": "2026-12-14",
            "targetStationId": "st-dadar",
        },
    )
    assert response.status_code == 503
    body = response.json()
    assert body["predictionStatus"] == "unavailable"
    assert body["model"] is None
    assert "observed" in body["reason"].lower()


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
