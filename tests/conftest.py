"""Shared fixtures.

Every test uses the same fixed "now" (Monday 11 Jan 2027, 08:00) so results
never depend on the real clock. Test appointments default to Tuesday
12 Jan 2027, which is a normal weekday well inside the booking window.
"""

from datetime import datetime

import pytest

from src.config import ClinicRules
from src.validator import Booking

FIXED_NOW = datetime(2027, 1, 11, 8, 0)


@pytest.fixture
def now():
    return FIXED_NOW


@pytest.fixture
def rules():
    return ClinicRules()


@pytest.fixture
def make_request():
    """Build a valid request dict; override any field with keyword arguments."""

    def _make(**overrides):
        request = {
            "booking_id": "B-1001",
            "patient_ref": "P-2001",
            "clinician_id": "C-01",
            "start": "2027-01-12T09:00",
            "end": "2027-01-12T09:15",
            "notes": "Follow-up appointment",
        }
        request.update(overrides)
        return request

    return _make


@pytest.fixture
def existing_booking():
    """An accepted 10:00-10:30 appointment for clinician C-01 / patient P-3001."""
    return Booking(
        booking_id="B-0500",
        patient_ref="P-3001",
        clinician_id="C-01",
        start=datetime(2027, 1, 12, 10, 0),
        end=datetime(2027, 1, 12, 10, 30),
    )
