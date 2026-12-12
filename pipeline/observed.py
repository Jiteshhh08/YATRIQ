"""Build a local-only observed release from third-party Mumbai EMU runs.

Source
------
``yadavsaurabh/indian-railways-runs`` on Hugging Face. The dataset card says the
rows were harvested from the public ``live_status`` cache behind
whereismytrain.in, one request per train per day. It is an independent
third-party collection, not official Indian Railways data, and it is not a live
feed.

What this module treats as observed
-----------------------------------
Only stops whose ``reported`` flag is ``1`` are treated as observed. A blank
``act_arrival`` is absence of evidence, not an on-time arrival. The source
reports delay as 0 for both on-time and early running, so the training target is
``max(0, actual_arrival - scheduled_arrival)``.

The builder deliberately keeps raw source files and derived releases outside
Git. The dataset is GPL-3.0 and its redistribution terms are not being relied
on here; only code, aggregate metadata, and aggregate evaluation results belong
in the repository.
"""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable, Mapping, Sequence

from .schema import IST, format_date, format_datetime

RELEASE_SCHEMA_VERSION = "1.0.0"
DATA_TYPE = "observed"
ROUTE_ID = "wr-churchgate-andheri"
ROUTE_NAME = "Western Line: Churchgate–Andheri (third-party observed)"
TIMETABLE_VERSION = "whereismytrain-live-status-cache"
SOURCE_ID = "whereismytrain-hf-indian-railways-runs"
SOURCE_URL = "https://huggingface.co/datasets/yadavsaurabh/indian-railways-runs"
DEFAULT_RETRIEVED_ON = "2026-12-12"
DEFAULT_RAW_DIR = Path("data/raw/whereismytrain/trains")

# Stable station IDs are shared with the scheduled and synthetic releases so the
# frontend can compare the same corridor without a name-based join.
STATIONS: tuple[tuple[str, str, str], ...] = (
    ("CCG", "st-churchgate", "Churchgate"),
    ("MEL", "st-marine-lines", "Marine Lines"),
    ("CYR", "st-charni-road", "Charni Road"),
    ("GTR", "st-grant-road", "Grant Road"),
    ("BCL", "st-mumbai-central", "Mumbai Central"),
    ("MX", "st-mahalaxmi", "Mahalaxmi"),
    ("PL", "st-lower-parel", "Lower Parel"),
    ("PBHD", "st-prabhadevi", "Prabhadevi"),
    ("DDR", "st-dadar", "Dadar"),
    ("MRU", "st-matunga-road", "Matunga Road"),
    ("MM", "st-mahim-junction", "Mahim Junction"),
    ("BA", "st-bandra", "Bandra"),
    ("KHAR", "st-khar-road", "Khar Road"),
    ("STC", "st-santacruz", "Santacruz"),
    ("VLP", "st-vile-parle", "Vile Parle"),
    ("ADH", "st-andheri", "Andheri"),
)
DOWN_CODES = tuple(code for code, _station_id, _name in STATIONS)
UP_CODES = tuple(reversed(DOWN_CODES))
STATION_BY_CODE = {
    code: {"stationId": station_id, "name": name}
    for code, station_id, name in STATIONS
}
STATION_BY_ID = {item["stationId"]: item for item in STATION_BY_CODE.values()}

# A stop-level observation is rejected rather than repaired when it is obviously
# inconsistent with the scheduled run. These are data-quality guards, not a
# claim that delays beyond the limit never happen.
MAX_DELAY_MINUTES = 240.0
MAX_SEGMENT_EXCESS_MINUTES = 120.0
ORIGIN_TOLERANCE_MINUTES = 2.0
MIN_TRAIN_MEDIAN_SAMPLES = 3

REQUIRED_SOURCE_COLUMNS = (
    "date",
    "train_no",
    "station_code",
    "sch_arrival",
    "sch_arrival_date",
    "sch_departure",
    "sch_departure_date",
    "act_arrival",
    "act_arrival_date",
    "reported",
)

LIMITATIONS = [
    "Third-party data: harvested from the public live_status cache behind whereismytrain.in; "
    "not affiliated with or endorsed by whereismytrain.in or Indian Railways.",
    "Only stops with reported == 1 are treated as observed. Blank actual times are absence of "
    "evidence, not on-time running.",
    "The source reports 0 minutes of delay for both on-time and early arrivals; the target here "
    "is max(0, actual arrival - scheduled arrival).",
    "Coverage is uneven and systematically lower at quiet stations. Predictions for stations "
    "with few observed labels are weakly supported.",
    "The source harvests one live-status request per train per day, so a run may have actuals "
    "for only a subset of its stops.",
    "This is a historical holdout release, not a live prediction, not an official railway "
    "record, and not validated by Indian Railways.",
    "The exact source harvest date is not published. The service-date window is stated in the "
    "release metadata.",
    "No signalling, train-control, or infrastructure integration is used or implied.",
]

EXCLUSION_REASONS = {
    "before_origin": "actual arrival precedes the scheduled origin departure",
    "over_max_delay": f"arrival delay exceeds {MAX_DELAY_MINUTES:.0f} minutes",
    "non_monotonic": "actual arrival goes backwards relative to the previous reported stop",
    "segment_jump": (
        "actual time between reported stops exceeds the scheduled gap by more than "
        f"{MAX_SEGMENT_EXCESS_MINUTES:.0f} minutes"
    ),
}


class ObservedDataError(ValueError):
    """Raised when the source cannot produce a defensible observed release."""


@dataclass
class BuildResult:
    release: dict
    observations: list[dict]
    report: dict
    cleaning: dict = field(default_factory=dict)


def _parse_clock(date_text: str, clock_text: str) -> datetime | None:
    """Parse the source's ``DD Mon YYYY`` plus ``HH:MM`` pair as IST."""
    date_text = (date_text or "").strip()
    clock_text = (clock_text or "").strip()
    if not date_text or not clock_text:
        return None
    try:
        parsed = datetime.strptime(f"{date_text} {clock_text}", "%d %b %Y %H:%M")
    except ValueError:
        return None
    return parsed.replace(tzinfo=IST)


def _round_minutes(value: float) -> float:
    return round(value, 1)


def read_source_runs(raw_dir: Path) -> dict[tuple[str, str], list[dict]]:
    """Group the source CSVs into runs keyed by ``(train_no, date)``."""
    raw_dir = Path(raw_dir)
    if not raw_dir.exists():
        raise ObservedDataError(
            f"Raw source directory does not exist: {raw_dir}. "
            "Download the GPL-3.0 dataset locally; it is intentionally not committed."
        )
    paths = sorted(raw_dir.glob("*.csv"))
    if not paths:
        raise ObservedDataError(
            f"No CSV files found in {raw_dir}. Download the source dataset locally first."
        )

    runs: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for path in paths:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise ObservedDataError(f"Source file has no header: {path}")
            missing = [column for column in REQUIRED_SOURCE_COLUMNS if column not in reader.fieldnames]
            if missing:
                raise ObservedDataError(
                    f"Source file {path.name} is missing required column(s): {', '.join(missing)}"
                )
            for row in reader:
                train_no = (row.get("train_no") or "").strip()
                run_date = (row.get("date") or "").strip()
                if not train_no or not run_date:
                    continue
                runs[(train_no, run_date)].append(row)
    if not runs:
        raise ObservedDataError("The source files contain no usable run rows.")
    return dict(runs)


def _ordered_corridor_rows(rows: Sequence[Mapping[str, str]]) -> tuple[list[dict], str] | tuple[None, None]:
    """Return the rows in travel order, or nothing when the run is not a full corridor run."""
    present = [dict(row) for row in rows if (row.get("station_code") or "").strip() in STATION_BY_CODE]
    if len(present) != len(STATIONS):
        return None, None
    codes = [(row.get("station_code") or "").strip() for row in present]
    if len(set(codes)) != len(codes):
        return None, None
    if tuple(codes) == DOWN_CODES:
        direction = "down"
        order = DOWN_CODES
    elif tuple(codes) == UP_CODES:
        direction = "up"
        order = UP_CODES
    else:
        return None, None
    by_code = {row["station_code"].strip(): row for row in present}
    return [by_code[code] for code in order], direction


def _schedule_from_rows(
    rows: Sequence[Mapping[str, str]],
) -> tuple[list[dict], datetime] | None:
    """Parse and validate the scheduled times for one travel-ordered run."""
    events: list[dict] = []
    for index, row in enumerate(rows):
        station = STATION_BY_CODE[row["station_code"].strip()]
        scheduled_arrival = (
            None
            if index == 0
            else _parse_clock(row.get("sch_arrival_date", ""), row.get("sch_arrival", ""))
        )
        scheduled_departure = _parse_clock(
            row.get("sch_departure_date", ""), row.get("sch_departure", "")
        )
        if index == 0:
            if scheduled_departure is None:
                return None
        else:
            if scheduled_arrival is None:
                return None
            # A terminus may omit a departure time; an intermediate stop may not.
            if scheduled_departure is None and index != len(rows) - 1:
                return None
        if scheduled_arrival is not None and scheduled_departure is not None:
            if scheduled_departure < scheduled_arrival:
                return None
        events.append(
            {
                "stationCode": row["station_code"].strip(),
                "stationId": station["stationId"],
                "stationName": station["name"],
                "stationSequence": index + 1,
                "scheduledArrival": scheduled_arrival,
                "scheduledDeparture": scheduled_departure,
                "dataType": DATA_TYPE,
            }
        )

    origin_departure = events[0]["scheduledDeparture"]
    previous = origin_departure
    for event in events[1:]:
        if event["scheduledArrival"] < previous:
            return None
        if event["scheduledDeparture"] is not None:
            if event["scheduledDeparture"] < event["scheduledArrival"]:
                return None
            previous = event["scheduledDeparture"]
        else:
            # A terminus may publish an arrival without a departure.
            previous = event["scheduledArrival"]
    return events, origin_departure


def normalise_run(
    train_no: str,
    run_date: str,
    rows: Sequence[Mapping[str, str]],
    *,
    release_id: str,
    generated_at: datetime,
) -> tuple[dict | None, list[dict], dict]:
    """Return a service, its observed training rows, and cleaning counts."""
    ordered, direction = _ordered_corridor_rows(rows)
    if ordered is None:
        return None, [], {"excludedRun": "not_full_corridor"}

    schedule = _schedule_from_rows(ordered)
    if schedule is None:
        return None, [], {"excludedRun": "bad_schedule"}
    events, origin_departure = schedule

    candidates: list[tuple[dict, datetime, datetime, float]] = []
    cleaning: Counter = Counter()
    raw_reported = 0
    for row, event in zip(ordered, events):
        if event["stationSequence"] == 1:
            continue
        if (row.get("reported") or "").strip() != "1":
            continue
        raw_reported += 1
        actual = _parse_clock(row.get("act_arrival_date", ""), row.get("act_arrival", ""))
        if actual is None:
            cleaning["reported_without_actual"] += 1
            continue
        if actual < origin_departure - timedelta(minutes=ORIGIN_TOLERANCE_MINUTES):
            cleaning["before_origin"] += 1
            continue
        delay = (actual - event["scheduledArrival"]).total_seconds() / 60
        if delay > MAX_DELAY_MINUTES:
            cleaning["over_max_delay"] += 1
            continue
        candidates.append((event, event["scheduledArrival"], actual, max(0.0, delay)))

    kept: list[tuple[dict, datetime, datetime, float]] = []
    for candidate in candidates:
        event, scheduled_arrival, actual, delay = candidate
        if kept:
            previous_event, previous_scheduled, previous_actual, _previous_delay = kept[-1]
            actual_gap = (actual - previous_actual).total_seconds() / 60
            scheduled_gap = (scheduled_arrival - previous_scheduled).total_seconds() / 60
            if actual_gap < 0:
                cleaning["non_monotonic"] += 1
                continue
            if scheduled_gap > 0 and actual_gap > scheduled_gap + MAX_SEGMENT_EXCESS_MINUTES:
                cleaning["segment_jump"] += 1
                continue
        kept.append(candidate)

    observed_by_sequence = {event["stationSequence"]: (event, actual, delay) for event, _, actual, delay in kept}
    for event in events:
        if event["stationSequence"] in observed_by_sequence:
            _event, actual, delay = observed_by_sequence[event["stationSequence"]]
            event["observedArrival"] = format_datetime(actual)
            event["observedDelayMinutes"] = _round_minutes(delay)
            event["observedReported"] = True

    service_date = date.fromisoformat(run_date)
    first_departure = events[0]["scheduledDeparture"]
    last_arrival = events[-1]["scheduledArrival"]
    service = {
        "serviceId": f"OBS-{train_no}-{run_date}",
        "trainNumber": train_no,
        "routeId": ROUTE_ID,
        "direction": direction,
        "towards": "Andheri" if direction == "down" else "Churchgate",
        "serviceDate": format_date(service_date),
        "timetableVersion": TIMETABLE_VERSION,
        "dataType": DATA_TYPE,
        "originStationId": events[0]["stationId"],
        "destinationStationId": events[-1]["stationId"],
        "firstDeparture": format_datetime(first_departure),
        "lastArrival": format_datetime(last_arrival),
        "durationMinutes": round((last_arrival - first_departure).total_seconds() / 60),
        "stationCount": len(events),
        "observedEventCount": len(kept),
        "events": [
            {
                "stationId": event["stationId"],
                "stationName": event["stationName"],
                "stationSequence": event["stationSequence"],
                "scheduledArrival": format_datetime(event["scheduledArrival"]),
                "scheduledDeparture": format_datetime(event["scheduledDeparture"]),
                "dataType": DATA_TYPE,
                **(
                    {
                        "observedArrival": event["observedArrival"],
                        "observedDelayMinutes": event["observedDelayMinutes"],
                        "observedReported": True,
                    }
                    if event.get("observedReported")
                    else {}
                ),
            }
            for event in events
        ],
    }

    observations = _observations_from_service(service, events, release_id)
    cleaning["rawReportedArrivalCount"] = raw_reported
    cleaning["eligibleArrivalCount"] = len(events) - 1
    cleaning["observedLabelCount"] = len(kept)
    return service, observations, dict(cleaning)


def _as_datetime(value) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(value)


def _observations_from_service(service: Mapping, events: Sequence[Mapping], release_id: str) -> list[dict]:
    """Serialise observed labels with the scheduled context used by the feature contract."""
    first_departure = datetime.fromisoformat(service["firstDeparture"])
    last_arrival = datetime.fromisoformat(service["lastArrival"])
    service_duration = (last_arrival - first_departure).total_seconds() / 60
    rows: list[dict] = []
    previous_departure: datetime | None = None
    for event in events:
        scheduled_arrival = _as_datetime(event.get("scheduledArrival"))
        scheduled_departure = _as_datetime(event.get("scheduledDeparture"))
        if event.get("observedDelayMinutes") is not None and scheduled_arrival is not None:
            dwell = (
                max(0.0, (scheduled_departure - scheduled_arrival).total_seconds() / 60)
                if scheduled_departure is not None
                else 0.0
            )
            segment = (
                max(0.0, (scheduled_arrival - previous_departure).total_seconds() / 60)
                if previous_departure is not None
                else 0.0
            )
            hour = scheduled_arrival.hour
            is_peak = (7 <= hour <= 10) or (17 <= hour <= 20)
            rows.append(
                {
                    "serviceId": service["serviceId"],
                    "trainNumber": service["trainNumber"],
                    "serviceDate": service["serviceDate"],
                    "direction": service["direction"],
                    "stationId": event["stationId"],
                    "stationName": event["stationName"],
                    "stationSequence": event["stationSequence"],
                    "stationCount": service["stationCount"],
                    "scheduledArrival": format_datetime(scheduled_arrival),
                    "scheduledDeparture": format_datetime(scheduled_departure),
                    "scheduledDwellMinutes": _round_minutes(dwell),
                    "segmentRunMinutes": _round_minutes(segment),
                    "serviceDurationMinutes": _round_minutes(service_duration),
                    "arrivalDelayMinutes": event["observedDelayMinutes"],
                    "isPeak": is_peak,
                    "dataType": DATA_TYPE,
                    "isSimulation": False,
                    "releaseId": release_id,
                    "sourceId": SOURCE_ID,
                }
            )
        previous_departure = scheduled_departure or scheduled_arrival
    return rows


def _canonical_checksum(services: Sequence[Mapping]) -> str:
    payload = json.dumps(list(services), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _headway_stats(departures: Sequence[datetime]) -> dict | None:
    if len(departures) < 2:
        return None
    ordered = sorted(departures)
    gaps = [
        round((later - earlier).total_seconds() / 60, 1)
        for earlier, later in zip(ordered, ordered[1:])
        if later > earlier
    ]
    if not gaps:
        return None
    gaps.sort()
    import statistics

    return {
        "sampleCount": len(gaps),
        "minMinutes": gaps[0],
        "medianMinutes": round(statistics.median(gaps), 1),
        "meanMinutes": round(statistics.fmean(gaps), 1),
        "maxMinutes": gaps[-1],
    }


def _quality(
    services: Sequence[Mapping],
    generated_at: datetime,
    cleaning: Mapping,
) -> dict:
    by_direction: dict[str, list[Mapping]] = defaultdict(list)
    for service in services:
        by_direction[service["direction"]].append(service)

    direction_quality = {}
    departures_by_hour = {}
    for direction, direction_services in sorted(by_direction.items()):
        departures = [datetime.fromisoformat(service["firstDeparture"]) for service in direction_services]
        dadar_departures = [
            datetime.fromisoformat(event["scheduledDeparture"])
            for service in direction_services
            for event in service["events"]
            if event.get("scheduledDeparture") and event["stationId"] == "st-dadar"
        ]
        arrivals = [datetime.fromisoformat(service["lastArrival"]) for service in direction_services]
        direction_quality[direction] = {
            "serviceCount": len(direction_services),
            "firstDeparture": format_datetime(min(departures)) if departures else None,
            "lastArrival": format_datetime(max(arrivals)) if arrivals else None,
            "headwayReferenceStationId": "st-dadar",
            "headwayMinutes": _headway_stats(dadar_departures),
            "observedEventCount": sum(service["observedEventCount"] for service in direction_services),
        }
        departures_by_hour[direction] = dict(
            sorted(Counter(departure.strftime("%H") for departure in departures).items())
        )

    midnight_crossings = sum(
        1
        for service in services
        if datetime.fromisoformat(service["lastArrival"]).date()
        > datetime.fromisoformat(service["firstDeparture"]).date()
    )

    by_station: dict[str, dict] = {}
    for station_id in STATION_BY_ID:
        by_station[station_id] = {"eligible": 0, "observed": 0}
    for service in services:
        for event in service["events"]:
            if event["stationSequence"] == 1:
                continue
            entry = by_station[event["stationId"]]
            entry["eligible"] += 1
            if event.get("observedDelayMinutes") is not None:
                entry["observed"] += 1
    for entry in by_station.values():
        entry["coverageRate"] = (
            round(entry["observed"] / entry["eligible"], 4) if entry["eligible"] else 0.0
        )

    eligible = sum(entry["eligible"] for entry in by_station.values())
    observed = sum(entry["observed"] for entry in by_station.values())
    excluded = int(cleaning.get("rawReportedArrivalCount", 0)) - observed
    warnings = []
    if excluded > 0:
        warnings.append(
            f"{excluded} reported arrival(s) were excluded by the documented consistency guards."
        )
    if eligible and observed / eligible < 0.5:
        warnings.append(
            "Observed arrival coverage is below 50% of eligible corridor arrival events; "
            "missingness is systematic and uneven across stations."
        )
    warnings.append(
        "This is third-party historical data, not an official or live railway feed."
    )

    dates = sorted({service["serviceDate"] for service in services})
    return {
        "status": "passed_with_warnings" if warnings else "passed",
        "validatedAt": generated_at.isoformat(),
        "datasetChecksum": _canonical_checksum(services),
        "counts": {
            "rowCount": sum(service["stationCount"] for service in services),
            "serviceCount": len(services),
            "stationCount": len(STATIONS),
            "routeCount": 1,
            "observedEventCount": observed,
        },
        "dateRange": {
            "from": dates[0] if dates else None,
            "to": dates[-1] if dates else None,
        },
        "directions": direction_quality,
        "departuresByHour": departures_by_hour,
        "midnightCrossingServiceCount": midnight_crossings,
        "coverage": {
            "eligibleArrivalEvents": eligible,
            "observedArrivalEvents": observed,
            "rawReportedArrivalEvents": int(cleaning.get("rawReportedArrivalCount", 0)),
            "excludedArrivalEvents": max(0, excluded),
            "coverageRate": round(observed / eligible, 4) if eligible else 0.0,
            "byStation": by_station,
            "exclusionReasons": {
                key: int(value)
                for key, value in cleaning.items()
                if key in EXCLUSION_REASONS and int(value)
            },
        },
        "issues": {"errors": [], "warnings": warnings},
    }


def _source_metadata(
    *,
    from_date: date,
    to_date: date,
    retrieved_on: str,
    coverage_note: str,
) -> dict:
    return {
        "sourceId": SOURCE_ID,
        "publisher": (
            "Independent third-party dataset yadavsaurabh/indian-railways-runs, harvested from "
            "whereismytrain.in. Not affiliated with or endorsed by whereismytrain.in or Indian Railways."
        ),
        "provenance": (
            "Stop-level actual arrival/departure times for Mumbai EMU locals, harvested from the "
            "public live_status cache behind whereismytrain.in, one request per train per day and "
            "flattened to one row per scheduled stop. Nothing was imputed or smoothed by the source."
        ),
        "sourceUrl": SOURCE_URL,
        "retrievedOn": retrieved_on,
        "licence": (
            "Dataset card declares GPL-3.0. Raw files and this derived release are kept out of the "
            "repository because the redistribution terms are not being relied on here."
        ),
        "commercialUse": "Not assessed; GPL-3.0 obligations apply to any redistribution.",
        "actualOrScheduled": "observed",
        "geographicCoverage": (
            "Churchgate–Andheri, Western Line, Mumbai suburban network; 16 stations. "
            "Full-corridor slow EMU runs only."
        ),
        "timeRange": f"Service dates {from_date.isoformat()} to {to_date.isoformat()}.",
        "granularity": (
            "Stop-level actual arrival time to the minute. Only stops with reported == 1 are labels."
        ),
        "coverageNote": coverage_note,
        "headwayStationIds": {"down": "st-dadar", "up": "st-dadar"},
        "knownLimitations": LIMITATIONS,
    }


def _prediction_fields(release_id: str, model_artifact: Mapping | None) -> dict:
    """Describe observed prediction only when an evaluated artefact exists.

    A release is never marked prediction-ready just because it contains observed
    labels. The artefact must be an evaluated historical observed model tied to
    this exact holdout release.
    """
    reason = (
        "No evaluated observed-model artefact is registered for this release. "
        "Observed labels exist, but a delay model is withheld until a chronological "
        "holdout evaluation has been recorded."
    )
    if not model_artifact:
        return {
            "predictionAvailable": False,
            "predictionUnavailableReason": reason,
            "predictionMode": "observed_historical",
            "predictionNotice": None,
            "predictionModel": None,
        }

    metrics = model_artifact.get("metrics") or {}
    model_test = (metrics.get("model") or {}).get("test") or {}
    if (
        model_artifact.get("predictionStatus") != "observed_historical"
        or model_artifact.get("isSimulation") is not False
        or model_artifact.get("releaseId") != release_id
        or model_artifact.get("holdoutReleaseId", release_id) != release_id
        or not model_test.get("sampleCount")
    ):
        return {
            "predictionAvailable": False,
            "predictionUnavailableReason": (
                "The supplied model artefact is not an evaluated observed-historical model "
                "for this holdout release."
            ),
            "predictionMode": "observed_historical",
            "predictionNotice": None,
            "predictionModel": None,
        }

    return {
        "predictionAvailable": True,
        "predictionUnavailableReason": None,
        "predictionMode": "observed_historical",
        "predictionNotice": model_artifact.get("notice"),
        "predictionModel": {
            "modelName": model_artifact.get("modelName"),
            "modelVersion": model_artifact.get("modelVersion"),
            "modelType": model_artifact.get("modelType"),
            "trainedAt": model_artifact.get("trainedAt"),
            "target": model_artifact.get("target"),
            "trainingDateRange": model_artifact.get("trainingDateRange"),
            "holdoutDateRange": model_artifact.get("holdoutDateRange"),
            "metrics": model_test,
            "baselines": {
                key: value.get("maeMinutes")
                for key, value in (metrics.get("baselines") or {}).items()
                if isinstance(value, Mapping)
            },
        },
    }


def build_observed_release(
    runs: Mapping[tuple[str, str], Sequence[Mapping[str, str]]],
    *,
    from_date: date,
    to_date: date,
    release_id: str,
    generated_at: datetime,
    retrieved_on: str = DEFAULT_RETRIEVED_ON,
    model_artifact: Mapping | None = None,
) -> BuildResult:
    """Build a release, training observations, and a structured quality report."""
    if from_date > to_date:
        raise ObservedDataError("from_date must not be after to_date")

    services: list[dict] = []
    observations: list[dict] = []
    cleaning: Counter = Counter()
    excluded_runs: Counter = Counter()

    for (train_no, run_date_text), rows in sorted(runs.items()):
        try:
            run_date = date.fromisoformat(run_date_text)
        except ValueError:
            excluded_runs["invalid_date"] += 1
            continue
        if not (from_date <= run_date <= to_date):
            continue
        service, rows_out, run_cleaning = normalise_run(
            train_no,
            run_date_text,
            rows,
            release_id=release_id,
            generated_at=generated_at,
        )
        if service is None:
            excluded_runs[run_cleaning.get("excludedRun", "unknown")] += 1
            continue
        for key, value in run_cleaning.items():
            if key in EXCLUSION_REASONS:
                cleaning[key] += int(value)
        cleaning["rawReportedArrivalCount"] += int(run_cleaning.get("rawReportedArrivalCount", 0))
        cleaning["eligibleArrivalCount"] += int(run_cleaning.get("eligibleArrivalCount", 0))
        cleaning["observedLabelCount"] += int(run_cleaning.get("observedLabelCount", 0))
        cleaning["reported_without_actual"] += int(
            run_cleaning.get("reported_without_actual", 0)
        )
        services.append(service)
        observations.extend(rows_out)

    if not services:
        raise ObservedDataError(
            f"No full-corridor runs with a valid schedule were found between {from_date} and {to_date}."
        )

    services.sort(
        key=lambda service: (
            service["serviceDate"],
            service["direction"],
            service["firstDeparture"] or "",
            service["serviceId"],
        )
    )
    observations.sort(
        key=lambda row: (
            row["serviceDate"],
            row["serviceId"],
            row["stationSequence"],
        )
    )

    coverage_note = (
        f"Observed labels cover {cleaning['observedLabelCount']} of "
        f"{cleaning['eligibleArrivalCount']} eligible corridor arrival events. "
        "Coverage is systematically lower at quiet stations; see quality.coverage.byStation."
    )
    source = _source_metadata(
        from_date=from_date,
        to_date=to_date,
        retrieved_on=retrieved_on,
        coverage_note=coverage_note,
    )
    quality = _quality(services, generated_at, cleaning)
    quality["excludedRuns"] = dict(sorted(excluded_runs.items()))

    route_directions = []
    for direction, towards in (("down", "Andheri"), ("up", "Churchgate")):
        route_directions.append(
            {
                "direction": direction,
                "towards": towards,
                "stationCount": len(STATIONS),
            }
        )
    route = {
        "routeId": ROUTE_ID,
        "name": ROUTE_NAME,
        "stationCount": len(STATIONS),
        "directions": route_directions,
        "coverageNote": coverage_note,
    }

    stations = [
        {
            "stationId": station_id,
            "name": name,
            "routeIds": [ROUTE_ID],
        }
        for _code, station_id, name in sorted(STATIONS, key=lambda item: item[1])
    ]
    route_stations = []
    for direction, order in (("down", STATIONS), ("up", tuple(reversed(STATIONS)))):
        for index, (_code, station_id, _name) in enumerate(order, start=1):
            route_stations.append(
                {
                    "routeId": ROUTE_ID,
                    "direction": direction,
                    "stationId": station_id,
                    "stationSequence": index,
                }
            )

    prediction = _prediction_fields(release_id, model_artifact)
    release = {
        "schemaVersion": RELEASE_SCHEMA_VERSION,
        "releaseId": release_id,
        "generatedAt": generated_at.isoformat(),
        "dataType": DATA_TYPE,
        "isSynthetic": False,
        "dataTypeLabel": "Third-party observed running (historical, not live)",
        "timetableVersion": TIMETABLE_VERSION,
        "serviceDates": sorted({service["serviceDate"] for service in services}),
        "source": source,
        **prediction,
        "observedEventCount": cleaning["observedLabelCount"],
        "limitations": list(LIMITATIONS),
        "routes": [route],
        "stations": stations,
        "routeStations": route_stations,
        "services": services,
        "quality": quality,
    }
    report = {
        "releaseId": release_id,
        "dataType": DATA_TYPE,
        "isSynthetic": False,
        "source": source,
        "quality": quality,
        "limitations": list(LIMITATIONS),
        "cleaning": {
            "observedLabelCount": int(cleaning["observedLabelCount"]),
            "eligibleArrivalCount": int(cleaning["eligibleArrivalCount"]),
            "rawReportedArrivalCount": int(cleaning["rawReportedArrivalCount"]),
            "reportedWithoutActualCount": int(cleaning["reported_without_actual"]),
            "exclusionReasons": {
                key: int(value)
                for key, value in cleaning.items()
                if key in EXCLUSION_REASONS and int(value)
            },
            "excludedRuns": dict(sorted(excluded_runs.items())),
        },
    }
    return BuildResult(
        release=release,
        observations=observations,
        report=report,
        cleaning=dict(cleaning),
    )


def write_outputs(
    result: BuildResult,
    *,
    release_path: Path | None = None,
    observations_path: Path | None = None,
    report_path: Path | None = None,
) -> None:
    if release_path is not None:
        release_path = Path(release_path)
        release_path.parent.mkdir(parents=True, exist_ok=True)
        release_path.write_text(
            json.dumps(result.release, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    if observations_path is not None:
        observations_path = Path(observations_path)
        observations_path.parent.mkdir(parents=True, exist_ok=True)
        observations_path.write_text(
            json.dumps(result.observations, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    if report_path is not None:
        report_path = Path(report_path)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(result.report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
