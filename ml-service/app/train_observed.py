"""Train and honestly evaluate an observed-data delay model.

The training data is a third-party historical holdout: the model is fitted on
service dates up to 2026-08-22 and evaluated only on 2026-08-23 to 2026-08-31.
No scheduled time is treated as an actual observation, and the holdout release
is never used for fitting.

The estimator is a dependency-free L1 (median) regression fitted with iteratively
reweighted least squares and a small ridge penalty. It is compared against
zero-delay, global-median, and station/peak-median baselines on the same
chronological holdout. The artefact is written only when the model beats the
station/peak baseline on MAE (unless explicitly disabled for a unit test).

The artefact is local-only because the underlying dataset is GPL-3.0 and its
redistribution terms are unresolved.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Iterable, Mapping, Sequence

from .features import (
    OBSERVED_FEATURE_NAMES,
    feature_row_from_observation,
)

MODEL_NAME = "observed-median-delay"
MODEL_VERSION = "1.0.0"
MODEL_TYPE = "median_regression_irls"
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TRAIN_OBSERVATIONS = REPOSITORY_ROOT / "data/processed/observed_train_observations.json"
DEFAULT_HOLDOUT_OBSERVATIONS = REPOSITORY_ROOT / "data/processed/observed_delay_observations.json"
DEFAULT_OUTPUT = REPOSITORY_ROOT / "ml-service/artifacts/observed_delay_model.json"
DEFAULT_REPORT = REPOSITORY_ROOT / "ml-service/artifacts/observed_delay_report.json"

TRAIN_DATE_FROM = date(2026, 1, 1)
TRAIN_DATE_TO = date(2026, 8, 22)
HOLDOUT_DATE_FROM = date(2026, 8, 23)
HOLDOUT_DATE_TO = date(2026, 8, 31)

PENALTY = 1.0
IRLS_ITERATIONS = 6
IRLS_RESIDUAL_FLOOR = 0.75
PREDICTION_MIN = 0.0
PREDICTION_MAX = 180.0
MIN_TRAIN_MEDIAN_SAMPLES = 3
MIN_TRAIN_ROWS = 200

SOURCE_ID = "whereismytrain-hf-indian-railways-runs"
SOURCE_URL = "https://huggingface.co/datasets/yadavsaurabh/indian-railways-runs"

LIMITATIONS = [
    "Trained on third-party observed data harvested from the public live_status cache behind "
    "whereismytrain.in; not official Indian Railways data and not a live feed.",
    "Only stops with reported == 1 are training labels. Coverage is uneven and systematically "
    "lower at quiet stations, so the holdout is not a random sample of all corridor arrivals.",
    "The target is max(0, actual arrival - scheduled arrival) because the source reports 0 for "
    "both on-time and early arrivals.",
    "The model uses scheduled timetable features plus the train's own historical median delay. "
    "It does not use live positions, signalling, weather, or incident data.",
    "Metrics are a retrospective backtest on one nine-day holdout. They are not a guarantee of "
    "future accuracy and do not describe a prediction interval.",
    "The margin over the station/peak median baseline is small; the model is a modest improvement, "
    "not a solved problem.",
    "No signalling, train-control, or railway-infrastructure integration is used or implied.",
    "The source dataset is GPL-3.0. Raw data, derived observations, and this artefact are kept "
    "out of the repository pending a redistribution decision.",
]


class TrainingError(ValueError):
    """Raised when the observed data cannot support an honest model."""


def _parse_date(value: str) -> date:
    return date.fromisoformat(str(value))


def load_observations(path: Path, *, expected_from: date, expected_to: date) -> list[dict]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, dict) and "observations" in payload:
        payload = payload["observations"]
    if not isinstance(payload, list) or not payload:
        raise TrainingError(f"{path} must contain a non-empty JSON array of observations")
    for row in payload:
        if row.get("dataType") != "observed" or row.get("isSimulation") is not False:
            raise TrainingError(
                "refusing to train: every row must be labelled observed and must not be simulated"
            )
        if row.get("arrivalDelayMinutes") is None:
            raise TrainingError("every observation needs arrivalDelayMinutes")
        service_date = _parse_date(row["serviceDate"])
        if not (expected_from <= service_date <= expected_to):
            raise TrainingError(
                f"observation {row.get('serviceId')} on {row['serviceDate']} is outside "
                f"{expected_from}..{expected_to}"
            )
    return payload


def _date_ranges(rows: Sequence[Mapping]) -> dict:
    dates = sorted({row["serviceDate"] for row in rows})
    return {"from": dates[0], "to": dates[-1], "dateCount": len(dates)}


def _train_window(row: Mapping) -> bool:
    return TRAIN_DATE_FROM <= _parse_date(row["serviceDate"]) <= TRAIN_DATE_TO


def _holdout_window(row: Mapping) -> bool:
    return HOLDOUT_DATE_FROM <= _parse_date(row["serviceDate"]) <= HOLDOUT_DATE_TO


def _feature_base(row: Mapping) -> list[float]:
    return feature_row_from_observation(row)


def _train_medians(rows: Sequence[Mapping]) -> tuple[dict[str, float], float, dict[str, int]]:
    grouped: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        grouped[str(row["trainNumber"])].append(float(row["arrivalDelayMinutes"]))
    global_median = statistics.median(float(row["arrivalDelayMinutes"]) for row in rows)
    medians: dict[str, float] = {}
    counts: dict[str, int] = {}
    for train_number, values in grouped.items():
        counts[train_number] = len(values)
        medians[train_number] = (
            statistics.median(values) if len(values) >= MIN_TRAIN_MEDIAN_SAMPLES else global_median
        )
    return medians, global_median, counts


def _loo_train_median_feature(
    rows: Sequence[Mapping], global_median: float
) -> list[float]:
    """Return a leave-one-out train-median feature for every training row.

    A row's own delay is excluded from its feature. Trains with fewer than
    ``MIN_TRAIN_MEDIAN_SAMPLES`` other rows fall back to the global median, so
    the feature cannot memorise a single row.
    """
    grouped: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        grouped[str(row["trainNumber"])].append(float(row["arrivalDelayMinutes"]))
    features: list[float] = []
    for row in rows:
        values = grouped[str(row["trainNumber"])]
        others = list(values)
        own = float(row["arrivalDelayMinutes"])
        # Remove one occurrence of this row's value.
        for index, value in enumerate(others):
            if value == own:
                del others[index]
                break
        features.append(
            statistics.median(others) if len(others) >= MIN_TRAIN_MEDIAN_SAMPLES else global_median
        )
    return features


def _solve(matrix: list[list[float]], vector: list[float]) -> list[float]:
    size = len(vector)
    augmented = [row[:] + [vector[index]] for index, row in enumerate(matrix)]
    for column in range(size):
        pivot = max(range(column, size), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot][column]) < 1e-12:
            raise TrainingError("singular normal equations; increase the ridge penalty")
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


def _fit_weighted_ridge(
    features: Sequence[Sequence[float]],
    targets: Sequence[float],
    *,
    penalty: float,
    weights: Sequence[float] | None = None,
) -> dict:
    count = len(features)
    width = len(features[0])
    means = [sum(row[index] for row in features) / count for index in range(width)]
    scales = []
    for index in range(width):
        variance = sum((row[index] - means[index]) ** 2 for row in features) / count
        scales.append(math.sqrt(variance) or 1.0)
    standardised = [
        [(row[index] - means[index]) / scales[index] for index in range(width)]
        for row in features
    ]
    if weights is None:
        weights = [1.0] * count
    weight_sum = sum(weights)
    intercept = sum(weight * target for weight, target in zip(weights, targets)) / weight_sum

    matrix = [[0.0] * width for _ in range(width)]
    for row, weight in zip(standardised, weights):
        for left in range(width):
            if row[left] == 0.0:
                continue
            for right in range(width):
                matrix[left][right] += weight * row[left] * row[right]
    for index in range(width):
        matrix[index][index] += penalty

    vector = [0.0] * width
    for row, target, weight in zip(standardised, targets, weights):
        centred = target - intercept
        for index in range(width):
            vector[index] += weight * row[index] * centred

    return {
        "means": means,
        "scales": scales,
        "coefficients": _solve(matrix, vector),
        "intercept": intercept,
    }


def _predict_raw(model: Mapping, features: Sequence[float], *, lower: float, upper: float) -> float:
    value = float(model["intercept"])
    for coefficient, mean, scale, feature in zip(
        model["coefficients"], model["means"], model["scales"], features
    ):
        value += coefficient * ((feature - mean) / scale)
    return min(upper, max(lower, value))


def _predict(model: Mapping, features: Sequence[float]) -> float:
    return _predict_raw(model, features, lower=PREDICTION_MIN, upper=PREDICTION_MAX)


def fit_observed_model(
    rows: Sequence[Mapping],
    *,
    penalty: float = PENALTY,
    iterations: int = IRLS_ITERATIONS,
) -> dict:
    if len(rows) < MIN_TRAIN_ROWS:
        raise TrainingError(
            f"need at least {MIN_TRAIN_ROWS} training observations, found {len(rows)}"
        )
    medians, global_median, _counts = _train_medians(rows)
    loo_features = _loo_train_median_feature(rows, global_median)
    features = [row + [loo] for row, loo in zip((_feature_base(item) for item in rows), loo_features)]
    targets = [float(row["arrivalDelayMinutes"]) for row in rows]

    model = _fit_weighted_ridge(features, targets, penalty=penalty)
    for _iteration in range(iterations):
        weights = []
        for row, target in zip(features, targets):
            residual = _predict_raw(model, row, lower=-50.0, upper=240.0) - target
            weights.append(1.0 / max(abs(residual), IRLS_RESIDUAL_FLOOR))
        model = _fit_weighted_ridge(features, targets, penalty=penalty, weights=weights)

    model.update(
        {
            "trainMedians": {key: round(value, 4) for key, value in medians.items()},
            "globalTrainMedian": round(global_median, 4),
            "trainMedianSampleCounts": _counts,
        }
    )
    return model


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


def _holdout_features(model: Mapping, rows: Sequence[Mapping]) -> list[list[float]]:
    medians = model["trainMedians"]
    fallback = float(model["globalTrainMedian"])
    return [
        _feature_base(row)
        + [float(medians.get(str(row["trainNumber"]), fallback))]
        for row in rows
    ]


def _baseline_predictions(rows: Sequence[Mapping], train_rows: Sequence[Mapping]) -> dict:
    train_actual = [float(row["arrivalDelayMinutes"]) for row in train_rows]
    global_median = statistics.median(train_actual)
    bucket: dict[tuple, list[float]] = defaultdict(list)
    for row in train_rows:
        key = (
            row["direction"],
            bool(row["isPeak"]),
            int(row["stationSequence"]),
        )
        bucket[key].append(float(row["arrivalDelayMinutes"]))
    return {
        "zeroDelay": [0.0] * len(rows),
        "globalMedian": [global_median] * len(rows),
        "stationPeakMedian": [
            statistics.median(
                bucket.get(
                    (row["direction"], bool(row["isPeak"]), int(row["stationSequence"])),
                    train_actual,
                )
            )
            for row in rows
        ],
    }


def train(
    train_rows: Sequence[Mapping],
    holdout_rows: Sequence[Mapping],
    *,
    trained_at: str,
    penalty: float = PENALTY,
    iterations: int = IRLS_ITERATIONS,
    require_baseline_win: bool = True,
) -> tuple[dict, dict]:
    if not train_rows or not holdout_rows:
        raise TrainingError("both training and holdout observations are required")
    if not all(_train_window(row) for row in train_rows):
        raise TrainingError("training rows fall outside the declared training window")
    if not all(_holdout_window(row) for row in holdout_rows):
        raise TrainingError("holdout rows fall outside the declared holdout window")

    train_dates = {row["serviceDate"] for row in train_rows}
    holdout_dates = {row["serviceDate"] for row in holdout_rows}
    if train_dates & holdout_dates:
        raise TrainingError("training and holdout service dates overlap; refusing leakage")
    if max(train_dates) >= min(holdout_dates):
        raise TrainingError("training dates must be strictly before holdout dates")

    train_release_ids = sorted({row.get("releaseId") for row in train_rows if row.get("releaseId")})
    holdout_release_ids = sorted({row.get("releaseId") for row in holdout_rows if row.get("releaseId")})
    if len(holdout_release_ids) != 1:
        raise TrainingError("holdout rows must come from exactly one release")
    if not train_release_ids:
        raise TrainingError("training rows must record their source release")

    model = fit_observed_model(train_rows, penalty=penalty, iterations=iterations)
    train_features = [
        _feature_base(row) + [float(value)]
        for row, value in zip(
            train_rows,
            _loo_train_median_feature(
                train_rows, float(model["globalTrainMedian"])
            ),
        )
    ]
    holdout_features = _holdout_features(model, holdout_rows)

    train_actual = [float(row["arrivalDelayMinutes"]) for row in train_rows]
    holdout_actual = [float(row["arrivalDelayMinutes"]) for row in holdout_rows]
    train_predictions = [_predict(model, row) for row in train_features]
    holdout_predictions = [_predict(model, row) for row in holdout_features]
    baselines = _baseline_predictions(holdout_rows, train_rows)

    evaluation = {
        "split": {
            "strategy": "chronological date holdout; no service date appears in both partitions",
            "trainingDateRange": _date_ranges(train_rows),
            "holdoutDateRange": _date_ranges(holdout_rows),
            "trainSampleCount": len(train_rows),
            "holdoutSampleCount": len(holdout_rows),
            "trainServiceCount": len({row["serviceId"] for row in train_rows}),
            "holdoutServiceCount": len({row["serviceId"] for row in holdout_rows}),
            "trainReleaseIds": train_release_ids,
            "holdoutReleaseId": holdout_release_ids[0],
        },
        "model": {
            "train": _metrics(train_actual, train_predictions),
            "test": _metrics(holdout_actual, holdout_predictions),
        },
        "baselines": {
            key: _metrics(holdout_actual, values) for key, values in baselines.items()
        },
        "coverage": {
            "predictionMinMinutes": PREDICTION_MIN,
            "predictionMaxMinutes": PREDICTION_MAX,
            "trainingTargetMinMinutes": min(train_actual),
            "trainingTargetMaxMinutes": max(train_actual),
            "holdoutTargetMinMinutes": min(holdout_actual),
            "holdoutTargetMaxMinutes": max(holdout_actual),
        },
    }

    model_mae = evaluation["model"]["test"]["maeMinutes"]
    station_peak_mae = evaluation["baselines"]["stationPeakMedian"]["maeMinutes"]
    zero_mae = evaluation["baselines"]["zeroDelay"]["maeMinutes"]
    evaluation["improvement"] = {
        "versusStationPeakMedianMaeMinutes": round(station_peak_mae - model_mae, 3),
        "versusStationPeakMedianPercent": round(
            100.0 * (station_peak_mae - model_mae) / station_peak_mae, 2
        ),
        "versusZeroDelayMaeMinutes": round(zero_mae - model_mae, 3),
    }
    if require_baseline_win:
        if model_mae >= zero_mae:
            raise TrainingError(
                f"observed model did not beat the zero-delay baseline ({model_mae:.3f} vs "
                f"{zero_mae:.3f} minutes MAE); refusing to serve it"
            )
        if model_mae >= station_peak_mae:
            raise TrainingError(
                f"observed model did not beat the station/peak median baseline ({model_mae:.3f} vs "
                f"{station_peak_mae:.3f} minutes MAE); refusing to serve it"
            )

    artifact = {
        "modelName": MODEL_NAME,
        "modelVersion": MODEL_VERSION,
        "modelType": MODEL_TYPE,
        "predictionStatus": "observed_historical",
        "isSimulation": False,
        "isSynthetic": False,
        "trainedAt": trained_at,
        "target": "arrivalDelayMinutes",
        "targetDefinition": "max(0, actual arrival - scheduled arrival) at the target station",
        "releaseId": holdout_release_ids[0],
        "holdoutReleaseId": holdout_release_ids[0],
        "trainingReleaseId": train_release_ids[0] if len(train_release_ids) == 1 else train_release_ids,
        "trainingDateRange": evaluation["split"]["trainingDateRange"],
        "holdoutDateRange": evaluation["split"]["holdoutDateRange"],
        "featureNames": list(OBSERVED_FEATURE_NAMES),
        "features": [
            {
                "name": name,
                "mean": round(mean, 6),
                "scale": round(scale, 6),
                "coefficient": round(coefficient, 6),
            }
            for name, mean, scale, coefficient in zip(
                OBSERVED_FEATURE_NAMES,
                model["means"],
                model["scales"],
                model["coefficients"],
            )
        ],
        "intercept": round(float(model["intercept"]), 6),
        "penalty": penalty,
        "irlsIterations": iterations,
        "predictionClipMinutes": [PREDICTION_MIN, PREDICTION_MAX],
        "trainMedianFeature": {
            "name": "train_median_delay_minutes",
            "minimumSamples": MIN_TRAIN_MEDIAN_SAMPLES,
            "globalTrainMedian": model["globalTrainMedian"],
            "trainMedians": model["trainMedians"],
            "trainMedianSampleCounts": model["trainMedianSampleCounts"],
        },
        "metrics": evaluation,
        "source": {
            "sourceId": SOURCE_ID,
            "sourceUrl": SOURCE_URL,
            "licence": "GPL-3.0 (dataset card); redistribution not relied on",
            "attribution": (
                "Independent third-party dataset yadavsaurabh/indian-railways-runs, harvested from "
                "whereismytrain.in. Not affiliated with or endorsed by whereismytrain.in or Indian Railways."
            ),
        },
        "limitations": list(LIMITATIONS),
        "notice": (
            "RETROSPECTIVE HISTORICAL ESTIMATE. This model was trained on third-party observed "
            "Mumbai EMU data and evaluated on a later holdout. It is not a live prediction, an "
            "official railway record, or travel advice."
        ),
    }
    return artifact, evaluation


def write_training_outputs(
    train_observations_path: Path,
    holdout_observations_path: Path,
    output_path: Path,
    report_path: Path,
    *,
    trained_at: str | None = None,
    penalty: float = PENALTY,
    iterations: int = IRLS_ITERATIONS,
) -> tuple[dict, dict]:
    train_rows = load_observations(
        train_observations_path, expected_from=TRAIN_DATE_FROM, expected_to=TRAIN_DATE_TO
    )
    holdout_rows = load_observations(
        holdout_observations_path, expected_from=HOLDOUT_DATE_FROM, expected_to=HOLDOUT_DATE_TO
    )
    artifact, report = train(
        train_rows,
        holdout_rows,
        trained_at=trained_at or datetime.now().astimezone().isoformat(),
        penalty=penalty,
        iterations=iterations,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(artifact, indent=2, ensure_ascii=False), encoding="utf-8")
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return artifact, report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Train and evaluate the local-only observed-data delay model."
    )
    parser.add_argument("--train-observations", type=Path, default=DEFAULT_TRAIN_OBSERVATIONS)
    parser.add_argument("--holdout-observations", type=Path, default=DEFAULT_HOLDOUT_OBSERVATIONS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--trained-at", default=None)
    parser.add_argument("--penalty", type=float, default=PENALTY)
    parser.add_argument("--iterations", type=int, default=IRLS_ITERATIONS)
    args = parser.parse_args(argv)

    try:
        artifact, report = write_training_outputs(
            args.train_observations,
            args.holdout_observations,
            args.output,
            args.report,
            trained_at=args.trained_at,
            penalty=args.penalty,
            iterations=args.iterations,
        )
    except (OSError, json.JSONDecodeError, TrainingError) as error:
        print(f"ERROR: {error}")
        return 1

    test = report["model"]["test"]
    baselines = report["baselines"]
    improvement = report["improvement"]
    print(
        f"Trained {artifact['modelName']} {artifact['modelVersion']} on "
        f"{report['split']['trainSampleCount']} observed rows and evaluated on "
        f"{report['split']['holdoutSampleCount']} rows from "
        f"{report['split']['holdoutReleaseId']}."
    )
    print(
        f"Holdout MAE {test['maeMinutes']:.3f} min, RMSE {test['rmseMinutes']:.3f} min; "
        f"station/peak median MAE {baselines['stationPeakMedian']['maeMinutes']:.3f} min; "
        f"zero-delay MAE {baselines['zeroDelay']['maeMinutes']:.3f} min."
    )
    print(
        f"Improvement over station/peak median: {improvement['versusStationPeakMedianMaeMinutes']:.3f} "
        f"min ({improvement['versusStationPeakMedianPercent']:.2f}%)."
    )
    print("Third-party historical backtest only; not a live prediction.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
