"""Unit tests - request format checks (invalid equivalence classes)."""

import pytest

from src.validator import Reason, validate_booking


def check(request, rules, now):
    result, _ = validate_booking(request, [], rules, now)
    return result


def test_valid_request_is_accepted(make_request, rules, now):
    result = check(make_request(), rules, now)
    assert result.accepted is True
    assert result.reason == Reason.ACCEPTED


@pytest.mark.parametrize("bad_input", [None, "B-1001", 42, ["B-1001"]])
def test_request_that_is_not_an_object_is_rejected(bad_input, rules, now):
    result = check(bad_input, rules, now)
    assert result.reason == Reason.INVALID_INPUT


@pytest.mark.parametrize("field", ["booking_id", "patient_ref", "clinician_id", "start", "end"])
def test_missing_required_field_is_rejected(field, make_request, rules, now):
    request = make_request()
    del request[field]
    result = check(request, rules, now)
    assert result.accepted is False
    assert result.reason == Reason.INVALID_INPUT
    assert field in result.message


@pytest.mark.parametrize(
    "field,value",
    [
        ("booking_id", "1001"),  # missing prefix
        ("booking_id", "B-"),  # no number
        ("patient_ref", "John Smith"),  # real names must never be used
        ("patient_ref", "P-12"),  # too short
        ("patient_ref", "P-123456789"),  # too long
        ("clinician_id", "C-01\nINFO fake log line"),  # log injection attempt
        ("booking_id", 1001),  # wrong type
    ],
)
def test_badly_formatted_ids_are_rejected(field, value, make_request, rules, now):
    result = check(make_request(**{field: value}), rules, now)
    assert result.reason == Reason.INVALID_INPUT


@pytest.mark.parametrize("value", ["12/01/2027 09:00", "tomorrow", "2027-13-01T09:00", ""])
def test_unparseable_date_time_is_rejected(value, make_request, rules, now):
    result = check(make_request(start=value), rules, now)
    assert result.reason == Reason.INVALID_INPUT


def test_timezone_aware_time_is_rejected(make_request, rules, now):
    # +01:00 would silently move the appointment by an hour
    result = check(make_request(start="2027-01-12T09:00+01:00"), rules, now)
    assert result.reason == Reason.INVALID_INPUT
    assert "timezone" in result.message


def test_notes_are_optional(make_request, rules, now):
    request = make_request()
    del request["notes"]
    assert check(request, rules, now).accepted is True
    assert check(make_request(notes=None), rules, now).accepted is True


def test_notes_at_maximum_length_are_accepted(make_request, rules, now):
    result = check(make_request(notes="x" * 200), rules, now)
    assert result.accepted is True


def test_notes_over_maximum_length_are_rejected(make_request, rules, now):
    result = check(make_request(notes="x" * 201), rules, now)
    assert result.reason == Reason.INVALID_INPUT


@pytest.mark.parametrize("notes", ["line one\nline two", "tab\there", "bell\x07"])
def test_notes_with_control_characters_are_rejected(notes, make_request, rules, now):
    result = check(make_request(notes=notes), rules, now)
    assert result.reason == Reason.INVALID_INPUT


def test_non_text_notes_are_rejected(make_request, rules, now):
    result = check(make_request(notes=123), rules, now)
    assert result.reason == Reason.INVALID_INPUT
