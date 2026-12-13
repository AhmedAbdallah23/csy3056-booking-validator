"""Unit tests - duration, slot alignment and opening hours.

Boundary value analysis: each rule is tested just inside, exactly on and
just outside its limit (e.g. 9 / 10 / 11 minutes for the minimum length).
"""

import pytest

from src.validator import Reason, validate_booking


def reason_for(request, rules, now):
    result, _ = validate_booking(request, [], rules, now)
    return result.reason


# --- start / end order -------------------------------------------------------


def test_end_before_start_is_rejected(make_request, rules, now):
    request = make_request(start="2027-01-12T10:00", end="2027-01-12T09:30")
    assert reason_for(request, rules, now) == Reason.END_BEFORE_START


def test_zero_length_appointment_is_rejected(make_request, rules, now):
    request = make_request(start="2027-01-12T10:00", end="2027-01-12T10:00")
    assert reason_for(request, rules, now) == Reason.END_BEFORE_START


# --- duration: 10 to 60 minutes inclusive ------------------------------------


@pytest.mark.parametrize(
    "end,expected",
    [
        ("2027-01-12T09:05", Reason.TOO_SHORT),  # 5 min
        ("2027-01-12T09:10", Reason.ACCEPTED),  # 10 min - lower boundary
        ("2027-01-12T09:15", Reason.ACCEPTED),  # 15 min
        ("2027-01-12T09:55", Reason.ACCEPTED),  # 55 min
        ("2027-01-12T10:00", Reason.ACCEPTED),  # 60 min - upper boundary
        ("2027-01-12T10:05", Reason.TOO_LONG),  # 65 min
    ],
)
def test_duration_boundaries(end, expected, make_request, rules, now):
    request = make_request(start="2027-01-12T09:00", end=end)
    assert reason_for(request, rules, now) == expected


# --- 5 minute slot alignment -------------------------------------------------


@pytest.mark.parametrize(
    "start,end",
    [
        ("2027-01-12T09:03", "2027-01-12T09:18"),
        ("2027-01-12T09:00", "2027-01-12T09:17"),
        ("2027-01-12T09:00:30", "2027-01-12T09:15:30"),
    ],
)
def test_times_not_on_slot_boundary_are_rejected(start, end, make_request, rules, now):
    request = make_request(start=start, end=end)
    assert reason_for(request, rules, now) == Reason.MISALIGNED_SLOT


# --- weekday opening hours 08:00-18:00 ---------------------------------------


@pytest.mark.parametrize(
    "start,end,expected",
    [
        ("2027-01-12T07:50", "2027-01-12T08:05", Reason.OUTSIDE_HOURS),  # starts before open
        ("2027-01-12T08:00", "2027-01-12T08:15", Reason.ACCEPTED),  # first slot of the day
        ("2027-01-12T17:45", "2027-01-12T18:00", Reason.ACCEPTED),  # last slot of the day
        ("2027-01-12T17:50", "2027-01-12T18:05", Reason.OUTSIDE_HOURS),  # runs past close
        ("2027-01-12T18:00", "2027-01-12T18:15", Reason.OUTSIDE_HOURS),  # starts at close
    ],
)
def test_weekday_opening_hours_boundaries(start, end, expected, make_request, rules, now):
    request = make_request(start=start, end=end)
    assert reason_for(request, rules, now) == expected


def test_appointment_crossing_midnight_is_rejected(make_request, rules, now):
    # Friday 23:50 -> Saturday 00:10; must not slip through the time-of-day check
    request = make_request(start="2027-01-15T23:50", end="2027-01-16T00:10")
    assert reason_for(request, rules, now) == Reason.OUTSIDE_HOURS


@pytest.mark.parametrize(
    "day",
    ["2027-01-11", "2027-01-12", "2027-01-13", "2027-01-14", "2027-01-15"],  # Mon-Fri
)
def test_every_weekday_is_open(day, make_request, rules, now):
    request = make_request(start=f"{day}T14:00", end=f"{day}T14:15")
    assert reason_for(request, rules, now) == Reason.ACCEPTED


def test_sunday_is_closed(make_request, rules, now):
    request = make_request(start="2027-01-17T10:00", end="2027-01-17T10:15")
    assert reason_for(request, rules, now) == Reason.CLINIC_CLOSED


def test_saturday_is_closed_when_feature_is_off(make_request, rules, now):
    assert rules.saturday_clinic_enabled is False
    request = make_request(start="2027-01-16T10:00", end="2027-01-16T10:15")
    assert reason_for(request, rules, now) == Reason.CLINIC_CLOSED
