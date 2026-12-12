"""FastAPI inference contract for YATRIQ.

Two prediction modes are kept strictly separate:

* Real-world delay prediction remains disabled because the repository has no
  validated actual-running labels or evaluated real model artefact.
* A simulation-only ridge model is exposed for the labelled synthetic fixture.
  Its responses are always marked ``isSimulation: true`` and must never be
  presented as observed or real Mumbai performance.
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .schemas import PredictionRequest
from .simulation_model import (
    SimulationError,
    predict_for_service,
    simulation_status,
)

SERVICE_NAME = "yatriq-ml-service"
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
        "Delay-inference contract. Real prediction stays disabled until observed labels "
        "and a model exist. A clearly labelled simulation-only model is available for the "
        "synthetic demo release."
    ),
    version="0.2.0",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@app.get("/health")
def health() -> dict:
    status = simulation_status()
    return {
        "status": "ok",
        "service": SERVICE_NAME,
        "timestamp": _now(),
        "simulationAvailable": status["available"],
    }


@app.get("/ready")
def readiness() -> JSONResponse:
    status = simulation_status()
    return JSONResponse(
        status_code=503,
        content={
            "status": "not_ready",
            "ready": False,
            "reasons": [
                "No validated actual-running observations are configured.",
                "No evaluated real-world delay model artefact is registered.",
            ],
            "simulationReady": status["available"],
            "simulationMode": status["mode"],
            "checkedAt": _now(),
        },
    )


@app.get("/model")
def model_info() -> dict:
    status = simulation_status()
    return {
        "predictionAvailable": False,
        "model": None,
        "reason": PREDICTION_BLOCKER,
        "requiredInputs": [
            "serviceId",
            "serviceDate",
            "targetStationId",
            "scheduled arrival time",
            "features known at prediction time",
        ],
        "limitations": LIMITATIONS,
        "simulation": status,
    }


@app.get("/simulation")
def simulation_info() -> dict:
    return simulation_status()


@app.post("/predict")
def predict(payload: PredictionRequest) -> JSONResponse:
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

    result = predict_for_service(
        payload.serviceId,
        str(payload.serviceDate),
        payload.targetStationId,
    )
    return JSONResponse(status_code=200, content=result)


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
