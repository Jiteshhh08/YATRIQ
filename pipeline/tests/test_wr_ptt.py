from __future__ import annotations

from datetime import date

import pytest

from pipeline.release import _ordered_station_ids
from pipeline.wr_ptt import (
    STATIONS,
    ParsedTrain,
    ParseResult,
    _minutes,
    _time_tokens,
    build_rows,
    finalise_trains,
    parse_page,
)

ROW_TOP = 100
ROW_GAP = 14
HEADER_TOP = 60
CODE_TOP = 46


def _word(text: str, x: float, top: float, width: float = 30) -> dict:
    return {"text": text, "x0": x, "x1": x + width, "top": top}


class FakePage:
    def __init__(self, words: list[dict]) -> None:
        self._words = words

    def extract_words(self, **_kwargs) -> list[dict]:
        return self._words


def _station_words() -> list[dict]:
    words = []
    for index, station in enumerate(STATIONS):
        words.append(_word(station.aliases[0], 10, ROW_TOP + index * ROW_GAP, 90))
    return words


def _column_words(
    number: str,
    code: str,
    times: dict[int, str],
    column_x: float,
    *,
    spaced: bool = False,
) -> list[dict]:
    words = [_word(number, column_x, HEADER_TOP, 34), _word(code, column_x, CODE_TOP, 24)]
    for station_index, text in times.items():
        top = ROW_TOP + station_index * ROW_GAP
        if spaced:
            offset = 0
            for character in text:
                words.append(_word(character, column_x + offset, top, 6))
                offset += 7
        else:
            words.append(_word(text, column_x, top, 30))
    return words


def _page(columns: list[dict]) -> FakePage:
    words = _station_words()
    for column in columns:
        words.extend(
            _column_words(
                column["number"],
                column["code"],
                column["times"],
                column["x"],
                spaced=column.get("spaced", False),
            )
        )
    return FakePage(words)


def test_parse_page_reads_columns_and_keeps_travel_order() -> None:
    page = _page(
        [
            {
                "number": "90001",
                "code": "ADH",
                "x": 200,
                "times": {index: f"04:{index:02d}" for index in range(16)},
            },
            {
                "number": "90003",
                "code": "VR",
                "x": 300,
                "times": {0: "05:00", 15: "05:30", 28: "06:05"},
            },
        ]
    )

    trains = parse_page(page, "down", 0)

    assert [train.number for train in trains] == ["90001", "90003"]
    first, second = trains
    assert first.code == "ADH"
    assert first.stops[0][0] == 0
    assert first.last_station == 15
    assert first.stops[-1][1] == 4 * 60 + 15
    assert second.stops == [(0, 300), (15, 330), (28, 365)]
    assert first.warnings == []


def test_parse_page_reassembles_kerning_split_times() -> None:
    page = _page(
        [
            {
                "number": "90005",
                "code": "VR",
                "x": 200,
                "spaced": True,
                "times": {0: "04:51", 28: "05:20"},
            }
        ]
    )

    trains = parse_page(page, "down", 0)

    assert trains[0].stops == [(0, 291), (28, 320)]


def test_parse_page_rolls_over_midnight() -> None:
    page = _page(
        [
            {
                "number": "91001",
                "code": "VR",
                "x": 200,
                "times": {27: "23:50", 28: "00:05"},
            }
        ]
    )

    trains = parse_page(page, "down", 0)

    assert trains[0].stops == [(27, 23 * 60 + 50), (28, 24 * 60 + 5)]


def test_parse_page_rejects_missing_station_rows() -> None:
    page = FakePage(_column_words("90001", "VR", {0: "04:00"}, 200))

    with pytest.raises(ValueError, match="station rows"):
        parse_page(page, "down", 0)


def test_parse_page_rejects_unmatched_endpoint_codes() -> None:
    page = FakePage(
        _station_words()
        + _column_words("90001", "VR", {0: "04:00"}, 200)
        + _column_words("90003", "ADH", {0: "04:10"}, 300)
        + [_word("BVI", 400, CODE_TOP, 24)]
    )

    with pytest.raises(ValueError, match="endpoint codes"):
        parse_page(page, "down", 0)


def test_time_tokens_do_not_merge_distant_digits() -> None:
    words = [
        _word("1", 100, 100, 6),
        _word("2", 108, 100, 6),
        _word(":", 116, 100, 6),
        _word("3", 124, 100, 6),
        _word("0", 132, 100, 6),
        _word("4", 200, 100, 6),
        _word("5", 208, 100, 6),
        _word(":", 216, 100, 6),
        _word("1", 224, 100, 6),
        _word("0", 232, 100, 6),
    ]

    tokens = _time_tokens(words)

    assert sorted(text for text, _x, _top in tokens) == ["12:30", "45:10"]


def test_minutes_rejects_impossible_values() -> None:
    assert _minutes("24:00") == 24 * 60
    with pytest.raises(ValueError):
        _minutes("25:00")
    with pytest.raises(ValueError):
        _minutes("10:75")


def test_finalise_excludes_dahanu_services_before_stop_count_checks() -> None:
    result = ParseResult(direction="down", page_count=1)
    result.trains = [
        ParsedTrain(number="93001", direction="down", code="DRD", stops=[(28, 290)]),
        ParsedTrain(number="90002", direction="down", code="CCG", stops=[(28, 350), (0, 290)]),
        ParsedTrain(number="90003", direction="down", code="ADH", stops=[(0, 290), (14, 320)]),
        ParsedTrain(number="90004", direction="down", code="VR", stops=[(0, 290), (28, 360)]),
    ]

    finalised = finalise_trains(result)

    assert [train.number for train in finalised.trains] == ["90004"]
    reasons = {item["train"]: item["reason"] for item in finalised.excluded}
    assert "Dahanu" in reasons["93001"]
    assert "do not increase" in reasons["90002"]
    assert "does not match" in reasons["90003"]
    assert finalised.trains[0].warnings == []


def test_finalise_keeps_first_duplicate_and_reports_it() -> None:
    result = ParseResult(direction="up", page_count=1)
    result.trains = [
        ParsedTrain(number="92218", direction="up", code="VR", stops=[(28, 300), (0, 380)]),
        ParsedTrain(number="92218", direction="up", code="VR", stops=[(28, 400), (0, 480)]),
    ]

    finalised = finalise_trains(result)

    assert len(finalised.trains) == 1
    assert finalised.trains[0].stops[0][1] == 300
    assert any("duplicate train numbers" in warning for warning in finalised.warnings)


def test_build_rows_sets_terminal_columns() -> None:
    train = ParsedTrain(number="90001", direction="down", code="ADH", stops=[(0, 270), (15, 300)])

    rows = build_rows(
        [train],
        direction="down",
        service_date=date(2026, 12, 14),
        route_id="wr-churchgate-virar",
        route_name="Western Line",
        towards="Virar",
        timetable_version="wr-ptt-78-2026-05-01",
        source_id="wr-ptt-78-2026-05-01",
    )

    assert [row["station_sequence"] for row in rows] == [1, 2]
    assert rows[0]["scheduled_arrival"] is None
    assert rows[0]["scheduled_departure"].isoformat() == "2026-12-14T04:30:00+05:30"
    assert rows[-1]["scheduled_arrival"].isoformat() == "2026-12-14T05:00:00+05:30"
    assert rows[-1]["scheduled_departure"] is None
    assert rows[0]["service_id"] == "WR-DN-90001"
    assert {row["data_type"] for row in rows} == {"scheduled"}


def test_station_order_handles_mixed_stopping_patterns() -> None:
    def service(*station_ids: str) -> dict:
        return {"events": [{"stationId": station_id} for station_id in station_ids]}

    order = _ordered_station_ids(
        [
            service("a", "b", "d"),
            service("a", "c", "d"),
            service("b", "d"),
        ]
    )

    assert order == ["a", "b", "c", "d"]
