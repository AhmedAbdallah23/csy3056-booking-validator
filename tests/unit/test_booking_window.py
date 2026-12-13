"""Unit tests - minimum notice (2 hours) and maximum advance (90 days).

now = Monday 11 Jan 2027 08:00 (see conftest).
"""

import pytest

from src.validator import Reason, validate_booking


def reason_for(request, rules, now):
    result, _ = validate_booking(request, [], rules, now)
    return result.reason


@pytest.mark.parametrize(
    "start,end,expected",
    [
        ("2027-01-11T09:55", "2027-01-11T10:10", Reason.INSUFFICIENT_NOTICE),  # 1h55 notice
        ("2027-01-11T10:00", "2027-01-11T10:15", Reason.ACCEPTED),  # exactly 2h notice
        ("2027-01-11T10:05", "2027-01-11T10:20", Reason.ACCEPTED),  # 2h05 notice
    ],
)
def test_minimum_notice_boundary(start, end, expected, make_request, rules, now):
    assert reason_for(make_request(start=start, end=end), rules, now) == expected


def test_appointment_in_the_past_is_rejected(make_request, rules, now):
    request = make_request(start="2027-01-08T09:00", end="2027-01-08T09:15")
    assert reason_for(request, rules, now) == Reason.INSUFFICIENT_NOTICE


@pytest.mark.parametrize(
    "start,end,expected",
    [
        # now + 90 days = Sunday 11 Apr 2027 08:00, so use the Friday/Monday either side
        ("2027-04-09T08:00", "2027-04-09T08:15", Reason.ACCEPTED),  # 88 days ahead
        ("2027-04-12T08:00", "2027-04-12T08:15", Reason.TOO_FAR_AHEAD),  # 91 days ahead
    ],
)
def test_maximum_advance_boundary(start, end, expected, make_request, rules, now):
    assert reason_for(make_request(start=start, end=end), rules, now) == expected


def test_exactly_ninety_days_ahead_is_allowed(make_request, rules):
    # Use a different 'now' so that exactly +90 days lands on an open weekday
    from datetime import datetime

    now = datetime(2027, 1, 12, 9, 0)  # Tuesday
    request = make_request(start="2027-04-12T09:00", end="2027-04-12T09:15")  # Monday, +90 days
    assert reason_for(request, rules, now) == Reason.ACCEPTED
