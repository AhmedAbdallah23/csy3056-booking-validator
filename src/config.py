"""Booking rules and settings.

The rules are all in one dataclass so I can change them (or use different
values in tests) without touching the validator. Settings like the feature
flag come from environment variables, which is how the same Docker image runs
differently in dev/test/staging/prod (Terraform makes the env files, see
infra/terraform).
"""

import os
from dataclasses import dataclass
from datetime import time, timedelta


@dataclass(frozen=True)
class ClinicRules:
    # Weekday opening hours (Mon-Fri)
    weekday_open: time = time(8, 0)
    weekday_close: time = time(18, 0)

    # CR-201: surgery closes for the staff lunch break on weekdays
    lunch_start: time = time(13, 0)
    lunch_end: time = time(14, 0)

    # Saturday morning clinic - only used when the feature flag is on
    saturday_open: time = time(9, 0)
    saturday_close: time = time(12, 0)
    saturday_clinic_enabled: bool = False

    # Appointment length limits
    min_duration: timedelta = timedelta(minutes=10)
    max_duration: timedelta = timedelta(minutes=60)

    # Appointments have to start/end on a 5 minute boundary (09:00, 09:05 ...)
    slot_minutes: int = 5

    # How far ahead a patient can book
    min_notice: timedelta = timedelta(hours=2)
    max_advance: timedelta = timedelta(days=90)

    # Free text notes are optional but limited
    max_notes_length: int = 200


@dataclass(frozen=True)
class AppSettings:
    environment: str = "dev"
    log_level: str = "INFO"
    # Raise an alert in the logs if more than this share of requests is rejected
    alert_rejection_rate: float = 0.30
    rules: ClinicRules = ClinicRules()


_TRUE_VALUES = {"1", "true", "yes", "on"}


def _read_bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in _TRUE_VALUES


def _read_rate(name, default):
    value = os.environ.get(name)
    if value is None:
        return default
    try:
        rate = float(value)
    except ValueError:
        # A typo in config should not crash the service - fall back to the safe default
        return default
    if not 0 <= rate <= 1:
        return default
    return rate


def load_settings():
    """Build the settings for the current environment from env variables."""
    rules = ClinicRules(saturday_clinic_enabled=_read_bool("FEATURE_SATURDAY_CLINIC"))
    return AppSettings(
        environment=os.environ.get("CLINIC_ENV", "dev"),
        log_level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        alert_rejection_rate=_read_rate("ALERT_REJECTION_RATE", 0.30),
        rules=rules,
    )
