"""Unit tests - CR-201 weekday lunch closure (13:00-14:00).

Written before the rule was implemented (TDD red -> green -> refactor).

Requirement from the practice manager: the surgery closes for the staff
lunch break 13:00-14:00 Monday to Friday. No appointment may overlap that
hour. Appointments that end at exactly 13:00 or start at exactly 14:00 are
fine. The Saturday morning clinic is not affected.
"""

import pytest

from src.config import ClinicRules
from src.validator import validate_booking


def reason_for(request, rules, now):
    result, _ = validate_booking(request, [], rules, now)
    return result.reason.value


@pytest.mark.parametrize(
    "start,end,expected",
    [
        ("2027-01-12T12:30", "2027-01-12T13:00", "ACCEPTED"),  # ends exactly at 13:00
        ("2027-01-12T12:50", "2027-01-12T13:05", "LUNCH_BREAK"),  # runs 5 min into lunch
        ("2027-01-12T13:00", "2027-01-12T13:15", "LUNCH_BREAK"),  # starts at 13:00
        ("2027-01-12T13:20", "2027-01-12T13:40", "LUNCH_BREAK"),  # inside lunch
        ("2027-01-12T13:45", "2027-01-12T14:00", "LUNCH_BREAK"),  # last 15 min of lunch
        ("2027-01-12T13:55", "2027-01-12T14:10", "LUNCH_BREAK"),  # overlaps the end
        ("2027-01-12T14:00", "2027-01-12T14:15", "ACCEPTED"),  # starts exactly at 14:00
        ("2027-01-12T12:30", "2027-01-12T13:30", "LUNCH_BREAK"),  # 60 min across the start
    ],
)
def test_weekday_lunch_break_boundaries(start, end, expected, make_request, rules, now):
    assert reason_for(make_request(start=start, end=end), rules, now) == expected


def test_lunch_break_applies_every_weekday(make_request, rules, now):
    for day in ["2027-01-11", "2027-01-13", "2027-01-14", "2027-01-15"]:
        request = make_request(start=f"{day}T13:15", end=f"{day}T13:30")
        assert reason_for(request, rules, now) == "LUNCH_BREAK", day


def test_lunch_break_message_tells_patient_the_times(make_request, rules, now):
    result, _ = validate_booking(
        make_request(start="2027-01-12T13:00", end="2027-01-12T13:15"), [], rules, now)
    assert "13:00" in result.message and "14:00" in result.message


def test_saturday_clinic_has_no_lunch_break(make_request, now):
    rules = ClinicRules(saturday_clinic_enabled=True)
    # Saturday clinic closes at 12:00, so a late-morning slot must still work
    request = make_request(start="2027-01-16T11:30", end="2027-01-16T11:45")
    assert reason_for(request, rules, now) == "ACCEPTED"


def test_lunch_break_times_come_from_the_rules(make_request, now):
    from datetime import time

    rules = ClinicRules(lunch_start=time(12, 0), lunch_end=time(12, 30))
    assert reason_for(make_request(start="2027-01-12T12:15", end="2027-01-12T12:30"),
                      rules, now) == "LUNCH_BREAK"
    assert reason_for(make_request(start="2027-01-12T13:15", end="2027-01-12T13:30"),
                      rules, now) == "ACCEPTED"
