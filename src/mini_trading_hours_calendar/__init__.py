"""Trading hours calendar for global stock exchanges.

This package exposes a small, dependency-free API for determining whether a
market is open at a given moment, and for computing its opening and closing
times on a given date. It handles weekend shifts (e.g. Friday/Saturday
weekends) and half-day sessions.
"""

from .core import (
    Exchange,
    Session,
    MarketStatus,
    HolidayCalendar,
    WeeklyHolidayCalendar,
    FixedHolidayCalendar,
    MarketCalendar,
)

__all__ = [
    "Exchange",
    "Session",
    "MarketStatus",
    "HolidayCalendar",
    "WeeklyHolidayCalendar",
    "FixedHolidayCalendar",
    "MarketCalendar",
]
