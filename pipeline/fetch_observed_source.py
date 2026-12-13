"""Download the local-only third-party observed source files.

The source is ``yadavsaurabh/indian-railways-runs`` on Hugging Face, declared
GPL-3.0 by its dataset card. Nothing downloaded here is committed: the raw CSVs
land in ``data/raw/whereismytrain/trains`` and stay Git-ignored.

Only the 100 full-corridor slow-EMU train files selected for the
Churchgate-Andheri research sample are fetched. Selection was based on trains
that (a) ran the full 16-station corridor, (b) had data both before 2025 and
after 2025-12-01, and (c) were evenly spaced across the suburban train-number
range. The resulting sample covers 2024-01-01 onward; the model uses the
2026-01-01 to 2026-08-31 window.

Usage
-----
    python -m pipeline.fetch_observed_source

Use ``--train-numbers`` to fetch a smaller subset for a quick check, and
``--output-dir`` to place the files elsewhere. Existing files larger than
1 MB are skipped, so the command is safe to re-run after a partial download.
"""

from __future__ import annotations

import argparse
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

BASE_URL = (
    "https://huggingface.co/datasets/yadavsaurabh/indian-railways-runs/resolve/main/trains_1"
)
DEFAULT_OUTPUT_DIR = Path("data/raw/whereismytrain/trains")
MIN_VALID_BYTES = 1_000_000
EXPECTED_HEADER_PREFIX = "date,train_no,train_name"

# Full-corridor Churchgate-Andheri EMU sample, evenly spaced across the
# suburban 9xxxx numbering range. Kept stable so the local evaluation can be
# reproduced; changing it changes the training and holdout populations.
SELECTED_TRAIN_NUMBERS = (
    "90014", "90029", "90036", "90045", "90051", "90064", "90076", "90082",
    "90110", "90115", "90124", "90131", "90144", "90157", "90161", "90175",
    "90187", "90197", "90202", "90210", "90219", "90225", "90236", "90251",
    "90256", "90265", "90276", "90278", "90285", "90291", "90301", "90305",
    "90320", "90325", "90341", "90352", "90362", "90366", "90380", "90384",
    "90390", "90396", "90409", "90413", "90418", "90427", "90433", "90445",
    "90459", "90465", "90475", "90487", "90493", "90497", "90505", "90517",
    "90527", "90543", "90555", "90565", "90580", "90593", "90611", "90623",
    "90636", "90656", "90669", "90676", "90682", "90697", "90705", "90713",
    "90738", "90746", "90781", "90808", "90813", "90827", "90831", "90845",
    "90850", "90881", "90902", "90912", "90917", "90923", "90943", "90949",
    "90965", "90977", "90996", "91014", "91020", "91039", "94003", "94009",
    "94029", "94047", "94052", "94110",
)


def source_url(train_number: str) -> str:
    return f"{BASE_URL}/{train_number}.csv"


def target_path(output_dir: Path, train_number: str) -> Path:
    return output_dir / f"{train_number}.csv"


def _looks_like_source_file(path: Path) -> bool:
    if not path.exists() or path.stat().st_size < MIN_VALID_BYTES:
        return False
    with path.open(encoding="utf-8", errors="replace") as handle:
        header = handle.readline()
    return header.startswith(EXPECTED_HEADER_PREFIX)


def fetch_one(train_number: str, output_dir: Path) -> tuple[str, str]:
    """Download one train file; return (train_number, status)."""
    target = target_path(output_dir, train_number)
    if _looks_like_source_file(target):
        return train_number, "skipped"

    partial = target.with_suffix(".csv.part")
    try:
        request = urllib.request.Request(
            source_url(train_number),
            headers={"User-Agent": "yatriq-local-research/1.0"},
        )
        with urllib.request.urlopen(request, timeout=120) as response:
            if response.status != 200:
                raise urllib.error.HTTPError(
                    source_url(train_number), response.status, "unexpected status", None, None
                )
            payload = response.read()
        if len(payload) < MIN_VALID_BYTES:
            raise ValueError(f"response was only {len(payload)} bytes")
        header = payload[:200].split(b"\n", 1)[0].decode("utf-8", "replace")
        if not header.startswith(EXPECTED_HEADER_PREFIX):
            raise ValueError("unexpected CSV header")
        partial.write_bytes(payload)
        partial.replace(target)
        return train_number, "downloaded"
    except (OSError, ValueError, urllib.error.URLError) as error:
        partial.unlink(missing_ok=True)
        return train_number, f"failed: {error}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Download the local-only third-party observed source CSVs. "
            "The dataset is Git-ignored and is not redistributed by this repository."
        )
    )
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument(
        "--train-numbers",
        nargs="+",
        default=list(SELECTED_TRAIN_NUMBERS),
        metavar="NUMBER",
        help="Train numbers to fetch instead of the documented 100-train sample.",
    )
    parser.add_argument("--concurrency", type=int, default=4)
    args = parser.parse_args(argv)

    train_numbers = []
    for value in args.train_numbers:
        number = str(value).strip()
        if not number.isdigit():
            print(f"ERROR: train number '{value}' is not numeric.", file=sys.stderr)
            return 2
        train_numbers.append(number)
    if len(set(train_numbers)) != len(train_numbers):
        print("ERROR: duplicate train numbers supplied.", file=sys.stderr)
        return 2
    if args.concurrency < 1:
        print("ERROR: --concurrency must be at least 1.", file=sys.stderr)
        return 2

    args.output_dir.mkdir(parents=True, exist_ok=True)
    counts = {"downloaded": 0, "skipped": 0, "failed": 0}
    failures = []
    workers = min(args.concurrency, len(train_numbers))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(fetch_one, number, args.output_dir) for number in train_numbers]
        for future in as_completed(futures):
            number, status = future.result()
            if status == "downloaded":
                counts["downloaded"] += 1
            elif status == "skipped":
                counts["skipped"] += 1
            else:
                counts["failed"] += 1
                failures.append(f"{number}: {status}")
            print(f"{number}: {status}")

    print(
        "Summary: "
        f"{counts['downloaded']} downloaded, {counts['skipped']} skipped, "
        f"{counts['failed']} failed. Files live in {args.output_dir} and are Git-ignored."
    )
    if failures:
        for failure in failures:
            print(f"  {failure}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
