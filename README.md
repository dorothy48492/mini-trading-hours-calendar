# mini-trading-hours-calendar

A dependency-free Python library that determines market open and close times for stock exchanges, including weekend shifts and half-day sessions.

## Usage

```python
from datetime import date, datetime, time
from mini_trading_hours_calendar import (
    Exchange,
    Session,
    MarketCalendar,
    WeeklyHolidayCalendar,
    MarketStatus,
)

# A regular session and a half-day session.
regular = Session(time(9, 30), time(16, 0))
half = Session(time(9, 30), time(13, 0), is_half_day=True)

# An exchange that observes Friday/Saturday weekends.
exchange = Exchange("TEST", regular, half)
calendar = MarketCalendar(
    exchange,
    holiday_calendar=WeeklyHolidayCalendar(weekend=(4, 5)),
    half_day_predicate=lambda d: d == date(2024, 7, 3),
)

# Query the calendar.
print(calendar.is_trading_day(date(2024, 7, 5)))      # True
print(calendar.open_time(date(2024, 7, 5)))           # 09:30:00
print(calendar.close_time(date(2024, 7, 3)))          # 13:00:00
print(calendar.status(datetime(2024, 7, 5, 10, 0)))   # MarketStatus.OPEN
print(calendar.next_open(datetime(2024, 7, 5, 10, 0)))  # 2024-07-07 09:30:00
```

## Why this exists

Market calendars are deceptively hard because the rules vary by exchange: some
markets close on Friday and Saturday, some have half days before holidays, and
some have ad-hoc closures. A general-purpose timezone library is overkill for
computing a session window, and pulling in the IANA database is not always
possible. This library keeps the model small: an `Exchange` knows its session
times, a `HolidayCalendar` knows which days are closed, and a `MarketCalendar`
combines the two. The trade-off is that all times are naive local times; callers
that need UTC must convert before calling. In exchange, the library has no
third-party dependencies and is trivial to test deterministically.

## The awkward edge

`MarketCalendar.status` treats the closing instant as *after hours*: a session
covers `[open_time, close_time)`. This half-open interval avoids ambiguity at
the closing bell, but it means `status(datetime(2024, 7, 5, 16, 0))` returns
`MarketStatus.AFTER_HOURS`, not `OPEN`. If you need the opposite convention,
compare with `session.close_time` directly.

## API

- `Session(open_time, close_time, is_half_day=False)`
- `Exchange(name, regular, half_day=None)`
- `MarketStatus` with members `OPEN`, `CLOSED`, `PRE_MARKET`, `AFTER_HOURS`
- `HolidayCalendar`
- `WeeklyHolidayCalendar(weekend=(5, 6))`
- `FixedHolidayCalendar(holidays=())`
- `MarketCalendar(exchange, holiday_calendar=None, half_day_predicate=None)`
  - `is_trading_day(day)`
  - `is_half_day(day)`
  - `session_on(day)`
  - `open_time(day)`
  - `close_time(day)`
  - `status(moment)`
  - `next_open(moment)`

## Design notes

The window stores values eagerly rather than keeping running aggregates. Running
sums drift with floating point over long streams, and recomputing from a small
buffer is cheap enough that the drift is not worth the speed.

