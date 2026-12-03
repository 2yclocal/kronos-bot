"""NYSE trading-day calendar (full-day holidays; early closes ignored).

Kronos sees weekday/day/month of every bar as time features, so the
forecast timestamps must be real future sessions, not plain weekdays.
"""
from datetime import datetime

import pandas as pd
from pandas.tseries.holiday import (
    AbstractHolidayCalendar, Holiday, GoodFriday, USLaborDay, USMartinLutherKingJr,
    USMemorialDay, USPresidentsDay, USThanksgivingDay, nearest_workday, sunday_to_monday,
)
from pandas.tseries.offsets import CustomBusinessDay


class NYSEHolidayCalendar(AbstractHolidayCalendar):
    rules = [
        # NYSE does not close the prior Friday when Jan 1 falls on a Saturday
        Holiday("NewYearsDay", month=1, day=1, observance=sunday_to_monday),
        USMartinLutherKingJr,
        USPresidentsDay,
        GoodFriday,
        USMemorialDay,
        Holiday("Juneteenth", month=6, day=19, start_date="2022-01-01", observance=nearest_workday),
        Holiday("IndependenceDay", month=7, day=4, observance=nearest_workday),
        USLaborDay,
        USThanksgivingDay,
        Holiday("Christmas", month=12, day=25, observance=nearest_workday),
    ]


SESSION = CustomBusinessDay(calendar=NYSEHolidayCalendar())


def is_session(day: pd.Timestamp) -> bool:
    day = pd.Timestamp(day).normalize()
    return SESSION.is_on_offset(day)


def next_sessions(after: pd.Timestamp, n: int) -> pd.DatetimeIndex:
    """The n NYSE sessions strictly after `after`."""
    start = pd.Timestamp(after).normalize() + pd.Timedelta(days=1)
    return pd.date_range(start=start, periods=n, freq=SESSION)


def last_completed_session(now_et: datetime, settle=(16, 15)) -> pd.Timestamp:
    """Most recent session whose daily bar is final as of `now_et` (America/New_York)."""
    today = pd.Timestamp(now_et.date())
    if is_session(today) and (now_et.hour, now_et.minute) >= settle:
        return today
    return pd.Timestamp(today - SESSION)
