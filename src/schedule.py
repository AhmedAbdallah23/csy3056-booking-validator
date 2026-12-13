"""BookingSchedule - the part of the system that holds accepted appointments.

It joins the validator, logging and metrics together:
request -> validate against current bookings -> store if accepted -> log + count.

Reliability choice: if anything unexpected goes wrong while checking a
request, the booking is REJECTED (fail closed). Wrongly refusing a booking
is an inconvenience; wrongly accepting one could double-book a clinician.
"""

import logging
import re
import time
from datetime import datetime

from .monitoring import LOGGER_NAME, BookingMetrics
from .validator import Reason, ValidationResult, validate_booking

_SAFE_ID = re.compile(r"[A-Z]-[0-9]{1,8}")


def safe_request_id(raw):
    """Return the booking ID if it is in the expected format, otherwise "unknown".

    Used anywhere a request ID is written out (logs, CLI table) so a crafted
    ID can never inject extra lines.
    """
    if isinstance(raw, dict):
        value = raw.get("booking_id")
        if isinstance(value, str) and _SAFE_ID.fullmatch(value):
            return value
    return "unknown"


class BookingSchedule:
    def __init__(self, rules, clock=datetime.now, metrics=None, logger=None):
        self.rules = rules
        self.clock = clock
        self.metrics = metrics if metrics is not None else BookingMetrics()
        self.log = logger if logger is not None else logging.getLogger(LOGGER_NAME)
        self._bookings = []

    @property
    def bookings(self):
        return list(self._bookings)

    def submit(self, raw):
        """Validate one booking request and store it if it is accepted."""
        started = time.perf_counter()
        request_id = safe_request_id(raw)
        booking = None
        try:
            result, booking = validate_booking(raw, self._bookings, self.rules, self.clock())
        except Exception as error:  # noqa: BLE001 - deliberately fail closed
            result = ValidationResult.reject(Reason.INTERNAL_ERROR, "Booking could not be checked")
            self.log.error(
                "event=booking_decision request_id=%s outcome=REJECTED reason=%s error_type=%s",
                request_id,
                result.reason.value,
                type(error).__name__,
            )
            self.metrics.record(result, (time.perf_counter() - started) * 1000)
            return result

        elapsed_ms = (time.perf_counter() - started) * 1000
        if result.accepted:
            self._bookings.append(booking)

        self._log_decision(request_id, booking, result, elapsed_ms)
        self.metrics.record(result, elapsed_ms)
        return result

    def bookings_for(self, clinician_id):
        return sorted(
            (b for b in self._bookings if b.clinician_id == clinician_id),
            key=lambda b: b.start,
        )

    def _log_decision(self, request_id, booking, result, elapsed_ms):
        if result.reason == Reason.INVALID_INPUT:
            level = logging.WARNING
        else:
            level = logging.INFO
        outcome = "ACCEPTED" if result.accepted else "REJECTED"
        if booking is None:
            self.log.log(
                level,
                "event=booking_decision request_id=%s outcome=%s reason=%s elapsed_ms=%.2f",
                request_id, outcome, result.reason.value, elapsed_ms,
            )
            return
        self.log.log(
            level,
            "event=booking_decision request_id=%s clinician=%s start=%s minutes=%d "
            "outcome=%s reason=%s elapsed_ms=%.2f",
            request_id,
            booking.clinician_id,
            booking.start.isoformat(timespec="minutes"),
            (booking.end - booking.start).total_seconds() // 60,
            outcome,
            result.reason.value,
            elapsed_ms,
        )
