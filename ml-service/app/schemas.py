"""Request and response schemas for the ML service contract."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class ObservedContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    previousStationDelayMinutes: float | None = Field(
        default=None,
        description="Observed delay at the previous station, if it was available before prediction time.",
    )


class PredictionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    serviceId: str = Field(min_length=1, max_length=120)
    serviceDate: date
    targetStationId: str = Field(min_length=1, max_length=120)
    observedContext: ObservedContext | None = None


class ModelInfo(BaseModel):
    name: str
    version: str
    trainingDataVersion: str | None = None


class UnavailableResponse(BaseModel):
    predictionStatus: str = "unavailable"
    reason: str
    model: ModelInfo | None = None
    limitations: list[str]
