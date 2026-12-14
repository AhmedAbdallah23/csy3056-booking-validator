"""Booking validation rules for the ClinicSlot appointment system.

validate_booking() takes a raw booking request (e.g. from a web form or
API call), the bookings that already exist and the clinic rules, and
decides whether the appointment can be accepted.

Design notes:
- The current time is passed in as `now` rather than read from the system
  clock. This keeps the tests deterministic (no flaky tests that depend on
  when they are run).
- Checks run in a fixed order and stop at the first problem, so every
  rejection has exactly one clear reason code.
- Appointment times are treated as half-open intervals [start, end), so a
  09:00-09:15 appointment does NOT clash with one starting at 09:15.
"""

import re
from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class Reason(str, Enum):
    ACCEPTED = "ACCEPTED"
    INVALID_INPUT = "INVALID_INPUT"
    DUPLICATE_BOOKING = "DUPLICATE_BOOKING"
    END_BEFORE_START = "END_BEFORE_START"
    TOO_SHORT = "TOO_SHORT"
    TOO_LONG = "TOO_LONG"
    MISALIGNED_SLOT = "MISALIGNED_SLOT"
    CLINIC_CLOSED = "CLINIC_CLOSED"
    OUTSIDE_HOURS = "OUTSIDE_HOURS"
    LUNCH_BREAK = "LUNCH_BREAK"
    INSUFFICIENT_NOTICE = "INSUFFICIENT_NOTICE"
    TOO_FAR_AHEAD = "TOO_FAR_AHEAD"
    CLINICIAN_CONFLICT = "CLINICIAN_CONFLICT"
    PATIENT_CONFLICT = "PATIENT_CONFLICT"
    INTERNAL_ERROR = "INTERNAL_ERROR"


@dataclass(frozen=True)
class Booking:
    booking_id: str
    patient_ref: str
    clinician_id: str
    start: datetime
    end: datetime
    notes: str = ""


@dataclass(frozen=True)
class ValidationResult:
    accepted: bool
    reason: Reason
    message: str

    @classmethod
    def ok(cls):
        return cls(True, Reason.ACCEPTED, "Booking accepted")

    @classmethod
    def reject(cls, reason, message):
        return cls(False, reason, message)


class BookingInputError(ValueError):
    """Raised when a request is missing fields or has badly formatted values."""


# IDs are pseudonymous references, never names. Restricting them to a fixed
# format also stops anything odd (e.g. newlines) ending up in the logs.
_ID_FORMATS = {
    "booking_id": re.compile(r"B-[0-9]{1,8}"),
    "patient_ref": re.compile(r"P-[0-9]{4,8}"),
    "clinician_id": re.compile(r"C-[0-9]{1,4}"),
}

_SATURDAY = 5
_SUNDAY = 6


def _parse_time(raw, field):
    value = raw.get(field)
    if not isinstance(value, str):
        raise BookingInputError(f"{field} is required and must be an ISO date-time string")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise BookingInputError(f"{field} is not a valid date-time: {value!r}") from None
    if parsed.tzinfo is not None:
        # The clinic works in local time; mixing time zones could shift an
        # appointment by an hour without anyone noticing.
        raise BookingInputError(f"{field} must be local clinic time without a timezone")
    return parsed


def parse_request(raw, max_notes_length=200):
    """Turn a raw request dict into a Booking, or raise BookingInputError."""
    if not isinstance(raw, dict):
        raise BookingInputError("Booking request must be a JSON object")

    for field, pattern in _ID_FORMATS.items():
        value = raw.get(field)
        if not isinstance(value, str) or not pattern.fullmatch(value):
            raise BookingInputError(f"{field} is missing or has an invalid format")

    start = _parse_time(raw, "start")
    end = _parse_time(raw, "end")

    notes = raw.get("notes", "")
    if notes is None:
        notes = ""
    if not isinstance(notes, str):
        raise BookingInputError("notes must be text")
    if len(notes) > max_notes_length:
        raise BookingInputError(f"notes must be {max_notes_length} characters or fewer")
    if notes and not notes.isprintable():
        # Blocks newlines / control characters (log injection, broken exports)
        raise BookingInputError("notes contain control characters")

    return Booking(
        booking_id=raw["booking_id"],
        patient_ref=raw["patient_ref"],
        clinician_id=raw["clinician_id"],
        start=start,
        end=end,
        notes=notes,
    )


def describe(duration):
    """Readable text for a timedelta, e.g. '2 hours' or '10 minutes' (not '2:00:00')."""
    minutes = int(duration.total_seconds() // 60)
    if minutes >= 120 and minutes % 60 == 0:
        return f"{minutes // 60} hours"
    return f"{minutes} minutes"


def overlaps(a_start, a_end, b_start, b_end):
    """True if [a_start, a_end) and [b_start, b_end) share any time."""
    return a_start < b_end and b_start < a_end


def _is_aligned(moment, slot_minutes):
    return moment.minute % slot_minutes == 0 and moment.second == 0 and moment.microsecond == 0


def _opening_hours(day, rules):
    """Return (open, close) for the date, or None if the clinic is closed."""
    weekday = day.weekday()
    if weekday == _SUNDAY:
        return None
    if weekday == _SATURDAY:
        if not rules.saturday_clinic_enabled:
            return None
        return rules.saturday_open, rules.saturday_close
    return rules.weekday_open, rules.weekday_close


def _check_times(booking, rules):
    start, end = booking.start, booking.end

    if end <= start:
        return ValidationResult.reject(Reason.END_BEFORE_START, "End time must be after start time")

    duration = end - start
    if duration < rules.min_duration:
        return ValidationResult.reject(
            Reason.TOO_SHORT, f"Appointments must be at least {describe(rules.min_duration)} long"
        )
    if duration > rules.max_duration:
        return ValidationResult.reject(
            Reason.TOO_LONG, f"Appointments can be at most {describe(rules.max_duration)} long"
        )

    if not (_is_aligned(start, rules.slot_minutes) and _is_aligned(end, rules.slot_minutes)):
        return ValidationResult.reject(
            Reason.MISALIGNED_SLOT,
            f"Start and end must be on a {rules.slot_minutes}-minute boundary",
        )

    hours = _opening_hours(start.date(), rules)
    if hours is None:
        return ValidationResult.reject(Reason.CLINIC_CLOSED, "The clinic is closed on that day")
    opens, closes = hours
    if end.date() != start.date() or start.time() < opens or end.time() > closes:
        return ValidationResult.reject(
            Reason.OUTSIDE_HOURS,
            f"Appointment must be between {opens:%H:%M} and {closes:%H:%M}",
        )

    # CR-201: weekday lunch closure (the Saturday clinic finishes before lunch)
    if start.weekday() < _SATURDAY:
        lunch_start = datetime.combine(start.date(), rules.lunch_start)
        lunch_end = datetime.combine(start.date(), rules.lunch_end)
        if overlaps(start, end, lunch_start, lunch_end):
            return ValidationResult.reject(
                Reason.LUNCH_BREAK,
                f"The surgery is closed for lunch "
                f"{rules.lunch_start:%H:%M}-{rules.lunch_end:%H:%M}",
            )
    return None


def _check_booking_window(booking, rules, now):
    lead_time = booking.start - now
    if lead_time < rules.min_notice:
        return ValidationResult.reject(
            Reason.INSUFFICIENT_NOTICE,
            f"Appointments must be booked at least {describe(rules.min_notice)} in advance",
        )
    if lead_time > rules.max_advance:
        return ValidationResult.reject(
            Reason.TOO_FAR_AHEAD,
            f"Appointments can only be booked up to {rules.max_advance.days} days ahead",
        )
    return None


def _check_conflicts(booking, existing):
    for other in existing:
        if not overlaps(booking.start, booking.end, other.start, other.end):
            continue
        if other.clinician_id == booking.clinician_id:
            return ValidationResult.reject(
                Reason.CLINICIAN_CONFLICT,
                f"Clinician {booking.clinician_id} already has appointment {other.booking_id}",
            )
        if other.patient_ref == booking.patient_ref:
            return ValidationResult.reject(
                Reason.PATIENT_CONFLICT,
                f"Patient already has overlapping appointment {other.booking_id}",
            )
    return None


def validate_booking(raw, existing, rules, now):
    """Check a booking request against the clinic rules.

    raw      - dict with booking_id, patient_ref, clinician_id, start, end, notes
    existing - list of Booking objects already accepted
    rules    - ClinicRules
    now      - the current local datetime

    Returns (ValidationResult, Booking or None). The Booking is only
    returned when the request could be parsed.
    """
    try:
        booking = parse_request(raw, rules.max_notes_length)
    except BookingInputError as error:
        return ValidationResult.reject(Reason.INVALID_INPUT, str(error)), None

    # Re-sending the same request (double click, network retry) must not
    # create a second appointment.
    if any(other.booking_id == booking.booking_id for other in existing):
        return (
            ValidationResult.reject(
                Reason.DUPLICATE_BOOKING, f"Booking {booking.booking_id} already exists"
            ),
            booking,
        )

    for check in (
        lambda: _check_times(booking, rules),
        lambda: _check_booking_window(booking, rules, now),
        lambda: _check_conflicts(booking, existing),
    ):
        problem = check()
        if problem is not None:
            return problem, booking

    return ValidationResult.ok(), booking
