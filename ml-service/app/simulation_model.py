"""Simulation-only delay model loading and inference.

The artefact is a small ridge regression trained on generated delay
observations. It is loaded only when the data release is the labelled
synthetic fixture. A real timetable release is never used for simulation
predictions.
"""

from __future__ import annotations

import json
import os
from datetime import timedelta
from functools import lru_cache
from pathlib import Path

from .features import FEATURE_NAMES, build_context, feature_vector

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RELEASE_PATH = REPOSITORY_ROOT / "data/processed/timetable_release.json"
DEFAULT_MODEL_PATH = REPOSITORY_ROOT / "ml-service/artifacts/simulation_delay_model.json"

SIMULATION_NOTICE = (
    "SIMULATION ONLY. This estimate comes from a model trained on generated delays. "
    "It is not a real Mumbai railway prediction, an observed delay, or operational advice."
)


class SimulationError(ValueError):
    status_code = 503
    code = "SIMULATION_UNAVAILABLE"


class SimulationUnavailable(SimulationError):
    pass


class UnknownService(SimulationError):
    status_code = 404
    code = "UNKNOWN_SERVICE"


class StationNotOnService(SimulationError):
    status_code = 422
    code = "STATION_NOT_ON_SERVICE"


class UnsupportedServiceDate(SimulationError):
    status_code = 422
    code = "UNSUPPORTED_SERVICE_DATE"


def _release_path() -> Path:
    return Path(os.environ.get("YATRIQ_DATA_RELEASE", DEFAULT_RELEASE_PATH))


def _model_path() -> Path:
    return Path(os.environ.get("YATRIQ_SIMULATION_MODEL", DEFAULT_MODEL_PATH))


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
    required = {"releaseId", "features", "intercept", "metrics", "modelName", "modelVersion"}
    if not required.issubset(model):
        return None
    if model.get("isSimulation") is not True:
        return None
    features = model.get("features", [])
    if len(features) != len(FEATURE_NAMES):
        return None
    if [spec.get("name") for spec in features] != list(FEATURE_NAMES):
        return None
    return model


def _load_release() -> dict | None:
    release = _load_json(str(_release_path()))
    if not isinstance(release, dict):
        return None
    if release.get("isSynthetic") is not True:
        return None
    if release.get("dataType") != "synthetic_scheduled":
        return None
    return release


def simulation_status() -> dict:
    """Return the simulation model's status without ever implying real prediction."""
    model = _load_model()
    if model is None:
        return {
            "available": False,
            "mode": "simulation",
            "isSimulation": True,
            "reason": "No simulation model artefact is configured.",
        }

    release = _load_release()
    if release is None:
        return {
            "available": False,
            "mode": "simulation",
            "isSimulation": True,
            "reason": (
                "The active data release is missing or is not the labelled synthetic fixture. "
                "Simulation predictions are disabled for real timetable releases."
            ),
        }

    if model.get("releaseId") != release.get("releaseId"):
        return {
            "available": False,
            "mode": "simulation",
            "isSimulation": True,
            "reason": "The simulation model was trained for a different release.",
        }

    evaluation = model.get("metrics", {})
    test_metrics = evaluation.get("model", {}).get("test", {})
    baselines = evaluation.get("baselines", {})
    return {
        "available": True,
        "mode": "simulation",
        "isSimulation": True,
        "releaseId": release.get("releaseId"),
        "simulationId": model.get("trainingDataVersion"),
        "target": model.get("target"),
        "model": {
            "name": model.get("modelName"),
            "version": model.get("modelVersion"),
            "type": model.get("modelType"),
            "trainedAt": model.get("trainedAt"),
            "trainingDataVersion": model.get("trainingDataVersion"),
        },
        "metrics": test_metrics,
        "baselines": {
            "zeroDelayMaeMinutes": baselines.get("zeroDelay", {}).get("maeMinutes"),
            "globalMedianMaeMinutes": baselines.get("globalMedian", {}).get("maeMinutes"),
            "stationPeakMedianMaeMinutes": baselines.get("stationPeakMedian", {}).get("maeMinutes"),
        },
        "split": evaluation.get("split", {}),
        "limitations": model.get("limitations", []),
        "notice": model.get("notice", SIMULATION_NOTICE),
    }


def _simulation_inputs() -> tuple[dict, dict]:
    status = simulation_status()
    if not status["available"]:
        raise SimulationUnavailable(status.get("reason", "Simulation prediction is unavailable."))
    model = _load_model()
    release = _load_release()
    if model is None or release is None:
        raise SimulationUnavailable("Simulation inputs could not be loaded.")
    return model, release


def _predict_delay(model: dict, features: list[float]) -> float:
    value = float(model["intercept"])
    for spec, feature in zip(model["features"], features):
        value += float(spec["coefficient"]) * (
            (float(feature) - float(spec["mean"])) / float(spec["scale"])
        )
    lower, upper = model.get("predictionClipMinutes", [-2.0, 45.0])
    return min(float(upper), max(float(lower), value))


def predict_for_service(service_id: str, service_date: str, station_id: str) -> dict:
    model, release = _simulation_inputs()
    services = release.get("services", [])
    service = next((item for item in services if item.get("serviceId") == service_id), None)
    if service is None:
        raise UnknownService(f"Service '{service_id}' is not in the synthetic release.")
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

    context = build_context(service, events, station_id)
    delay = round(_predict_delay(model, feature_vector(context)), 1)
    predicted_arrival = context["scheduledArrival"] + timedelta(minutes=delay)
    test_metrics = model.get("metrics", {}).get("model", {}).get("test", {})
    baselines = model.get("metrics", {}).get("baselines", {})

    return {
        "predictionStatus": "simulation",
        "mode": "simulation",
        "isSimulation": True,
        "isSynthetic": True,
        "releaseId": release.get("releaseId"),
        "simulationId": model.get("trainingDataVersion"),
        "target": {
            "serviceId": service_id,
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
            "name": model.get("modelName"),
            "version": model.get("modelVersion"),
            "type": model.get("modelType"),
            "trainedAt": model.get("trainedAt"),
            "trainingDataVersion": model.get("trainingDataVersion"),
            "metrics": {
                "maeMinutes": test_metrics.get("maeMinutes"),
                "rmseMinutes": test_metrics.get("rmseMinutes"),
                "sampleCount": test_metrics.get("sampleCount"),
            },
        },
        "baselines": {
            "zeroDelayMaeMinutes": baselines.get("zeroDelay", {}).get("maeMinutes"),
            "globalMedianMaeMinutes": baselines.get("globalMedian", {}).get("maeMinutes"),
            "stationPeakMedianMaeMinutes": baselines.get("stationPeakMedian", {}).get("maeMinutes"),
        },
        "notice": model.get("notice", SIMULATION_NOTICE),
        "limitations": model.get("limitations", []),
    }
