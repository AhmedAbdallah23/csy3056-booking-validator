"""Integration tests - BookingSchedule + validator + logging + metrics together.

Unit tests check one rule at a time against a fixed list. These tests check
that state is carried correctly between requests (what one booking accepts,
the next one must respect) and that the logs/metrics match what happened.
"""

import logging

import pytest

from src.config import ClinicRules, load_settings
from src.monitoring import BookingMetrics, check_alerts
from src.schedule import BookingSchedule
from src.validator import Reason


@pytest.fixture
def schedule(rules, now):
    return BookingSchedule(rules, clock=lambda: now)


def test_accepted_booking_blocks_a_later_overlapping_request(schedule, make_request):
    first = schedule.submit(make_request(booking_id="B-1", start="2027-01-12T09:00",
                                         end="2027-01-12T09:30"))
    second = schedule.submit(make_request(booking_id="B-2", patient_ref="P-9999",
                                          start="2027-01-12T09:15", end="2027-01-12T09:45"))
    assert first.accepted is True
    assert second.reason == Reason.CLINICIAN_CONFLICT
    assert [b.booking_id for b in schedule.bookings] == ["B-1"]


def test_rejected_booking_is_not_stored(schedule, make_request):
    schedule.submit(make_request(start="2027-01-17T09:00", end="2027-01-17T09:15"))  # Sunday
    assert schedule.bookings == []


def test_full_morning_of_back_to_back_slots(schedule, make_request):
    # 08:00 to 12:00 in 15 minute slots = 16 appointments, all should fit
    results = []
    for i in range(16):
        start_min = 8 * 60 + i * 15
        start = f"2027-01-12T{start_min // 60:02d}:{start_min % 60:02d}"
        end_min = start_min + 15
        end = f"2027-01-12T{end_min // 60:02d}:{end_min % 60:02d}"
        results.append(schedule.submit(make_request(
            booking_id=f"B-{100 + i}", patient_ref=f"P-{5000 + i}", start=start, end=end)))
    assert all(r.accepted for r in results)
    day = schedule.bookings_for("C-01")
    assert len(day) == 16
    assert [b.start for b in day] == sorted(b.start for b in day)


def test_same_request_sent_twice_only_books_once(schedule, make_request):
    request = make_request()
    assert schedule.submit(request).accepted is True
    assert schedule.submit(request).reason == Reason.DUPLICATE_BOOKING
    assert len(schedule.bookings) == 1


def test_metrics_match_decisions(schedule, make_request):
    schedule.submit(make_request(booking_id="B-1"))
    schedule.submit(make_request(booking_id="B-1"))  # duplicate
    schedule.submit(make_request(booking_id="B-2", patient_ref="bad"))  # invalid
    schedule.submit(make_request(booking_id="B-3", patient_ref="P-7777",
                                 start="2027-01-12T11:00", end="2027-01-12T11:15"))
    summary = schedule.metrics.to_dict()
    assert summary["total_requests"] == 4
    assert summary["accepted"] == 2
    assert summary["rejected"] == 2
    assert summary["rejection_rate"] == 0.5
    assert summary["rejections_by_reason"] == {"DUPLICATE_BOOKING": 1, "INVALID_INPUT": 1}


def test_decisions_are_logged_with_reason(schedule, make_request, caplog):
    with caplog.at_level(logging.INFO, logger="clinicslot"):
        schedule.submit(make_request(booking_id="B-1"))
        schedule.submit(make_request(booking_id="B-2", patient_ref="bad"))
    accepted, invalid = caplog.records
    assert "request_id=B-1" in accepted.getMessage()
    assert "outcome=ACCEPTED" in accepted.getMessage()
    assert invalid.levelno == logging.WARNING
    assert "reason=INVALID_INPUT" in invalid.getMessage()


def test_patient_details_and_notes_never_reach_the_logs(schedule, make_request, caplog):
    with caplog.at_level(logging.DEBUG, logger="clinicslot"):
        schedule.submit(make_request(patient_ref="P-424242", notes="chest pain since monday"))
        schedule.submit(make_request(booking_id="B-2", patient_ref="Mary Jones"))
    log_text = "\n".join(r.getMessage() for r in caplog.records)
    assert "P-424242" not in log_text
    assert "chest pain" not in log_text
    assert "Mary Jones" not in log_text


def test_unexpected_error_fails_closed(schedule, make_request, monkeypatch, caplog):
    def broken_validator(*args, **kwargs):
        raise RuntimeError("database went away")

    monkeypatch.setattr("src.schedule.validate_booking", broken_validator)
    with caplog.at_level(logging.ERROR, logger="clinicslot"):
        result = schedule.submit(make_request())
    assert result.accepted is False
    assert result.reason == Reason.INTERNAL_ERROR
    assert schedule.bookings == []
    assert "error_type=RuntimeError" in caplog.text
    assert schedule.metrics.rejections["INTERNAL_ERROR"] == 1


def test_alert_raised_when_rejection_rate_is_high(make_request, now, caplog):
    schedule = BookingSchedule(ClinicRules(), clock=lambda: now)
    for i in range(5):
        schedule.submit(make_request(booking_id=f"B-{i}", start="2027-01-17T09:00",
                                     end="2027-01-17T09:15"))  # all Sunday -> rejected
    with caplog.at_level(logging.WARNING, logger="clinicslot"):
        alerts = check_alerts(schedule.metrics, 0.30, schedule.log)
    assert alerts == ["HIGH_REJECTION_RATE"]
    assert "top_reason=CLINIC_CLOSED" in caplog.text


def test_no_alert_for_a_handful_of_requests(make_request, now):
    # 2 out of 2 rejected is 100%, but too few requests to be meaningful
    schedule = BookingSchedule(ClinicRules(), clock=lambda: now)
    sunday = {"start": "2027-01-17T09:00", "end": "2027-01-17T09:15"}
    schedule.submit(make_request(booking_id="B-1", **sunday))
    schedule.submit(make_request(booking_id="B-2", **sunday))
    assert check_alerts(schedule.metrics, 0.30, schedule.log) == []


def test_empty_metrics():
    metrics = BookingMetrics()
    assert metrics.rejection_rate == 0.0
    assert metrics.top_rejection_reason is None
    assert metrics.to_dict()["avg_decision_ms"] == 0.0


def test_saturday_feature_switched_on_through_environment(monkeypatch, make_request, now):
    # Same code, different configuration: this is how the feature is "released"
    monkeypatch.setenv("FEATURE_SATURDAY_CLINIC", "true")
    schedule = BookingSchedule(load_settings().rules, clock=lambda: now)
    result = schedule.submit(make_request(start="2027-01-16T10:00", end="2027-01-16T10:15"))
    assert result.accepted is True
