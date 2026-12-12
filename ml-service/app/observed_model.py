"""Observed historical delay model loading and inference.

This module is deliberately separate from the simulation model. It only loads a
release whose ``dataType`` is ``observed`` and an artefact whose
``predictionStatus`` is ``observed_historical``. The response is always marked
``isSimulation: false`` and describes a retrospective historical estimate, not a
live prediction.
"""

from __future__ import annotations

import json
import os
from datetime import timedelta
from functools import lru_cache
from pathlib import Path

from .features import (
    OBSERVED_FEATURE_NAMES,
    FeatureError,
    build_context,
    feature_vector,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RELEASE_PATH = REPOSITORY_ROOT / "data/processed/observed_release.json"
DEFAULT_MODEL_PATH = REPOSITORY_ROOT / "ml-service/artifacts/observed_delay_model.json"

OBSERVED_NOTICE = (
    "RETROSPECTIVE HISTORICAL ESTIMATE. This estimate comes from a model trained on "
    "third-party observed Mumbai EMU data and evaluated on a later holdout. It is not a "
    "live prediction, an official railway record, or travel advice."
)


class ObservedError(ValueError):
    status_code = 503
    code = "OBSERVED_UNAVAILABLE"


class ObservedUnavailable(ObservedError):
    pass


class UnknownService(ObservedError):
    status_code = 404
    code = "UNKNOWN_SERVICE"


class StationNotOnService(ObservedError):
    status_code = 422
    code = "STATION_NOT_ON_SERVICE"


class UnsupportedServiceDate(ObservedError):
    status_code = 422
    code = "UNSUPPORTED_SERVICE_DATE"


class OriginNotPredictable(ObservedError):
    status_code = 422
    code = "ORIGIN_NOT_PREDICTABLE"


def _release_path() -> Path:
    configured = os.environ.get("YATRIQ_OBSERVED_RELEASE") or os.environ.get("YATRIQ_DATA_RELEASE")
    return Path(configured) if configured else DEFAULT_RELEASE_PATH


def _model_path() -> Path:
    return Path(os.environ.get("YATRIQ_OBSERVED_MODEL", DEFAULT_MODEL_PATH))


@lru_cache(maxsize=4)
def _load_json(path_string: str) -> dict | None:
    path = Path(path_string)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def reset_cache() -> None:
    _load_json.cache_clear()


def _load_model() -> dict | None:
    model = _load_json(str(_model_path()))
    if not isinstance(model, dict):
        return None
    required = {
        "releaseId",
        "holdoutReleaseId",
        "features",
        "intercept",
        "metrics",
        "modelName",
        "modelVersion",
        "predictionStatus",
    }
    if not required.issubset(model):
        return None
    if model.get("predictionStatus") != "observed_historical":
        return None
    if model.get("isSimulation") is not False:
        return None
    features = model.get("features") or []
    if [spec.get("name") for spec in features] != list(OBSERVED_FEATURE_NAMES):
        return None
    if model.get("releaseId") != model.get("holdoutReleaseId"):
        return None
    return model


def _load_release() -> dict | None:
    release = _load_json(str(_release_path()))
    if not isinstance(release, dict):
        return None
    if release.get("dataType") != "observed" or release.get("isSynthetic") is not False:
        return None
    if release.get("predictionMode") != "observed_historical":
        return None
    return release


def _model_summary(model: dict) -> dict:
    metrics = model.get("metrics") or {}
    return {
        "name": model.get("modelName"),
        "version": model.get("modelVersion"),
        "type": model.get("modelType"),
        "trainedAt": model.get("trainedAt"),
        "trainingReleaseId": model.get("trainingReleaseId"),
        "holdoutReleaseId": model.get("holdoutReleaseId"),
        "trainingDateRange": model.get("trainingDateRange"),
        "holdoutDateRange": model.get("holdoutDateRange"),
        "metrics": (metrics.get("model") or {}).get("test", {}),
        "baselines": {
            key: value.get("maeMinutes")
            for key, value in (metrics.get("baselines") or {}).items()
            if isinstance(value, dict)
        },
        "improvement": metrics.get("improvement", {}),
        "split": metrics.get("split", {}),
    }


def observed_status() -> dict:
    """Return observed-model availability without implying live data."""
    model = _load_model()
    if model is None:
        return {
            "available": False,
            "mode": "observed_historical",
            "isSimulation": False,
            "isSynthetic": False,
            "reason": (
                "No evaluated observed-model artefact is configured. Observed releases keep "
                "prediction disabled until a chronological holdout evaluation exists."
            ),
        }

    release = _load_release()
    if release is None:
        return {
            "available": False,
            "mode": "observed_historical",
            "isSimulation": False,
            "isSynthetic": False,
            "reason": (
                "The active data release is missing or is not a third-party observed release."
            ),
        }

    if model.get("releaseId") != release.get("releaseId"):
        return {
            "available": False,
            "mode": "observed_historical",
            "isSimulation": False,
            "isSynthetic": False,
            "reason": "The observed model was evaluated on a different holdout release.",
        }

    if release.get("predictionAvailable") is not True:
        return {
            "available": False,
            "mode": "observed_historical",
            "isSimulation": False,
            "isSynthetic": False,
            "reason": release.get("predictionUnavailableReason")
            or "This observed release has prediction disabled.",
        }

    return {
        "available": True,
        "mode": "observed_historical",
        "isSimulation": False,
        "isSynthetic": False,
        "releaseId": release.get("releaseId"),
        "target": model.get("target"),
        "model": _model_summary(model),
        "source": model.get("source"),
        "limitations": model.get("limitations", []),
        "notice": model.get("notice", OBSERVED_NOTICE),
    }


def _inputs() -> tuple[dict, dict]:
    status = observed_status()
    if not status["available"]:
        raise ObservedUnavailable(status.get("reason", "Observed prediction is unavailable."))
    model = _load_model()
    release = _load_release()
    if model is None or release is None:
        raise ObservedUnavailable("Observed model inputs could not be loaded.")
    return model, release


def _predict_delay(model: dict, features: list[float]) -> float:
    value = float(model["intercept"])
    for spec, feature in zip(model["features"], features):
        value += float(spec["coefficient"]) * (
            (float(feature) - float(spec["mean"])) / float(spec["scale"])
        )
    lower, upper = model.get("predictionClipMinutes", [0.0, 180.0])
    return min(float(upper), max(float(lower), value))


def _train_median(model: dict, train_number: str | None) -> tuple[float, str]:
    feature = model.get("trainMedianFeature") or {}
    medians = feature.get("trainMedians") or {}
    fallback = float(feature.get("globalTrainMedian", 0.0))
    if train_number and str(train_number) in medians:
        return float(medians[str(train_number)]), "train_median"
    return fallback, "global_median_fallback"


def predict_for_service(service_id: str, service_date: str, station_id: str) -> dict:
    model, release = _inputs()
    services = release.get("services", [])
    service = next((item for item in services if item.get("serviceId") == service_id), None)
    if service is None:
        raise UnknownService(f"Service '{service_id}' is not in the observed release.")
    if str(service.get("serviceDate")) != str(service_date):
        raise UnsupportedServiceDate(
            f"Service '{service_id}' is only available for {service.get('serviceDate')}."
        )

    events = sorted(service.get("events", []), key=lambda event: event["stationSequence"])
    event = next((item for item in events if item.get("stationId") == station_id), None)
    if event is None:
        raise StationNotOnService(
            f"Station '{station_id}' is not part of service '{service_id}'."
        )
    if not event.get("scheduledArrival"):
        raise OriginNotPredictable(
            "The origin station has no scheduled arrival and is not a prediction target."
        )

    try:
        context = build_context(service, events, station_id)
    except FeatureError as error:
        raise OriginNotPredictable(str(error)) from error

    train_median, median_source = _train_median(model, service.get("trainNumber"))
    features = feature_vector(context) + [train_median]
    delay = round(_predict_delay(model, features), 1)
    predicted_arrival = context["scheduledArrival"] + timedelta(minutes=delay)
    summary = _model_summary(model)

    return {
        "predictionStatus": "observed_historical",
        "mode": "observed_historical",
        "isSimulation": False,
        "isSynthetic": False,
        "isObserved": True,
        "releaseId": release.get("releaseId"),
        "target": {
            "serviceId": service_id,
            "trainNumber": service.get("trainNumber"),
            "serviceDate": service.get("serviceDate"),
            "stationId": station_id,
            "stationName": event.get("stationName"),
            "stationSequence": event.get("stationSequence"),
            "scheduledArrival": context["scheduledArrival"].isoformat(),
            "scheduledDeparture": (
                context["scheduledDeparture"].isoformat()
                if context["scheduledDeparture"] is not None
                else None
            ),
        },
        "prediction": {
            "delayMinutes": delay,
            "predictedArrival": predicted_arrival.isoformat(),
        },
        "model": {
            "name": summary["name"],
            "version": summary["version"],
            "type": summary["type"],
            "trainedAt": summary["trainedAt"],
            "trainingReleaseId": summary["trainingReleaseId"],
            "holdoutReleaseId": summary["holdoutReleaseId"],
            "trainingDateRange": summary["trainingDateRange"],
            "holdoutDateRange": summary["holdoutDateRange"],
            "metrics": summary["metrics"],
            "baselines": summary["baselines"],
            "improvement": summary["improvement"],
        },
        "features": {
            "trainMedianDelayMinutes": round(train_median, 3),
            "trainMedianSource": median_source,
        },
        "notice": model.get("notice", OBSERVED_NOTICE),
        "limitations": model.get("limitations", []),
    }
