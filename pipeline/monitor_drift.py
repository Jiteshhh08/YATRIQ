"""Offline delay-distribution drift check.

This is a research monitoring helper, not a live production monitor. It compares
a reference delay distribution with a current one and reports the Population
Stability Index (PSI) plus mean/median shifts. It does not fetch data, and it
must never be pointed at scheduled times as if they were observations.

Use it only with observed delay fields (for example a future validated
``arrivalDelayMinutes`` column). Real monitoring needs a scheduled job and real
current observations; neither exists in this repository yet.
"""

from __future__ import annotations

import argparse
import bisect
import json
import math
import statistics
from pathlib import Path
from typing import Iterable

DEFAULT_FIELD = "arrivalDelayMinutes"
DEFAULT_BIN_COUNT = 10
MIN_SAMPLES = 30
PSI_MODERATE = 0.1
PSI_SIGNIFICANT = 0.25
EPSILON = 1e-4


class DriftError(ValueError):
    """Raised when drift inputs are missing or unusable."""


def _load_rows(path: Path) -> list[dict]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise DriftError(f"Input file not found: '{path}'") from error
    except json.JSONDecodeError as error:
        raise DriftError(f"Input file '{path}' is not valid JSON: {error}") from error

    if isinstance(payload, list):
        rows = payload
    elif isinstance(payload, dict):
        rows = next(
            (
                value
                for value in payload.values()
                if isinstance(value, list) and value and isinstance(value[0], dict)
            ),
            None,
        )
    else:
        rows = None

    if not rows:
        raise DriftError(f"Input file '{path}' contains no row array.")
    return rows


def load_delays(path: Path, field: str = DEFAULT_FIELD) -> list[float]:
    values: list[float] = []
    for row in _load_rows(path):
        if not isinstance(row, dict):
            continue
        raw = row.get(field)
        if raw is None or isinstance(raw, bool):
            continue
        try:
            value = float(raw)
        except (TypeError, ValueError):
            continue
        if math.isfinite(value):
            values.append(value)
    if not values:
        raise DriftError(f"No finite numeric '{field}' values found in '{path}'.")
    return values


def _quantile(ordered: list[float], fraction: float) -> float:
    if not ordered:
        raise DriftError("Cannot compute a quantile of an empty list.")
    position = fraction * (len(ordered) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def _edges(reference: list[float], bin_count: int) -> list[float]:
    ordered = sorted(reference)
    inner = sorted(
        {
            _quantile(ordered, index / bin_count)
            for index in range(1, bin_count)
        }
    )
    return [-math.inf, *inner, math.inf]


def _shares(values: Iterable[float], edges: list[float]) -> list[float]:
    counts = [0] * (len(edges) - 1)
    total = 0
    for value in values:
        index = bisect.bisect_right(edges, value) - 1
        index = max(0, min(len(counts) - 1, index))
        counts[index] += 1
        total += 1
    if total == 0:
        return [0.0] * len(counts)
    return [count / total for count in counts]


def compute_drift(
    reference: list[float],
    current: list[float],
    *,
    field: str = DEFAULT_FIELD,
    bin_count: int = DEFAULT_BIN_COUNT,
) -> dict:
    if not reference or not current:
        raise DriftError("Both reference and current samples are required.")
    if bin_count < 2:
        raise DriftError("bin_count must be at least 2.")

    edges = _edges(reference, bin_count)
    reference_shares = _shares(reference, edges)
    current_shares = _shares(current, edges)
    psi = sum(
        (max(current_share, EPSILON) - max(reference_share, EPSILON))
        * math.log(max(current_share, EPSILON) / max(reference_share, EPSILON))
        for reference_share, current_share in zip(reference_shares, current_shares)
    )

    reference_mean = statistics.fmean(reference)
    current_mean = statistics.fmean(current)
    reference_median = statistics.median(reference)
    current_median = statistics.median(current)

    if len(reference) < MIN_SAMPLES or len(current) < MIN_SAMPLES:
        status = "insufficient_data"
    elif psi < PSI_MODERATE:
        status = "stable"
    elif psi < PSI_SIGNIFICANT:
        status = "moderate_shift"
    else:
        status = "significant_shift"

    bins = []
    for index, (lower, upper) in enumerate(zip(edges, edges[1:])):
        bins.append(
            {
                "lower": None if math.isinf(lower) else round(lower, 2),
                "upper": None if math.isinf(upper) else round(upper, 2),
                "referenceShare": round(reference_shares[index], 4),
                "currentShare": round(current_shares[index], 4),
            }
        )

    return {
        "field": field,
        "referenceCount": len(reference),
        "currentCount": len(current),
        "binCount": bin_count,
        "psi": round(psi, 4),
        "status": status,
        "thresholds": {
            "moderateShift": PSI_MODERATE,
            "significantShift": PSI_SIGNIFICANT,
            "minimumSamples": MIN_SAMPLES,
        },
        "referenceMeanMinutes": round(reference_mean, 2),
        "currentMeanMinutes": round(current_mean, 2),
        "meanShiftMinutes": round(current_mean - reference_mean, 2),
        "referenceMedianMinutes": round(reference_median, 2),
        "currentMedianMinutes": round(current_median, 2),
        "medianShiftMinutes": round(current_median - reference_median, 2),
        "bins": bins,
        "notice": (
            "Offline distribution check. A drift flag does not prove the model is wrong, "
            "and a stable distribution does not prove the model is valid."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compare reference and current observed delay distributions (offline)."
    )
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--current", type=Path, required=True)
    parser.add_argument("--field", default=DEFAULT_FIELD)
    parser.add_argument("--bins", type=int, default=DEFAULT_BIN_COUNT)
    args = parser.parse_args(argv)

    try:
        report = compute_drift(
            load_delays(args.reference, args.field),
            load_delays(args.current, args.field),
            field=args.field,
            bin_count=args.bins,
        )
    except DriftError as error:
        print(f"ERROR: {error}")
        return 1

    print(
        f"PSI {report['psi']} ({report['status']}); "
        f"mean shift {report['meanShiftMinutes']} min; "
        f"reference n={report['referenceCount']}, current n={report['currentCount']}."
    )
    print(report["notice"])
    return 2 if report["status"] == "significant_shift" else 0


if __name__ == "__main__":
    raise SystemExit(main())
