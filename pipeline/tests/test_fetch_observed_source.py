from __future__ import annotations

from pipeline.fetch_observed_source import (
    EXPECTED_HEADER_PREFIX,
    MIN_VALID_BYTES,
    SELECTED_TRAIN_NUMBERS,
    _looks_like_source_file,
    source_url,
    target_path,
)

def test_source_file_below_one_megabyte_is_not_considered_complete(tmp_path):
    path = tmp_path / "90011.csv"
    header = f"{EXPECTED_HEADER_PREFIX}\n".encode()
    path.write_bytes(header + b"x" * (500_000 - len(header)))

    assert path.stat().st_size < MIN_VALID_BYTES
    assert not _looks_like_source_file(path)


def test_selected_sample_is_stable_and_numeric():
    assert len(SELECTED_TRAIN_NUMBERS) == 100
    assert len(set(SELECTED_TRAIN_NUMBERS)) == 100
    assert all(number.isdigit() and len(number) == 5 for number in SELECTED_TRAIN_NUMBERS)
    assert SELECTED_TRAIN_NUMBERS[0] == "90014"
    assert SELECTED_TRAIN_NUMBERS[-1] == "94110"


def test_source_url_and_target_path(tmp_path):
    assert source_url("90011").endswith("/trains_1/90011.csv")
    assert target_path(tmp_path, "90011") == tmp_path / "90011.csv"
