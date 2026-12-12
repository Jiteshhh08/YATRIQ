"""CLI: build a local-only observed release from third-party Mumbai EMU runs.

The source dataset is GPL-3.0 and is not committed. The derived release,
training observations, and quality report are also kept out of Git until the
redistribution question is resolved. Only code and aggregate results belong in
the repository.

Typical two-phase use
---------------------
1. Build the training bundle and the holdout release:

    python -m pipeline.build_observed_release \
        --from-date 2026-01-01 --to-date 2026-08-22 \
        --release-id whereismytrain-wr-ccg-adh-train-2026-01-01-2026-08-22 \
        --output data/processed/observed_train_release.json \
        --observations data/processed/observed_train_observations.json \
        --report data/processed/observed_train_quality_report.json

    python -m pipeline.build_observed_release \
        --from-date 2026-08-23 --to-date 2026-08-31 \
        --release-id whereismytrain-wr-ccg-adh-holdout-2026-08-23-2026-08-31 \
        --output data/processed/observed_release.json \
        --observations data/processed/observed_delay_observations.json \
        --report data/processed/observed_data_quality_report.json

2. Train and evaluate the observed model against the holdout, then rebuild the
   holdout release with ``--model-artifact`` so ``predictionAvailable`` can be
   true. The release never claims prediction readiness without that artefact.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

from .observed import (
    BuildResult,
    ObservedDataError,
    build_observed_release,
    read_source_runs,
    write_outputs,
)
from .schema import IST


def _default_release_id(from_date: date, to_date: date) -> str:
    return f"whereismytrain-wr-ccg-adh-{from_date.isoformat()}-{to_date.isoformat()}"


def _load_model_artifact(path: Path) -> dict:
    if not path.exists():
        raise ObservedDataError(
            f"Model artefact not found: {path}. Train and evaluate an observed model first, "
            "or omit --model-artifact to publish an observed release with prediction disabled."
        )
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ObservedDataError(f"Could not read model artefact {path}: {error}") from error
    if not isinstance(payload, dict):
        raise ObservedDataError(f"Model artefact {path} is not a JSON object.")
    return payload


def _print_summary(result: BuildResult, args: argparse.Namespace) -> None:
    release = result.release
    quality = release["quality"]
    summary = {
        "releaseId": release["releaseId"],
        "dataType": release["dataType"],
        "isSynthetic": release["isSynthetic"],
        "predictionAvailable": release["predictionAvailable"],
        "predictionMode": release["predictionMode"],
        "serviceDates": release["serviceDates"],
        "counts": quality["counts"],
        "coverage": {
            "eligibleArrivalEvents": quality["coverage"]["eligibleArrivalEvents"],
            "observedArrivalEvents": quality["coverage"]["observedArrivalEvents"],
            "coverageRate": quality["coverage"]["coverageRate"],
            "exclusionReasons": quality["coverage"]["exclusionReasons"],
        },
        "excludedRuns": quality.get("excludedRuns", {}),
        "output": str(args.output),
        "observations": str(args.observations),
        "report": str(args.report),
    }
    if release["predictionAvailable"]:
        summary["predictionModel"] = release["predictionModel"]
    print(json.dumps(summary, indent=2, ensure_ascii=False))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Build a local-only observed release from the third-party "
            "whereismytrain Mumbai EMU run dataset."
        )
    )
    parser.add_argument(
        "--raw-dir", type=Path, default=Path("data/raw/whereismytrain/trains")
    )
    parser.add_argument("--from-date", type=date.fromisoformat, required=True)
    parser.add_argument("--to-date", type=date.fromisoformat, required=True)
    parser.add_argument("--release-id", default=None)
    parser.add_argument(
        "--output", type=Path, default=Path("data/processed/observed_release.json")
    )
    parser.add_argument(
        "--observations",
        type=Path,
        default=Path("data/processed/observed_delay_observations.json"),
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("data/processed/observed_data_quality_report.json"),
    )
    parser.add_argument(
        "--model-artifact",
        type=Path,
        default=None,
        help=(
            "Evaluated observed model artefact. When supplied, and when it is tied to this "
            "release, the release is marked predictionAvailable=true."
        ),
    )
    parser.add_argument("--retrieved-on", default=None)
    parser.add_argument("--generated-at", default=None)
    args = parser.parse_args(argv)

    if args.from_date > args.to_date:
        print("ERROR: --from-date must not be after --to-date.", file=sys.stderr)
        return 2

    release_id = args.release_id or _default_release_id(args.from_date, args.to_date)
    generated_at = (
        datetime.fromisoformat(args.generated_at)
        if args.generated_at
        else datetime.now(tz=IST).replace(microsecond=0)
    )

    try:
        runs = read_source_runs(args.raw_dir)
        model_artifact = (
            _load_model_artifact(args.model_artifact) if args.model_artifact else None
        )
        result = build_observed_release(
            runs,
            from_date=args.from_date,
            to_date=args.to_date,
            release_id=release_id,
            generated_at=generated_at,
            retrieved_on=args.retrieved_on or "2026-12-12",
            model_artifact=model_artifact,
        )
        write_outputs(
            result,
            release_path=args.output,
            observations_path=args.observations,
            report_path=args.report,
        )
    except ObservedDataError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    except OSError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2

    _print_summary(result, args)
    if result.release["predictionAvailable"] is False:
        print(
            "Prediction stays disabled: rebuild with --model-artifact after an evaluated "
            "observed model exists.",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
