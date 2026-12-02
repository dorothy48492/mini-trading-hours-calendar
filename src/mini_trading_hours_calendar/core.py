"""Core types for the trading hours calendar.

Design decisions:

* All times are naive ``datetime.datetime`` objects in the local time of the
  exchange. We do not attempt timezone conversion because doing so correctly
  requires the IANA tz database, which is not available in the standard
  library. Callers that need UTC are expected to convert before calling.
* A trading day is defined by a ``Session`` (open time, close time, and a flag
  for half days). The calendar decides *which* days are trading days; the
  exchange decides *when* the session runs on those days.
* The ``now`` used for status queries is supplied by the caller, so the library
  never reads the wall clock. This keeps tests deterministic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from enum import Enum, auto
from typing import Iterable, List, Optional, Sequence, Set, Tuple


class MarketStatus(Enum):
    """The state of a market at a particular instant."""

    OPEN = auto()
    CLOSED = auto()
    PRE_MARKET = auto()
    AFTER_HOURS = auto()


@dataclass(frozen=True)
class Session:
    """A single trading session on a given day.

    ``open_time`` and ``close_time`` are local exchange times. A session is
    considered open for the half-open interval ``[open_time, close_time)``;
    this avoids ambiguity at exactly the closing bell.
    """

    open_time: time
    close_time: time
    is_half_day: bool = False

    def __post_init__(self) -> None:
        if self.open_time >= self.close_time:
            raise ValueError(
                f"open_time {self.open_time} must be before close_time {self.close_time}"
            )

    def contains(self, moment: datetime) -> bool:
        """Return True if ``moment`` falls within this session."""
        t = moment.time()
        return self.open_time <= t < self.close_time

    def duration(self) -> timedelta:
        """Length of the session as a timedelta."""
        open_dt = datetime.combine(date.min, self.open_time)
        close_dt = datetime.combine(date.min, self.close_time)
        return close_dt - open_dt


class HolidayCalendar:
    """Interface for deciding whether a date is a holiday.

    Implementations must be deterministic and side-effect free. The base class
    treats every date as a trading day, which is useful as a default.
    """

    def is_holiday(self, day: date) -> bool:  # pragma: no cover - trivial
        return False


class WeeklyHolidayCalendar(HolidayCalendar):
    """A calendar where the weekend is a set of weekday numbers.

    ``weekend`` uses Python's ``date.weekday()`` convention: Monday is 0 and
    Sunday is 6. The default is Saturday and Sunday. Some exchanges (notably
    in the Middle East) use Friday and Saturday, which is why this is
    configurable rather than hard-coded.
    """

    def __init__(self, weekend: Iterable[int] = (5, 6)) -> None:
        weekend_set = set(weekend)
        for day in weekend_set:
            if not 0 <= day <= 6:
                raise ValueError(f"weekday must be in 0..6, got {day}")
        self._weekend = weekend_set

    @property
    def weekend(self) -> Set[int]:
        return set(self._weekend)

    def is_holiday(self, day: date) -> bool:
        return day.weekday() in self._weekend


class FixedHolidayCalendar(HolidayCalendar):
    """A calendar with a fixed set of holiday dates.

    This is intentionally simple: it does not attempt to compute moveable
    feasts. Callers that need those can compose their own ``HolidayCalendar``.
    """

    def __init__(self, holidays: Iterable[date] = ()) -> None:
        self._holidays = frozenset(holidays)

    def is_holiday(self, day: date) -> bool:
        return day in self._holidays


@dataclass(frozen=True)
class Exchange:
    """An exchange with a regular session and an optional half-day session.

    ``regular`` applies on normal trading days. ``half_day`` applies on days
    that the calendar marks as half days. If ``half_day`` is ``None`` the
    regular session is used even on half days.
    """

    name: str
    regular: Session
    half_day: Optional[Session] = None

    def session_for(self, is_half_day: bool) -> Session:
        """Return the session that applies on this kind of day."""
        if is_half_day and self.half_day is not None:
            return self.half_day
        return self.regular


class MarketCalendar:
    """Combines an exchange with holiday and half-day rules.

    The calendar answers two questions:

    * Is the market open at a given ``datetime``?
    * What are the open and close times on a given ``date``?

    Half-day rules are expressed as a predicate over the date. This keeps the
    library small while still supporting the common cases (e.g. the day before
    a holiday, or a specific list of dates).
    """

    def __init__(
        self,
        exchange: Exchange,
        holiday_calendar: Optional[HolidayCalendar] = None,
        half_day_predicate=None,
    ) -> None:
        self.exchange = exchange
        self.holiday_calendar = holiday_calendar or WeeklyHolidayCalendar()
        if half_day_predicate is None:
            self._is_half_day = lambda _day: False
        else:
            self._is_half_day = half_day_predicate

    def is_trading_day(self, day: date) -> bool:
        """Return True if the market trades on ``day``."""
        return not self.holiday_calendar.is_holiday(day)

    def is_half_day(self, day: date) -> bool:
        """Return True if ``day`` is a trading day with a shortened session."""
        return self.is_trading_day(day) and self._is_half_day(day)

    def session_on(self, day: date) -> Optional[Session]:
        """Return the session for ``day``, or None if the market is closed."""
        if not self.is_trading_day(day):
            return None
        return self.exchange.session_for(self.is_half_day(day))

    def open_time(self, day: date) -> Optional[time]:
        """Return the opening time on ``day``, or None if closed."""
        session = self.session_on(day)
        return session.open_time if session else None

    def close_time(self, day: date) -> Optional[time]:
        """Return the closing time on ``day``, or None if closed."""
        session = self.session_on(day)
        return session.close_time if session else None

    def status(self, moment: datetime) -> MarketStatus:
        """Return the market status at ``moment``.

        The status is computed by comparing ``moment`` to the session for its
        date. Pre-market and after-hours are only reported when the market
        actually trades that day; otherwise the status is CLOSED.
        """
        session = self.session_on(moment.date())
        if session is None:
            return MarketStatus.CLOSED
        if session.contains(moment):
            return MarketStatus.OPEN
        if moment.time() < session.open_time:
            return MarketStatus.PRE_MARKET
        return MarketStatus.AFTER_HOURS

    def next_open(self, moment: datetime) -> Optional[datetime]:
        """Return the next opening datetime strictly after ``moment``.

        The search is bounded to 14 days to keep the function total and
        predictable; if no session is found within that window, return None.
        """
        for offset in range(0, 15):
            day = moment.date() + timedelta(days=offset)
            session = self.session_on(day)
            if session is None:
                continue
            candidate = datetime.combine(day, session.open_time)
            if candidate > moment:
                return candidate
        return None
