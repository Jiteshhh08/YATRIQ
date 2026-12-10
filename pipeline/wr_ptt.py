"""Parse the Western Railway pocket timetable (PTT) PDFs into schedule rows.

The official Mumbai suburban timetable is published as station-by-train grids.
Each column is one train: the first populated station is its origin, the last is
its destination, and every cell holds a single time. That single time is the
departure at through stations and the arrival at the destination; the PTT does
not publish separate arrival and departure minutes.

This parser therefore records the published minute as both the scheduled
arrival and departure at intermediate stations. That is a data-modelling
assumption, documented in the release metadata, not an observation.

The parser is deliberately strict: a page that does not match the expected
layout, a column whose times do not increase, or an endpoint that disagrees with
the printed destination/origin code is reported instead of guessed.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable, Mapping

from .schema import IST

TIME_RE = re.compile(r"^\d{1,2}:\d{2}$")
TRAIN_NUMBER_RE = re.compile(r"^\d{4,6}[A-Z]?$")
CODE_RE = re.compile(r"^[A-Z]{2,4}$")
SINGLE_CHAR_RE = re.compile(r"^[\d:]$")

# Station codes used in the header rows. DRD lies beyond the Virar table and is
# used to exclude trains that continue into the separately published Dahanu
# section.
STATION_CODES = {
    "CCG": "st-churchgate",
    "MEL": "st-marine-lines",
    "CRM": "st-charni-road",
    "GTR": "st-grant-road",
    "BCL": "st-mumbai-central",
    "MX": "st-mahalaxmi",
    "PL": "st-lower-parel",
    "PBD": "st-prabhadevi",
    "DDR": "st-dadar",
    "MRU": "st-matunga-road",
    "MM": "st-mahim-junction",
    "BA": "st-bandra",
    "KHAR": "st-khar-road",
    "STC": "st-santacruz",
    "VLP": "st-vile-parle",
    "ADH": "st-andheri",
    "JOS": "st-jogeshwari",
    "RMAR": "st-ram-mandir",
    "GMN": "st-goregaon",
    "MDD": "st-malad",
    "KILE": "st-kandivali",
    "BVI": "st-borivali",
    "DIC": "st-dahisar",
    "MIRA": "st-mira-road",
    "BYR": "st-bhayandar",
    "NIG": "st-naigaon",
    "BSR": "st-vasai-road",
    "NSP": "st-nalasopara",
    "VR": "st-virar",
    "DRD": "station-dahanu-road",
}


@dataclass(frozen=True)
class StationSpec:
    station_id: str
    name: str
    aliases: tuple[str, ...]


# Ordered Churchgate -> Virar. The UP timetable prints the same stations in the
# opposite order; the parser reads the page order, so travel order is preserved.
STATIONS: tuple[StationSpec, ...] = (
    StationSpec("st-churchgate", "Churchgate", ("CHURCHGATE",)),
    StationSpec("st-marine-lines", "Marine Lines", ("MARINELINES",)),
    StationSpec("st-charni-road", "Charni Road", ("CHARNIROAD",)),
    StationSpec("st-grant-road", "Grant Road", ("GRANTROAD",)),
    StationSpec("st-mumbai-central", "Mumbai Central", ("MBAICENTRAL", "MBAICENTRALL")),
    StationSpec("st-mahalaxmi", "Mahalaxmi", ("MAHALAKSHMI", "MAHALAXMI")),
    StationSpec("st-lower-parel", "Lower Parel", ("LOWERPAREL",)),
    StationSpec("st-prabhadevi", "Prabhadevi", ("PRABHADEVI",)),
    StationSpec("st-dadar", "Dadar", ("DADAR",)),
    StationSpec("st-matunga-road", "Matunga Road", ("MATUNGAROAD",)),
    StationSpec("st-mahim-junction", "Mahim Junction", ("MAHIMJN", "MAHIMJUNCTION")),
    StationSpec("st-bandra", "Bandra", ("BANDRA",)),
    StationSpec("st-khar-road", "Khar Road", ("KHARROAD",)),
    StationSpec("st-santacruz", "Santacruz", ("SANTACRUZ",)),
    StationSpec("st-vile-parle", "Vile Parle", ("VILEPARLE",)),
    StationSpec("st-andheri", "Andheri", ("ANDHERI",)),
    StationSpec("st-jogeshwari", "Jogeshwari", ("JOGESHWARI",)),
    StationSpec("st-ram-mandir", "Ram Mandir", ("RAMMANDIR",)),
    StationSpec("st-goregaon", "Goregaon", ("GOREGAON",)),
    StationSpec("st-malad", "Malad", ("MALAD",)),
    StationSpec("st-kandivali", "Kandivali", ("KANDIVLI", "KANDIVALI")),
    StationSpec("st-borivali", "Borivali", ("BORIVALI",)),
    StationSpec("st-dahisar", "Dahisar", ("DAHISAR",)),
    StationSpec("st-mira-road", "Mira Road", ("MIRAROAD",)),
    StationSpec("st-bhayandar", "Bhayandar", ("BHAYANDAR",)),
    StationSpec("st-naigaon", "Naigaon", ("NAIGAON",)),
    StationSpec("st-vasai-road", "Vasai Road", ("VASAIROAD",)),
    StationSpec("st-nalasopara", "Nalasopara", ("NALLASOPARA", "NALASOPARA")),
    StationSpec("st-virar", "Virar", ("VIRAR",)),
)

STATION_INDEX_BY_ALIAS = {
    alias: index for index, spec in enumerate(STATIONS) for alias in spec.aliases
}

DIRECTION_LABEL = {"down": "DN", "up": "UP"}


def normalise_text(text: str) -> str:
    return re.sub(r"[^A-Z]", "", text.upper())


@dataclass
class ParsedTrain:
    number: str
    direction: str
    code: str | None
    stops: list[tuple[int, int]] = field(default_factory=list)  # (station index, minutes)
    page: int = 0
    warnings: list[str] = field(default_factory=list)

    @property
    def first_station(self) -> int | None:
        return self.stops[0][0] if self.stops else None

    @property
    def last_station(self) -> int | None:
        return self.stops[-1][0] if self.stops else None

    @property
    def duration_minutes(self) -> int | None:
        if len(self.stops) < 2:
            return None
        return self.stops[-1][1] - self.stops[0][1]


@dataclass
class ParseResult:
    direction: str
    page_count: int
    trains: list[ParsedTrain] = field(default_factory=list)
    excluded: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def stats(self) -> dict:
        return {
            "direction": self.direction,
            "pageCount": self.page_count,
            "parsedTrainCount": len(self.trains),
            "excludedTrainCount": len(self.excluded),
            "warningCount": len(self.warnings),
        }


def _left_lines(words: Iterable[Mapping]) -> dict[float, list[Mapping]]:
    lines: dict[float, list[Mapping]] = defaultdict(list)
    for word in words:
        if word["top"] > 90:
            lines[round(word["top"] / 2) * 2].append(word)
    return lines


def _station_rows(words: Iterable[Mapping]) -> list[tuple[float, int]]:
    """Return (y, canonical station index) for each printed station row."""
    rows: list[tuple[float, int]] = []
    for top, line in sorted(_left_lines(words).items()):
        ordered = sorted(line, key=lambda word: word["x0"])
        cumulative = ""
        matched: int | None = None
        for word in ordered:
            cumulative += normalise_text(word["text"])
            if cumulative in STATION_INDEX_BY_ALIAS:
                matched = STATION_INDEX_BY_ALIAS[cumulative]
            elif matched is not None:
                break
        if matched is not None:
            rows.append((top, matched))
    return rows


def _header(words: Iterable[Mapping]) -> tuple[list[Mapping], list[Mapping]]:
    """Return train-number words and destination/origin code words, both ordered by x."""
    numbers = sorted(
        [
            word
            for word in words
            if 40 <= word["top"] <= 90 and word["x0"] > 100 and TRAIN_NUMBER_RE.match(word["text"])
        ],
        key=lambda word: word["x0"],
    )
    if not numbers:
        return [], []
    header_top = min(word["top"] for word in numbers)
    codes = sorted(
        [
            word
            for word in words
            if word["top"] < header_top
            and word["x0"] > 100
            and CODE_RE.match(word["text"])
            and word["text"] not in {"DN", "UP", "CAR"}
        ],
        key=lambda word: word["x0"],
    )
    return numbers, codes


def _time_tokens(words: Iterable[Mapping]) -> list[tuple[str, float, float]]:
    """Return (time, x center, y) including times split by character spacing."""
    tokens: list[tuple[str, float, float]] = []
    singles: list[Mapping] = []
    for word in words:
        if TIME_RE.match(word["text"]):
            tokens.append((word["text"], (word["x0"] + word["x1"]) / 2, word["top"]))
        elif SINGLE_CHAR_RE.match(word["text"]):
            singles.append(word)

    # Group kerning-split digits that sit on the same line within a few pixels.
    by_line: dict[float, list[Mapping]] = defaultdict(list)
    for word in singles:
        by_line[round(word["top"] * 2) / 2].append(word)
    for line in by_line.values():
        ordered = sorted(line, key=lambda word: word["x0"])
        cluster: list[Mapping] = []
        for word in ordered:
            if cluster and word["x0"] - cluster[-1]["x1"] > 8:
                merged = "".join(part["text"] for part in cluster)
                if TIME_RE.match(merged):
                    tokens.append(
                        (
                            merged,
                            sum((part["x0"] + part["x1"]) / 2 for part in cluster) / len(cluster),
                            cluster[0]["top"],
                        )
                    )
                cluster = []
            cluster.append(word)
        if cluster:
            merged = "".join(part["text"] for part in cluster)
            if TIME_RE.match(merged):
                tokens.append(
                    (
                        merged,
                        sum((part["x0"] + part["x1"]) / 2 for part in cluster) / len(cluster),
                        cluster[0]["top"],
                    )
                )
    return tokens


def _minutes(text: str) -> int:
    hour, minute = (int(part) for part in text.split(":"))
    if hour > 24 or minute > 59:
        raise ValueError(f"invalid timetable time '{text}'")
    return hour * 60 + minute


def _match_code(code_word: Mapping | None, number_word: Mapping) -> tuple[str | None, float | None]:
    if code_word is None:
        return None, None
    number_center = (number_word["x0"] + number_word["x1"]) / 2
    code_center = (code_word["x0"] + code_word["x1"]) / 2
    return code_word["text"], round(abs(code_center - number_center), 1)


def parse_page(page, direction: str, page_index: int = 0) -> list[ParsedTrain]:
    words = page.extract_words()
    stations = _station_rows(words)
    numbers, codes = _header(words)
    if len(stations) != len(STATIONS):
        raise ValueError(
            f"page {page_index}: found {len(stations)} station rows, expected {len(STATIONS)}"
        )
    if not numbers:
        raise ValueError(f"page {page_index}: no train numbers found")
    if len(codes) != len(numbers):
        raise ValueError(
            f"page {page_index}: {len(numbers)} train numbers but {len(codes)} endpoint codes"
        )

    trains: list[ParsedTrain] = []
    for number_word in numbers:
        center = (number_word["x0"] + number_word["x1"]) / 2
        train = ParsedTrain(number=number_word["text"], direction=direction, code=None, page=page_index)

        code_word = min(codes, key=lambda word: abs((word["x0"] + word["x1"]) / 2 - center))
        code, code_dx = _match_code(code_word, number_word)
        train.code = code
        if code_dx is not None and code_dx > 20:
            train.warnings.append(f"endpoint code {code} is {code_dx}px from the train number")

        cells: list[tuple[int, str]] = []
        for text, x, top in _time_tokens(words):
            if abs(x - center) > 24:
                continue
            station_y, station_index = min(stations, key=lambda pair: abs(pair[0] - top))
            if abs(station_y - top) > 8:
                continue
            cells.append((station_index, text))

        # Keep travel order: station rows are printed in travel order.
        cells.sort(key=lambda cell: next(y for y, index in stations if index == cell[0]))
        deduped: list[tuple[int, str]] = []
        for station_index, text in cells:
            if deduped and deduped[-1][0] == station_index:
                if deduped[-1][1] != text:
                    train.warnings.append(
                        f"two times at {STATIONS[station_index].name}: {deduped[-1][1]} / {text}"
                    )
                continue
            deduped.append((station_index, text))

        previous: int | None = None
        day_offset = 0
        for station_index, text in deduped:
            value = _minutes(text) + day_offset
            if previous is not None and value < previous - 12 * 60:
                day_offset += 24 * 60
                value += 24 * 60
            if previous is not None and value <= previous:
                train.warnings.append(
                    f"times do not increase between {STATIONS[deduped[len(train.stops) - 1][0]].name} "
                    f"and {STATIONS[station_index].name}"
                )
            previous = value
            train.stops.append((station_index, value))

        if len(train.stops) < 2:
            train.warnings.append("fewer than two stops")
        trains.append(train)
    return trains


def parse_ptt(path: Path, direction: str) -> ParseResult:
    """Parse one PTT PDF and drop trains whose endpoint is outside the table."""
    import pdfplumber

    result = ParseResult(direction=direction, page_count=0)
    with pdfplumber.open(path) as pdf:
        result.page_count = len(pdf.pages)
        for page_index, page in enumerate(pdf.pages):
            try:
                trains = parse_page(page, direction, page_index)
            except ValueError as error:
                result.warnings.append(str(error))
                continue
            result.trains.extend(trains)

    return finalise_trains(result)


def finalise_trains(result: ParseResult) -> ParseResult:
    """Drop duplicate, out-of-scope, or internally inconsistent train columns.

    Filtering is separate from PDF reading so the rules can be tested without a
    real PDF. Every dropped column is recorded with a reason in ``excluded``;
    nothing is repaired or guessed.
    """
    direction = result.direction
    seen: Counter = Counter(train.number for train in result.trains)
    duplicates = sorted(number for number, count in seen.items() if count > 1)
    if duplicates:
        result.warnings.append(
            f"duplicate train numbers across pages: {', '.join(duplicates[:10])}"
        )
        first_occurrence: dict[str, ParsedTrain] = {}
        for train in result.trains:
            first_occurrence.setdefault(train.number, train)
        result.trains = list(first_occurrence.values())

    kept: list[ParsedTrain] = []
    for train in result.trains:
        if train.code is None:
            result.excluded.append({"train": train.number, "reason": "no endpoint code"})
            continue
        if train.code == "DRD":
            result.excluded.append(
                {"train": train.number, "reason": "continues to/from Dahanu Road, outside this table"}
            )
            continue
        expected_station = STATION_CODES.get(train.code)
        if expected_station is None:
            result.excluded.append(
                {"train": train.number, "reason": f"unknown endpoint code '{train.code}'"}
            )
            continue
        if len(train.stops) < 2:
            result.excluded.append({"train": train.number, "reason": "fewer than two stops"})
            continue
        backwards = [
            (STATIONS[earlier[0]].name, STATIONS[later[0]].name)
            for earlier, later in zip(train.stops, train.stops[1:])
            if later[1] <= earlier[1]
        ]
        if backwards:
            first = backwards[0]
            result.excluded.append(
                {
                    "train": train.number,
                    "reason": f"published times do not increase ({first[0]} to {first[1]})",
                }
            )
            continue
        endpoint = train.last_station if direction == "down" else train.first_station
        if STATIONS[endpoint].station_id != expected_station:
            result.excluded.append(
                {
                    "train": train.number,
                    "reason": (
                        f"endpoint code '{train.code}' does not match parsed endpoint "
                        f"'{STATIONS[endpoint].name}'"
                    ),
                }
            )
            continue
        new_warnings = [
            f"{train.number}: {warning}"
            for warning in train.warnings
            if f"{train.number}: {warning}" not in result.warnings
        ]
        result.warnings.extend(new_warnings)
        kept.append(train)

    result.trains = kept
    return result


def build_rows(
    trains: Iterable[ParsedTrain],
    *,
    direction: str,
    service_date: date,
    route_id: str,
    route_name: str,
    towards: str,
    timetable_version: str,
    source_id: str,
) -> list[dict]:
    """Convert parsed trains into timetable rows accepted by validate_timetable."""
    rows: list[dict] = []
    base = datetime(service_date.year, service_date.month, service_date.day, tzinfo=IST)
    prefix = DIRECTION_LABEL[direction]

    for train in trains:
        service_id = f"WR-{prefix}-{train.number}"
        events = []
        for sequence, (station_index, minutes) in enumerate(train.stops, start=1):
            events.append((sequence, STATIONS[station_index], base + timedelta(minutes=minutes)))

        for position, (sequence, station, moment) in enumerate(events):
            is_origin = position == 0
            is_terminus = position == len(events) - 1
            rows.append(
                {
                    "source_id": source_id,
                    "timetable_version": timetable_version,
                    "route_id": route_id,
                    "route_name": route_name,
                    "direction": direction,
                    "towards": towards,
                    "service_id": service_id,
                    "service_date": service_date,
                    "station_id": station.station_id,
                    "station_name": station.name,
                    "station_sequence": sequence,
                    "scheduled_arrival": None if is_origin else moment,
                    "scheduled_departure": None if is_terminus else moment,
                    "data_type": "scheduled",
                }
            )
    return rows
