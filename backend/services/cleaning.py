"""
cleaning.py
-----------
Small helper functions that clean ONE value at a time.
The ETL pipeline (etl.py) uses them on every row.
"""
import re
from datetime import datetime

import pandas as pd

VALID_PLATFORMS = [1, 2, 3, 4, 5, 6]

# Every timestamp format we know about. We try them one by one.
TIMESTAMP_FORMATS = [
    "%Y-%m-%d %H:%M:%S",   # 2026-11-02 08:15:00
    "%Y-%m-%d %H:%M",      # 2026-11-02 08:15
    "%Y-%m-%dT%H:%M:%S",   # 2026-11-02T08:15:00
    "%Y-%m-%dT%H:%M",      # 2026-11-02T08:15
    "%d/%m/%Y %H:%M",      # 02/11/2026 08:15
    "%d/%m/%Y %H:%M:%S",   # 02/11/2026 08:15:00
    "%d-%b-%Y %I:%M %p",   # 02-Nov-2026 08:15 AM
    "%d-%b-%Y %H:%M",      # 02-Nov-2026 08:15
]


def is_blank(value):
    """True if a value is empty, NaN or only spaces."""
    if value is None:
        return True
    if isinstance(value, float) and pd.isna(value):
        return True
    return str(value).strip() == "" or str(value).strip().lower() == "nan"


def standardize_platform(value):
    """
    Turn any platform label into a plain number.
        'P1' -> 1,  'PF-1' -> 1,  'Platform 1' -> 1,  'plat 1' -> 1,  '1' -> 1
    Returns None if the label is blank or not a real platform.
    """
    if is_blank(value):
        return None
    match = re.search(r"\d+", str(value))
    if not match:
        return None
    number = int(match.group())
    return number if number in VALID_PLATFORMS else None


def parse_timestamp(value):
    """
    Turn a timestamp written in any known format into a Python datetime.
    Returns None if the value is blank or cannot be understood.
    """
    if is_blank(value):
        return None
    text = str(value).strip()
    for fmt in TIMESTAMP_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def time_period(hour):
    """
    Group an hour of the day into a period.
    These boundaries are our own choice and can be changed here.
    """
    if hour is None or pd.isna(hour):
        return None
    hour = int(hour)
    if 5 <= hour < 12:
        return "Morning"
    if 12 <= hour < 17:
        return "Afternoon"
    if 17 <= hour < 21:
        return "Evening"
    return "Night"


def minutes_between(later, earlier):
    """Difference between two datetimes in minutes (1 decimal), or None."""
    if later is None or earlier is None or pd.isna(later) or pd.isna(earlier):
        return None
    return round((later - earlier).total_seconds() / 60, 1)
