"""YATRIQ timetable ingestion pipeline.

The pipeline only accepts scheduled timetable data. It does not accept,
derive, or fabricate observed train-running events.
"""

from .schema import IST, SOURCE_COLUMNS

__all__ = ["IST", "SOURCE_COLUMNS"]
