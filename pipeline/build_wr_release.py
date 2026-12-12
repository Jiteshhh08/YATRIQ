"""CLI: build a real Western Line release from the official PTT PDFs.

Usage:
    python -m pipeline.build_wr_release \
        --dn-pdf data/raw/wr-ptt-78/ptt78-dn-2026-05-01.pdf \
        --up-pdf data/raw/wr-ptt-78/ptt78-up-2026-05-01.pdf \
        --service-date 2026-12-14 \
        --output data/processed/wr_timetable_release.json

The output is written outside the committed synthetic release. The publisher's
site carries no explicit reuse licence, so the derived release is for local
reference and is not committed or redistributed.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import date, datetime
from pathlib import Path

from .release import build_release, default_generated_at, write_release
from .schema import IST, SOURCE_COLUMNS
from .validate import validate_timetable
from .wr_ptt import STATIONS, build_rows, parse_ptt

ROUTE_ID = "wr-churchgate-virar"
ROUTE_NAME = "Western Line: Churchgate–Virar"
TIMETABLE_VERSION = "wr-ptt-78-2026-05-01"
SOURCE_ID = "wr-ptt-78-2026-05-01"
SOURCE_URL = "https://wr.indianrailways.gov.in/offerings/custom/Mumbai%20Suburban/preview/523"
RETRIEVED_ON = "2026-12-10"

METADATA = {
    "sourceId": SOURCE_ID,
    "publisher": "Western Railway, Ministry of Railways, Government of India",
    "provenance": (
        "Derived from the official Western Railway Mumbai Suburban Pocket Time Table 78 "
        "(w.e.f. 2026-05-01), DN and UP PDFs, retrieved 2026-12-10. Parsed with "
        "pipeline/wr_ptt.py; no third-party timetable was used."
    ),
    "sourceUrl": SOURCE_URL,
    "retrievedOn": RETRIEVED_ON,
    "licence": (
        "No explicit reuse or redistribution licence was found on the publisher's "
        "website. Used locally as a schedule reference only; this derived release "
        "is not committed to the repository or redistributed."
    ),
    "commercialUse": "Not confirmed by the publisher; treat as restricted.",
    "actualOrScheduled": "scheduled",
    "geographicCoverage": "Churchgate–Virar, Western Line, Mumbai suburban network.",
    "timeRange": "Timetable effective 2026-05-01; one representative service date.",
    "granularity": "Scheduled station event (single published minute per station).",
    "headwayStationIds": {"down": "st-dadar", "up": "st-dadar"},
    "coverageNote": (
        "Western Line only, Churchgate–Virar. Central and Harbour lines are not included. "
        "Dahanu Road services, which continue beyond the published table, are excluded."
    ),
    "knownLimitations": [
        "The PTT publishes one time per station; arrival and departure are both recorded at that minute.",
        "Day-specific service notes printed in the PDF (for example NOT ON SUN) are not modelled.",
        "Only services whose printed endpoint lies within Churchgate–Virar are included.",
        "Train columns with missing, non-increasing, or endpoint-inconsistent cells are excluded rather than guessed; see wr_parse_report.json.",
        "Express and short-turn stopping patterns are expected, so services do not all share one station list.",
        "This is a schedule, not an observation of actual running.",
    ],
}


def _load_pdf(path: Path, direction: str):
    if not path.exists():
        raise FileNotFoundError(f"{direction} PTT PDF not found: {path}")
    if path.suffix.lower() != ".pdf":
        raise ValueError(f"{direction} PTT must be a PDF: {path}")
    return parse_ptt(path, direction)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the real Western Line timetable release from official PTT PDFs."
    )
    parser.add_argument(
        "--dn-pdf", type=Path, default=Path("data/raw/wr-ptt-78/ptt78-dn-2026-05-01.pdf")
    )
    parser.add_argument(
        "--up-pdf", type=Path, default=Path("data/raw/wr-ptt-78/ptt78-up-2026-05-01.pdf")
    )
    parser.add_argument("--service-date", type=date.fromisoformat, default=date(2026, 12, 14))
    parser.add_argument(
        "--output", type=Path, default=Path("data/processed/wr_timetable_release.json")
    )
    parser.add_argument(
        "--report", type=Path, default=Path("data/processed/wr_data_quality_report.json")
    )
    parser.add_argument(
        "--parse-report", type=Path, default=Path("data/processed/wr_parse_report.json")
    )
    parser.add_argument("--generated-at", default=None)
    args = parser.parse_args(argv)

    try:
        down = _load_pdf(args.dn_pdf, "down")
        up = _load_pdf(args.up_pdf, "up")
    except ModuleNotFoundError as error:
        print(
            f"ERROR: {error}. Install the optional PDF dependency with "
            "'pip install -r ml-service/requirements-dev.txt'.",
            file=sys.stderr,
        )
        return 2
    except (OSError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2

    rows = build_rows(
        down.trains,
        direction="down",
        service_date=args.service_date,
        route_id=ROUTE_ID,
        route_name=ROUTE_NAME,
        towards=STATIONS[-1].name,
        timetable_version=TIMETABLE_VERSION,
        source_id=SOURCE_ID,
    )
    rows += build_rows(
        up.trains,
        direction="up",
        service_date=args.service_date,
        route_id=ROUTE_ID,
        route_name=ROUTE_NAME,
        towards=STATIONS[0].name,
        timetable_version=TIMETABLE_VERSION,
        source_id=SOURCE_ID,
    )

    validation = validate_timetable(rows, header=SOURCE_COLUMNS)

    for issue in validation.errors[:20]:
        location = f" (row {issue.row})" if issue.row else ""
        print(f"ERROR [{issue.code}]{location}: {issue.message}", file=sys.stderr)
    if len(validation.errors) > 20:
        print(f"... {len(validation.errors) - 20} more errors", file=sys.stderr)

    parse_report = {
        "generatedAt": datetime.now(tz=IST).isoformat(),
        "serviceDate": args.service_date.isoformat(),
        "directions": {
            direction: {
                **result.stats(),
                "excludedReasons": dict(
                    Counter(item["reason"] for item in result.excluded)
                ),
                "excludedSample": result.excluded[:20],
                "warningSample": result.warnings[:50],
            }
            for direction, result in (("down", down), ("up", up))
        },
        "validation": {
            "status": validation.status,
            "counts": validation.stats(),
            "errors": [issue.to_dict() for issue in validation.errors[:50]],
            "warnings": [issue.to_dict() for issue in validation.warnings[:50]],
        },
    }
    args.parse_report.parent.mkdir(parents=True, exist_ok=True)
    args.parse_report.write_text(json.dumps(parse_report, indent=2), encoding="utf-8")

    if not validation.ok:
        print(
            f"Validation failed with {len(validation.errors)} error(s); no release was written. "
            f"See {args.parse_report}.",
            file=sys.stderr,
        )
        return 1

    generated_at = (
        datetime.fromisoformat(args.generated_at) if args.generated_at else default_generated_at()
    )
    release = build_release(
        validation=validation,
        source_metadata=METADATA,
        release_id=f"{SOURCE_ID}-{args.service_date.isoformat()}",
        generated_at=generated_at,
        data_type="scheduled",
    )
    write_release(release, args.output, args.report)

    summary = {
        "releaseId": release["releaseId"],
        "dataType": release["dataType"],
        "isSynthetic": release["isSynthetic"],
        "serviceDate": args.service_date.isoformat(),
        "output": str(args.output),
        "report": str(args.report),
        "parseReport": str(args.parse_report),
        "counts": release["quality"]["counts"],
        "directions": {
            direction: {
                "services": release["quality"]["directions"][direction]["serviceCount"],
                "stationCount": next(
                    item["stationCount"]
                    for item in release["routes"][0]["directions"]
                    if item["direction"] == direction
                ),
            }
            for direction in ("down", "up")
        },
        "validationStatus": validation.status,
        "warnings": len(validation.warnings),
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
