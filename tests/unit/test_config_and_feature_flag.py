"""Unit tests - environment settings and the Saturday clinic feature toggle.

The Saturday clinic is deployed switched off and released later by turning
FEATURE_SATURDAY_CLINIC on, so both toggle states need testing.
"""

import pytest

from src.config import ClinicRules, load_settings
from src.validator import Reason, validate_booking


@pytest.fixture
def saturday_rules():
    return ClinicRules(saturday_clinic_enabled=True)


@pytest.mark.parametrize(
    "start,end,expected",
    [
        ("2027-01-16T08:50", "2027-01-16T09:05", Reason.OUTSIDE_HOURS),
        ("2027-01-16T09:00", "2027-01-16T09:15", Reason.ACCEPTED),
        ("2027-01-16T11:45", "2027-01-16T12:00", Reason.ACCEPTED),
        ("2027-01-16T11:50", "2027-01-16T12:05", Reason.OUTSIDE_HOURS),
    ],
)
def test_saturday_hours_when_feature_is_on(start, end, expected, make_request, saturday_rules, now):
    result, _ = validate_booking(make_request(start=start, end=end), [], saturday_rules, now)
    assert result.reason == expected


def test_sunday_still_closed_when_saturday_feature_is_on(make_request, saturday_rules, now):
    request = make_request(start="2027-01-17T10:00", end="2027-01-17T10:15")
    result, _ = validate_booking(request, [], saturday_rules, now)
    assert result.reason == Reason.CLINIC_CLOSED


def test_default_settings_without_environment(monkeypatch):
    for name in ("CLINIC_ENV", "LOG_LEVEL", "ALERT_REJECTION_RATE", "FEATURE_SATURDAY_CLINIC"):
        monkeypatch.delenv(name, raising=False)
    settings = load_settings()
    assert settings.environment == "dev"
    assert settings.log_level == "INFO"
    assert settings.alert_rejection_rate == 0.30
    assert settings.rules.saturday_clinic_enabled is False


def test_settings_are_read_from_environment(monkeypatch):
    monkeypatch.setenv("CLINIC_ENV", "staging")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    monkeypatch.setenv("ALERT_REJECTION_RATE", "0.5")
    monkeypatch.setenv("FEATURE_SATURDAY_CLINIC", "true")
    settings = load_settings()
    assert settings.environment == "staging"
    assert settings.log_level == "DEBUG"
    assert settings.alert_rejection_rate == 0.5
    assert settings.rules.saturday_clinic_enabled is True


@pytest.mark.parametrize("value", ["1", "TRUE", "yes", "On"])
def test_feature_flag_true_values(value, monkeypatch):
    monkeypatch.setenv("FEATURE_SATURDAY_CLINIC", value)
    assert load_settings().rules.saturday_clinic_enabled is True


@pytest.mark.parametrize("value", ["0", "false", "no", ""])
def test_feature_flag_false_values(value, monkeypatch):
    monkeypatch.setenv("FEATURE_SATURDAY_CLINIC", value)
    assert load_settings().rules.saturday_clinic_enabled is False


@pytest.mark.parametrize("value", ["abc", "1.5", "-0.1"])
def test_bad_alert_rate_falls_back_to_default(value, monkeypatch):
    monkeypatch.setenv("ALERT_REJECTION_RATE", value)
    assert load_settings().alert_rejection_rate == 0.30
