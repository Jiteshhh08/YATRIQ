"""FastAPI inference contract for YATRIQ.

Three data states are kept strictly separate:

* A third-party *observed* historical release can be scored by an evaluated
  observed model. Responses are marked ``mode: observed_historical`` and are
  explicitly retrospective, not live.
* A *simulation-only* ridge model is exposed for the labelled synthetic fixture.
  Its responses are always marked ``isSimulation: true``.
* Real scheduled releases have no prediction. They return HTTP 503 rather than
  substituting scheduled times for observations.

The service never routes an observed release to the simulation model, or a
synthetic release to the observed model.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .observed_model import (
    ObservedError,
    observed_status,
    predict_for_service as predict_observed_service,
)
from .schemas import PredictionRequest
from .simulation_model import (
    SimulationError,
    predict_for_service as predict_simulation_service,
    simulation_status,
)

SERVICE_NAME = "yatriq-ml-service"
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RELEASE_PATH = REPOSITORY_ROOT / "data/processed/timetable_release.json"
PREDICTION_BLOCKER = (
    "No validated observed actual-running data or evaluated real model artefact is configured."
)
LIMITATIONS = [
    "Prototype research service; it is not an official railway system.",
    "Scheduled timetable values are not treated as actual observations.",
    "No live train position or operational data is available.",
]

app = FastAPI(
    title="YATRIQ ML Service",
    description=(
        "Delay-inference contract. Observed prediction is available only for an evaluated "
        "third-party historical holdout. A clearly labelled simulation-only model remains "
        "available for the synthetic demo release. Real scheduled releases stay unavailable."
    ),
    version="0.3.0",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _active_release() -> dict | None:
    path = Path(os.environ.get("YATRIQ_DATA_RELEASE", DEFAULT_RELEASE_PATH))
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _active_mode() -> str:
    release = _active_release()
    if not release:
        return "none"
    if release.get("dataType") == "observed":
        return "observed_historical"
    if release.get("isSynthetic") is True:
        return "simulation"
    return "scheduled"


@app.get("/health")
def health() -> dict:
    simulation = simulation_status()
    observed = observed_status()
    return {
        "status": "ok",
        "service": SERVICE_NAME,
        "timestamp": _now(),
        "activeMode": _active_mode(),
        "simulationAvailable": simulation["available"],
        "observedAvailable": observed["available"],
    }


@app.get("/ready")
def readiness() -> JSONResponse:
    observed = observed_status()
    simulation = simulation_status()
    active = _active_mode()

    if active == "observed_historical":
        if observed["available"]:
            return JSONResponse(
                status_code=200,
                content={
                    "status": "ready",
                    "ready": True,
                    "mode": "observed_historical",
                    "reasons": [],
                    "observedMode": observed["mode"],
                    "simulationReady": simulation["available"],
                    "checkedAt": _now(),
                },
            )
        return JSONResponse(
            status_code=503,
            content={
                "status": "not_ready",
                "ready": False,
                "mode": "observed_historical",
                "reasons": [
                    observed.get("reason")
                    or "No evaluated observed model artefact is registered.",
                ],
                "simulationReady": simulation["available"],
                "checkedAt": _now(),
            },
        )

    if active == "simulation":
        if simulation["available"]:
            return JSONResponse(
                status_code=200,
                content={
                    "status": "ready",
                    "ready": True,
                    "mode": "simulation",
                    "reasons": [],
                    "observedReady": observed["available"],
                    "checkedAt": _now(),
                },
            )
        return JSONResponse(
            status_code=503,
            content={
                "status": "not_ready",
                "ready": False,
                "mode": "simulation",
                "reasons": [simulation.get("reason") or "No simulation model artefact is registered."],
                "observedReady": observed["available"],
                "checkedAt": _now(),
            },
        )

    return JSONResponse(
        status_code=503,
        content={
            "status": "not_ready",
            "ready": False,
            "mode": active,
            "reasons": [
                PREDICTION_BLOCKER,
                "Real scheduled releases stay unavailable without observed labels and a model.",
            ],
            "simulationReady": simulation["available"],
            "observedReady": observed["available"],
            "checkedAt": _now(),
        },
    )


@app.get("/model")
def model_info() -> dict:
    observed = observed_status()
    simulation = simulation_status()
    active = _active_mode()

    if active == "observed_historical" and observed["available"]:
        return {
            "predictionAvailable": True,
            "predictionStatus": "observed_historical",
            "mode": "observed_historical",
            "model": observed.get("model"),
            "reason": None,
            "limitations": observed.get("limitations", []),
            "simulation": simulation,
            "observed": observed,
        }

    if active == "simulation" and simulation["available"]:
        return {
            "predictionAvailable": True,
            "predictionStatus": "simulation",
            "mode": "simulation",
            "model": simulation.get("model"),
            "reason": None,
            "limitations": simulation.get("limitations", []),
            "simulation": simulation,
            "observed": observed,
        }

    reason = (
        observed.get("reason")
        if active == "observed_historical"
        else simulation.get("reason")
        if active == "simulation"
        else PREDICTION_BLOCKER
    )
    return {
        "predictionAvailable": False,
        "mode": active,
        "model": None,
        "reason": reason or PREDICTION_BLOCKER,
        "requiredInputs": [
            "serviceId",
            "serviceDate",
            "targetStationId",
            "scheduled arrival time",
            "features known at prediction time",
        ],
        "limitations": LIMITATIONS,
        "simulation": simulation,
        "observed": observed,
    }


@app.get("/simulation")
def simulation_info() -> dict:
    return simulation_status()


@app.get("/observed")
def observed_info() -> dict:
    return observed_status()


@app.post("/predict")
def predict(payload: PredictionRequest) -> JSONResponse:
    mode = _active_mode()
    if mode == "observed_historical":
        result = predict_observed_service(
            payload.serviceId,
            str(payload.serviceDate),
            payload.targetStationId,
        )
        return JSONResponse(status_code=200, content=result)

    if mode == "simulation":
        status = simulation_status()
        if not status["available"]:
            return JSONResponse(
                status_code=503,
                content={
                    "predictionStatus": "unavailable",
                    "reason": status.get("reason", PREDICTION_BLOCKER),
                    "model": None,
                    "limitations": LIMITATIONS,
                    "simulation": status,
                },
            )
        result = predict_simulation_service(
            payload.serviceId,
            str(payload.serviceDate),
            payload.targetStationId,
        )
        return JSONResponse(status_code=200, content=result)

    return JSONResponse(
        status_code=503,
        content={
            "predictionStatus": "unavailable",
            "reason": (
                "The active data release is a scheduled timetable without observed labels. "
                "No delay estimate is produced."
            ),
            "model": None,
            "limitations": LIMITATIONS,
            "simulation": simulation_status(),
            "observed": observed_status(),
        },
    )


@app.exception_handler(ObservedError)
async def observed_error_handler(_request: Request, exc: ObservedError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": str(exc)}},
    )


@app.exception_handler(SimulationError)
async def simulation_error_handler(_request: Request, exc: SimulationError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": str(exc)}},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "INVALID_REQUEST",
                "message": "Request validation failed.",
                "details": jsonable_encoder(exc.errors()),
            }
        },
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = "NOT_FOUND" if exc.status_code == 404 else "HTTP_ERROR"
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": code, "message": str(exc.detail)}},
    )
