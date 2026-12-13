"""Regression tests.

Each test here is tied to an entry in docs/DEFECT_LOG.md. They pin down
behaviour that was broken before (or is easy to break with a one-character
change, e.g. < vs <=) so it cannot quietly come back.
"""

from src.validator import Reason, validate_booking


def test_def001_messages_show_readable_durations(make_request, rules, now):
    # DEF-001: messages used to print raw timedeltas ("2:00:00", "1:00:00")
    notice, _ = validate_booking(
        make_request(start="2027-01-11T09:00", end="2027-01-11T09:15"), [], rules, now)
    too_long, _ = validate_booking(
        make_request(start="2027-01-12T09:00", end="2027-01-12T10:30"), [], rules, now)
    too_short, _ = validate_booking(
        make_request(start="2027-01-12T09:00", end="2027-01-12T09:05"), [], rules, now)
    assert "2 hours" in notice.message
    assert "60 minutes" in too_long.message
    assert "10 minutes" in too_short.message
    for result in (notice, too_long, too_short):
        assert ":00:00" not in result.message


def test_rg001_back_to_back_appointments_do_not_clash(make_request, existing_booking, rules, now):
    # Guards the half-open interval rule: changing < to <= in overlaps() would
    # wrongly block a 10:30 appointment after one that ends at 10:30.
    request = make_request(start="2027-01-12T10:30", end="2027-01-12T10:45")
    result, _ = validate_booking(request, [existing_booking], rules, now)
    assert result.accepted is True


def test_rg002_exactly_minimum_notice_is_allowed(make_request, rules, now):
    # 'at least 2 hours' includes exactly 2 hours
    request = make_request(start="2027-01-11T10:00", end="2027-01-11T10:15")
    result, _ = validate_booking(request, [], rules, now)
    assert result.reason == Reason.ACCEPTED


def test_rg003_last_slot_ending_at_closing_time_is_allowed(make_request, rules, now):
    request = make_request(start="2027-01-12T17:45", end="2027-01-12T18:00")
    result, _ = validate_booking(request, [], rules, now)
    assert result.accepted is True
