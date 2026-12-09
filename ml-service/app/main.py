"""FastAPI inference contract for YATRIQ.

The service reports itself as not ready and refuses predictions because the
repository has no validated actual-running labels or evaluated model artefact.
Returning a fabricated estimate here would violate the project's data rules.
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .schemas import PredictionRequest

SERVICE_NAME = "yatriq-ml-service"
PREDICTION_BLOCKER = (
    "No validated observed actual-running data or evaluated model artefact is configured."
)
LIMITATIONS = [
    "Prototype research service; it is not an official railway system.",
    "Scheduled timetable values are not treated as actual observations.",
    "No live train position or operational data is available.",
]

app = FastAPI(
    title="YATRIQ ML Service",
    description="Delay-inference contract. Prediction stays disabled until observed labels and a model exist.",
    version="0.1.0",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": SERVICE_NAME, "timestamp": _now()}


@app.get("/ready")
def readiness() -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={
            "status": "not_ready",
            "ready": False,
            "reasons": [
                "No validated actual-running observations are configured.",
                "No evaluated delay model artefact is registered.",
            ],
            "checkedAt": _now(),
        },
    )


@app.get("/model")
def model_info() -> dict:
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
    }


@app.post("/predict")
def predict(_payload: PredictionRequest) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={
            "predictionStatus": "unavailable",
            "reason": PREDICTION_BLOCKER,
            "model": None,
            "limitations": LIMITATIONS,
        },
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
