import unittest
from datetime import date, datetime, time

from mini_trading_hours_calendar import (
    Exchange,
    Session,
    MarketStatus,
    HolidayCalendar,
    WeeklyHolidayCalendar,
    FixedHolidayCalendar,
    MarketCalendar,
)


class SessionTests(unittest.TestCase):
    def test_session_contains_is_half_open(self):
        session = Session(time(9, 30), time(16, 0))
        self.assertTrue(session.contains(datetime(2024, 1, 2, 9, 30)))
        self.assertTrue(session.contains(datetime(2024, 1, 2, 15, 59, 59)))
        self.assertFalse(session.contains(datetime(2024, 1, 2, 16, 0)))
        self.assertFalse(session.contains(datetime(2024, 1, 2, 9, 29, 59)))

    def test_session_duration(self):
        session = Session(time(9, 30), time(16, 0))
        self.assertEqual(session.duration().total_seconds(), 6.5 * 3600)

    def test_session_rejects_inverted_times(self):
        with self.assertRaises(ValueError):
            Session(time(16, 0), time(9, 30))


class HolidayCalendarTests(unittest.TestCase):
    def test_weekly_holiday_default_weekend(self):
        cal = WeeklyHolidayCalendar()
        self.assertTrue(cal.is_holiday(date(2024, 1, 6)))  # Saturday
        self.assertTrue(cal.is_holiday(date(2024, 1, 7)))  # Sunday
        self.assertFalse(cal.is_holiday(date(2024, 1, 8)))  # Monday

    def test_weekly_holiday_custom_weekend(self):
        cal = WeeklyHolidayCalendar(weekend=(4, 5))  # Friday, Saturday
        self.assertTrue(cal.is_holiday(date(2024, 1, 5)))  # Friday
        self.assertTrue(cal.is_holiday(date(2024, 1, 6)))  # Saturday
        self.assertFalse(cal.is_holiday(date(2024, 1, 7)))  # Sunday

    def test_weekly_holiday_rejects_bad_weekday(self):
        with self.assertRaises(ValueError):
            WeeklyHolidayCalendar(weekend=(7,))

    def test_fixed_holiday(self):
        cal = FixedHolidayCalendar([date(2024, 7, 4)])
        self.assertTrue(cal.is_holiday(date(2024, 7, 4)))
        self.assertFalse(cal.is_holiday(date(2024, 7, 5)))


class ExchangeTests(unittest.TestCase):
    def test_session_for_uses_half_day_when_available(self):
        regular = Session(time(9, 30), time(16, 0))
        half = Session(time(9, 30), time(13, 0), is_half_day=True)
        exchange = Exchange("TEST", regular, half)
        self.assertEqual(exchange.session_for(False), regular)
        self.assertEqual(exchange.session_for(True), half)

    def test_session_for_falls_back_to_regular(self):
        regular = Session(time(9, 30), time(16, 0))
        exchange = Exchange("TEST", regular)
        self.assertEqual(exchange.session_for(True), regular)


class MarketCalendarTests(unittest.TestCase):
    def setUp(self):
        self.regular = Session(time(9, 30), time(16, 0))
        self.half = Session(time(9, 30), time(13, 0), is_half_day=True)
        self.exchange = Exchange("TEST", self.regular, self.half)
        self.calendar = MarketCalendar(
            self.exchange,
            holiday_calendar=WeeklyHolidayCalendar(),
            half_day_predicate=lambda d: d == date(2024, 7, 3),
        )

    def test_is_trading_day_weekend(self):
        self.assertFalse(self.calendar.is_trading_day(date(2024, 7, 6)))  # Saturday
        self.assertTrue(self.calendar.is_trading_day(date(2024, 7, 5)))  # Friday

    def test_is_half_day(self):
        self.assertTrue(self.calendar.is_half_day(date(2024, 7, 3)))
        self.assertFalse(self.calendar.is_half_day(date(2024, 7, 4)))
        self.assertFalse(self.calendar.is_half_day(date(2024, 7, 6)))  # Saturday

    def test_session_on_closed_day(self):
        self.assertIsNone(self.calendar.session_on(date(2024, 7, 6)))

    def test_session_on_half_day(self):
        self.assertEqual(self.calendar.session_on(date(2024, 7, 3)), self.half)

    def test_open_and_close_times(self):
        self.assertEqual(self.calendar.open_time(date(2024, 7, 5)), time(9, 30))
        self.assertEqual(self.calendar.close_time(date(2024, 7, 5)), time(16, 0))
        self.assertIsNone(self.calendar.open_time(date(2024, 7, 6)))
        self.assertIsNone(self.calendar.close_time(date(2024, 7, 6)))

    def test_status_open(self):
        self.assertEqual(
            self.calendar.status(datetime(2024, 7, 5, 10, 0)),
            MarketStatus.OPEN,
        )

    def test_status_closed_weekend(self):
        self.assertEqual(
            self.calendar.status(datetime(2024, 7, 6, 10, 0)),
            MarketStatus.CLOSED,
        )

    def test_status_pre_market(self):
        self.assertEqual(
            self.calendar.status(datetime(2024, 7, 5, 8, 0)),
            MarketStatus.PRE_MARKET,
        )

    def test_status_after_hours(self):
        self.assertEqual(
            self.calendar.status(datetime(2024, 7, 5, 17, 0)),
            MarketStatus.AFTER_HOURS,
        )

    def test_status_at_exact_close_is_after_hours(self):
        self.assertEqual(
            self.calendar.status(datetime(2024, 7, 5, 16, 0)),
            MarketStatus.AFTER_HOURS,
        )

    def test_half_day_status_after_half_day_close(self):
        self.assertEqual(
            self.calendar.status(datetime(2024, 7, 3, 14, 0)),
            MarketStatus.AFTER_HOURS,
        )

    def test_next_open_from_during_session(self):
        moment = datetime(2024, 7, 5, 10, 0)
        self.assertEqual(
            self.calendar.next_open(moment),
            datetime(2024, 7, 8, 9, 30),
        )

    def test_next_open_from_weekend(self):
        moment = datetime(2024, 7, 6, 10, 0)
        self.assertEqual(
            self.calendar.next_open(moment),
            datetime(2024, 7, 8, 9, 30),
        )

    def test_next_open_before_open_same_day(self):
        moment = datetime(2024, 7, 5, 8, 0)
        self.assertEqual(
            self.calendar.next_open(moment),
            datetime(2024, 7, 5, 9, 30),
        )

    def test_next_open_returns_none_when_no_session_in_window(self):
        cal = MarketCalendar(
            self.exchange,
            holiday_calendar=FixedHolidayCalendar(
                [date(2024, 7, 1) + __import__("datetime").timedelta(days=i) for i in range(30)]
            ),
        )
        self.assertIsNone(cal.next_open(datetime(2024, 7, 1, 0, 0)))

    def test_custom_holiday_calendar_is_respected(self):
        cal = MarketCalendar(
            self.exchange,
            holiday_calendar=FixedHolidayCalendar([date(2024, 7, 5)]),
        )
        self.assertFalse(cal.is_trading_day(date(2024, 7, 5)))
        self.assertEqual(
            cal.status(datetime(2024, 7, 5, 10, 0)),
            MarketStatus.CLOSED,
        )


if __name__ == "__main__":
    unittest.main()
