from datetime import date

import pytest

from src.core.workdays import school_days, working_days

MON, SUN = date(2026, 11, 23), date(2026, 11, 29)


def test_school_days_default_includes_saturday_but_never_sunday():
    days = school_days(MON, SUN)
    assert [d.weekday() for d in days] == [0, 1, 2, 3, 4, 5]
    assert days[0] == MON and days[-1] == date(2026, 11, 28)


def test_school_days_can_exclude_saturday_and_then_matches_working_days():
    days = school_days(MON, SUN, saturday=False)
    assert [d.weekday() for d in days] == [0, 1, 2, 3, 4]
    assert len(days) == working_days(MON, SUN)


def test_school_days_skips_holidays_and_includes_both_ends():
    assert school_days(MON, MON) == [MON]
    assert school_days(MON, date(2026, 11, 25), holidays={date(2026, 11, 24)}) == [MON, date(2026, 11, 25)]
    assert school_days(date(2026, 11, 29), date(2026, 11, 29)) == []  # chỉ Chủ nhật


def test_school_days_rejects_a_backwards_range():
    with pytest.raises(ValueError):
        school_days(date(2026, 11, 24), MON)
