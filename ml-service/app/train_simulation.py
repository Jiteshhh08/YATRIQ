"""Train a dependency-free ridge regression on simulated delay observations.

The model is intentionally small and transparent. It uses only scheduled
features, and every metric in the artefact is measured on a train-run-aware
holdout. It is a simulation artefact: it is not evidence of real-world delay
prediction accuracy.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Iterable, Mapping, Sequence

from .features import FEATURE_NAMES, feature_row_from_observation

MODEL_NAME = "simulation-ridge-delay"
MODEL_VERSION = "1.0.0"
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OBSERVATIONS = REPOSITORY_ROOT / "data/simulation/delay_observations.json"
DEFAULT_OUTPUT = REPOSITORY_ROOT / "ml-service/artifacts/simulation_delay_model.json"
DEFAULT_REPORT = REPOSITORY_ROOT / "ml-service/artifacts/simulation_delay_report.json"
DEFAULT_LAMBDA = 1.0
TRAIN_FRACTION = 0.7
PREDICTION_MIN = -2.0
PREDICTION_MAX = 45.0

LIMITATIONS = [
    "Trained on simulated delays, not observed railway performance.",
    "The simulation's assumptions were chosen for pipeline testing and are not estimated from Mumbai operations.",
    "Metrics describe recovery of the simulation only and must not be cited as real-world accuracy.",
    "The model uses scheduled timetable features only; it does not use live positions, signalling, or weather.",
    "The demo covers one synthetic corridor and one generated service day.",
]


class TrainingError(ValueError):
    """Raised when the simulation data cannot support training."""


def load_observations(path: Path) -> list[dict]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, dict) and "observations" in payload:
        payload = payload["observations"]
    if not isinstance(payload, list) or not payload:
        raise TrainingError("observation file must contain a non-empty JSON array")
    for row in payload:
        if row.get("dataType") != "synthetic_simulated" or row.get("isSimulation") is not True:
            raise TrainingError(
                "refusing to train: every row must be a labelled synthetic simulation"
            )
        if row.get("arrivalDelayMinutes") is None:
            raise TrainingError("every observation needs arrivalDelayMinutes")
    return payload


def _solve(matrix: list[list[float]], vector: list[float]) -> list[float]:
    """Solve a small dense linear system with partial pivoting."""
    size = len(vector)
    augmented = [row[:] + [vector[index]] for index, row in enumerate(matrix)]
    for column in range(size):
        pivot = max(range(column, size), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot][column]) < 1e-12:
            raise TrainingError("singular normal equations; try a larger ridge penalty")
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        pivot_value = augmented[column][column]
        for index in range(column, size + 1):
            augmented[column][index] /= pivot_value
        for row in range(size):
            if row == column:
                continue
            factor = augmented[row][column]
            if factor == 0.0:
                continue
            for index in range(column, size + 1):
                augmented[row][index] -= factor * augmented[column][index]
    return [augmented[row][size] for row in range(size)]


def fit_ridge(rows: Sequence[Mapping], penalty: float = DEFAULT_LAMBDA) -> dict:
    features = [feature_row_from_observation(row) for row in rows]
    targets = [float(row["arrivalDelayMinutes"]) for row in rows]
    count = len(features)
    width = len(FEATURE_NAMES)
    means = [sum(row[index] for row in features) / count for index in range(width)]
    scales = []
    for index in range(width):
        variance = sum((row[index] - means[index]) ** 2 for row in features) / count
        scales.append(math.sqrt(variance) or 1.0)

    standardised = [
        [(row[index] - means[index]) / scales[index] for index in range(width)]
        for row in features
    ]
    target_mean = sum(targets) / count
    centred = [target - target_mean for target in targets]

    matrix = [[0.0] * width for _ in range(width)]
    for row in standardised:
        for left in range(width):
            if row[left] == 0.0:
                continue
            for right in range(width):
                matrix[left][right] += row[left] * row[right]
    for index in range(width):
        matrix[index][index] += penalty

    vector = [0.0] * width
    for row, target in zip(standardised, centred):
        for index in range(width):
            vector[index] += row[index] * target

    coefficients = _solve(matrix, vector)
    return {
        "featureNames": list(FEATURE_NAMES),
        "means": means,
        "scales": scales,
        "coefficients": coefficients,
        "intercept": target_mean,
        "penalty": penalty,
        "targetMin": min(targets),
        "targetMax": max(targets),
    }


def predict(model: Mapping, features: Sequence[float]) -> float:
    value = model["intercept"]
    for coefficient, mean, scale, feature in zip(
        model["coefficients"], model["means"], model["scales"], features
    ):
        value += coefficient * ((feature - mean) / scale)
    return min(PREDICTION_MAX, max(PREDICTION_MIN, value))


def _metrics(actual: Sequence[float], predicted: Sequence[float]) -> dict:
    if not actual:
        raise TrainingError("cannot compute metrics on an empty sample")
    errors = [estimate - truth for estimate, truth in zip(predicted, actual)]
    absolute = [abs(error) for error in errors]
    return {
        "sampleCount": len(actual),
        "maeMinutes": round(statistics.fmean(absolute), 3),
        "rmseMinutes": round(math.sqrt(statistics.fmean(error**2 for error in errors)), 3),
        "medianAbsoluteErrorMinutes": round(statistics.median(absolute), 3),
        "meanSignedErrorMinutes": round(statistics.fmean(errors), 3),
        "p90AbsoluteErrorMinutes": round(
            sorted(absolute)[min(len(absolute) - 1, math.ceil(0.9 * len(absolute)) - 1)],
            3,
        ),
    }


def _split_services(observations: Sequence[Mapping]) -> tuple[list[str], list[str]]:
    first_by_service: dict[str, str] = {}
    for row in observations:
        current = first_by_service.get(row["serviceId"])
        if current is None or row["scheduledArrival"] < current:
            first_by_service[row["serviceId"]] = row["scheduledArrival"]
    ordered = sorted(first_by_service, key=lambda service_id: first_by_service[service_id])
    cut = max(1, min(len(ordered) - 1, int(round(len(ordered) * TRAIN_FRACTION))))
    return ordered[:cut], ordered[cut:]


def train(
    observations: Sequence[Mapping],
    *,
    trained_at: str,
    penalty: float = DEFAULT_LAMBDA,
) -> tuple[dict, dict]:
    train_services, test_services = _split_services(observations)
    train_set = [row for row in observations if row["serviceId"] in set(train_services)]
    test_set = [row for row in observations if row["serviceId"] in set(test_services)]
    if not train_set or not test_set:
        raise TrainingError("train/test split produced an empty partition")

    model = fit_ridge(train_set, penalty=penalty)
    train_actual = [float(row["arrivalDelayMinutes"]) for row in train_set]
    test_actual = [float(row["arrivalDelayMinutes"]) for row in test_set]
    train_predictions = [
        predict(model, feature_row_from_observation(row)) for row in train_set
    ]
    test_predictions = [predict(model, feature_row_from_observation(row)) for row in test_set]

    zero_predictions = [0.0] * len(test_set)
    global_median = statistics.median(train_actual)
    median_predictions = [global_median] * len(test_set)
    bucket = defaultdict(list)
    for row in train_set:
        bucket[(row["direction"], bool(row["isPeak"]), row["stationSequence"])].append(
            float(row["arrivalDelayMinutes"])
        )
    bucket_predictions = [
        statistics.median(
            bucket.get(
                (row["direction"], bool(row["isPeak"]), row["stationSequence"]),
                train_actual,
            )
        )
        for row in test_set
    ]

    evaluation = {
        "split": {
            "strategy": "chronological by scheduled first arrival, grouped by service",
            "trainFraction": TRAIN_FRACTION,
            "trainServiceCount": len(train_services),
            "testServiceCount": len(test_services),
            "trainSampleCount": len(train_set),
            "testSampleCount": len(test_set),
            "trainDateRange": {
                "from": min(row["scheduledArrival"] for row in train_set),
                "to": max(row["scheduledArrival"] for row in train_set),
            },
            "testDateRange": {
                "from": min(row["scheduledArrival"] for row in test_set),
                "to": max(row["scheduledArrival"] for row in test_set),
            },
        },
        "model": {
            "train": _metrics(train_actual, train_predictions),
            "test": _metrics(test_actual, test_predictions),
        },
        "baselines": {
            "zeroDelay": _metrics(test_actual, zero_predictions),
            "globalMedian": _metrics(test_actual, median_predictions),
            "stationPeakMedian": _metrics(test_actual, bucket_predictions),
        },
        "coverage": {
            "predictionMinMinutes": PREDICTION_MIN,
            "predictionMaxMinutes": PREDICTION_MAX,
            "trainingTargetMinMinutes": min(train_actual),
            "trainingTargetMaxMinutes": max(train_actual),
        },
    }

    model_score = evaluation["model"]["test"]["maeMinutes"]
    baseline_score = evaluation["baselines"]["zeroDelay"]["maeMinutes"]
    if model_score >= baseline_score:
        raise TrainingError(
            "simulation model did not beat the zero-delay baseline "
            f"({model_score:.3f} vs {baseline_score:.3f} minutes MAE)"
        )

    metadata = {
        "modelName": MODEL_NAME,
        "modelVersion": MODEL_VERSION,
        "modelType": "ridge_regression",
        "predictionStatus": "simulation",
        "isSimulation": True,
        "isSynthetic": True,
        "trainedAt": trained_at,
        "trainingDataVersion": observations[0]["simulationId"],
        "releaseId": observations[0].get("releaseId"),
        "target": "arrivalDelayMinutes",
        "targetDefinition": "actualArrival - scheduledArrival at the target station",
        "features": [
            {
                "name": name,
                "mean": round(mean, 6),
                "scale": round(scale, 6),
                "coefficient": round(coefficient, 6),
            }
            for name, mean, scale, coefficient in zip(
                FEATURE_NAMES, model["means"], model["scales"], model["coefficients"]
            )
        ],
        "intercept": round(model["intercept"], 6),
        "penalty": penalty,
        "predictionClipMinutes": [PREDICTION_MIN, PREDICTION_MAX],
        "metrics": evaluation,
        "limitations": list(LIMITATIONS),
        "notice": (
            "SIMULATION ONLY. This model was trained on generated delays to demonstrate "
            "the pipeline. Its metrics are not real Mumbai railway performance."
        ),
    }
    return metadata, evaluation


def write_training_outputs(
    observations_path: Path,
    output_path: Path,
    report_path: Path,
    *,
    trained_at: str | None = None,
    penalty: float = DEFAULT_LAMBDA,
) -> tuple[dict, dict]:
    observations = load_observations(observations_path)
    trained_at = trained_at or datetime.now().astimezone().isoformat()
    artifact, report = train(observations, trained_at=trained_at, penalty=penalty)

    observations_meta_path = observations_path.parent / "metadata.json"
    if observations_meta_path.exists():
        simulation_metadata = json.loads(observations_meta_path.read_text(encoding="utf-8"))
        artifact["simulationMetadata"] = {
            "simulationId": simulation_metadata.get("simulationId"),
            "releaseId": simulation_metadata.get("releaseId"),
            "releaseChecksum": simulation_metadata.get("releaseChecksum"),
            "seed": simulation_metadata.get("seed"),
            "generatedAt": simulation_metadata.get("generatedAt"),
            "parameters": simulation_metadata.get("parameters"),
            "delaySummary": simulation_metadata.get("delaySummary"),
        }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(artifact, indent=2, ensure_ascii=False), encoding="utf-8")
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return artifact, report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Train the simulation-only delay model on labelled simulated observations."
    )
    parser.add_argument("--observations", type=Path, default=DEFAULT_OBSERVATIONS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--trained-at", default=None)
    parser.add_argument("--penalty", type=float, default=DEFAULT_LAMBDA)
    args = parser.parse_args(argv)

    try:
        artifact, report = write_training_outputs(
            args.observations,
            args.output,
            args.report,
            trained_at=args.trained_at,
            penalty=args.penalty,
        )
    except (OSError, json.JSONDecodeError, TrainingError) as error:
        print(f"ERROR: {error}")
        return 1

    test = report["model"]["test"]
    zero = report["baselines"]["zeroDelay"]
    print(
        f"Trained {artifact['modelName']} {artifact['modelVersion']} on "
        f"{report['split']['trainSampleCount']} rows; held out "
        f"{report['split']['testSampleCount']} rows from "
        f"{report['split']['testServiceCount']} services."
    )
    print(
        f"Simulation test MAE {test['maeMinutes']:.2f} min, "
        f"RMSE {test['rmseMinutes']:.2f} min; zero-delay MAE "
        f"{zero['maeMinutes']:.2f} min."
    )
    print("SIMULATION ONLY: metrics are not real Mumbai railway performance.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
