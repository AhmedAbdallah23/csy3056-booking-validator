"""Unit tests - overlap detection, double booking and duplicate requests.

existing_booking (conftest) = C-01 / P-3001, 10:00-10:30 on 12 Jan 2027.
"""

from datetime import datetime

import pytest

from src.validator import Reason, overlaps, validate_booking


def t(hhmm):
    hours, minutes = map(int, hhmm.split(":"))
    return datetime(2027, 1, 12, hours, minutes)


# Decision table for the overlap helper (other interval is 10:00-10:30)
@pytest.mark.parametrize(
    "start,end,expected",
    [
        ("09:00", "09:30", False),  # completely before
        ("09:30", "10:00", False),  # ends exactly when the other starts
        ("09:45", "10:15", True),  # overlaps the start
        ("10:00", "10:30", True),  # identical
        ("10:10", "10:20", True),  # inside
        ("09:45", "10:45", True),  # surrounds
        ("10:15", "10:45", True),  # overlaps the end
        ("10:30", "11:00", False),  # starts exactly when the other ends
        ("11:00", "11:30", False),  # completely after
    ],
)
def test_overlaps_decision_table(start, end, expected):
    assert overlaps(t(start), t(end), t("10:00"), t("10:30")) is expected


def test_same_clinician_overlapping_time_is_rejected(make_request, existing_booking, rules, now):
    request = make_request(start="2027-01-12T10:15", end="2027-01-12T10:45")
    result, _ = validate_booking(request, [existing_booking], rules, now)
    assert result.reason == Reason.CLINICIAN_CONFLICT
    assert "B-0500" in result.message


def test_back_to_back_with_same_clinician_is_allowed(make_request, existing_booking, rules, now):
    before = make_request(booking_id="B-1", start="2027-01-12T09:45", end="2027-01-12T10:00")
    after = make_request(booking_id="B-2", start="2027-01-12T10:30", end="2027-01-12T10:45")
    for request in (before, after):
        result, _ = validate_booking(request, [existing_booking], rules, now)
        assert result.accepted is True


def test_different_clinician_same_time_is_allowed(make_request, existing_booking, rules, now):
    request = make_request(clinician_id="C-02", start="2027-01-12T10:00", end="2027-01-12T10:30")
    result, _ = validate_booking(request, [existing_booking], rules, now)
    assert result.accepted is True


def test_same_patient_with_another_clinician_at_same_time_is_rejected(
    make_request, existing_booking, rules, now
):
    request = make_request(
        patient_ref="P-3001", clinician_id="C-02",
        start="2027-01-12T10:00", end="2027-01-12T10:15",
    )
    result, _ = validate_booking(request, [existing_booking], rules, now)
    assert result.reason == Reason.PATIENT_CONFLICT


def test_resubmitting_same_booking_id_is_rejected(make_request, existing_booking, rules, now):
    # e.g. the patient double-clicks "Book" - the second request must not create a second slot
    request = make_request(booking_id="B-0500", start="2027-01-12T14:00", end="2027-01-12T14:15")
    result, booking = validate_booking(request, [existing_booking], rules, now)
    assert result.reason == Reason.DUPLICATE_BOOKING
    assert booking.booking_id == "B-0500"


def test_rejection_returns_parsed_booking_but_invalid_input_does_not(
    make_request, existing_booking, rules, now
):
    conflict = make_request(start="2027-01-12T10:00", end="2027-01-12T10:15")
    _, booking = validate_booking(conflict, [existing_booking], rules, now)
    assert booking is not None and booking.start == t("10:00")

    _, booking = validate_booking({"booking_id": "bad"}, [existing_booking], rules, now)
    assert booking is None
