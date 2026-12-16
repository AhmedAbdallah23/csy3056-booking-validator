"""Integration tests for the web API.

These go through Flask's test client, so the whole path is tested together:
HTTP request -> API -> BookingSchedule -> validator -> JSON response.
The clock is fixed (same as the other tests) so the results never change.
"""

import pytest

from src.api import create_app
from src.config import AppSettings


@pytest.fixture
def client(now):
    app = create_app(AppSettings(environment="test"), clock=lambda: now)
    return app.test_client()


def booking(**overrides):
    body = {"booking_id": "B-1", "patient_ref": "P-2001", "clinician_id": "C-01",
            "start": "2027-01-12T09:00", "end": "2027-01-12T09:15"}
    body.update(overrides)
    return body


def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok", "app": "clinicslot",
                                   "version": "1.0.0", "environment": "test"}


def test_valid_booking_is_created(client):
    response = client.post("/bookings", json=booking())
    assert response.status_code == 201
    assert response.get_json()["reason"] == "ACCEPTED"


def test_clash_returns_409(client):
    client.post("/bookings", json=booking())
    response = client.post("/bookings", json=booking(booking_id="B-2", patient_ref="P-2002",
                                                     start="2027-01-12T09:10",
                                                     end="2027-01-12T09:25"))
    assert response.status_code == 409
    assert response.get_json()["reason"] == "CLINICIAN_CONFLICT"


def test_sending_the_same_booking_twice_returns_409(client):
    client.post("/bookings", json=booking())
    response = client.post("/bookings", json=booking())
    assert response.status_code == 409
    assert response.get_json()["reason"] == "DUPLICATE_BOOKING"


def test_rule_break_returns_422(client):
    response = client.post("/bookings", json=booking(start="2027-01-12T13:15",
                                                     end="2027-01-12T13:30"))
    assert response.status_code == 422
    assert response.get_json()["reason"] == "LUNCH_BREAK"


def test_body_that_is_not_json_returns_400(client):
    response = client.post("/bookings", data="not json", content_type="text/plain")
    assert response.status_code == 400
    assert response.get_json()["reason"] == "INVALID_INPUT"


def test_list_bookings_leaves_out_patient_details(client):
    client.post("/bookings", json=booking(notes="chest pain"))
    response = client.get("/bookings?clinician=C-01")
    assert response.status_code == 200
    data = response.get_json()
    assert [b["booking_id"] for b in data["bookings"]] == ["B-1"]
    text = response.get_data(as_text=True)
    assert "P-2001" not in text
    assert "chest pain" not in text


def test_list_bookings_needs_a_clinician(client):
    assert client.get("/bookings").status_code == 400


def test_metrics_count_every_request(client):
    client.post("/bookings", json=booking())
    client.post("/bookings", json=booking())  # duplicate
    data = client.get("/metrics").get_json()
    assert data["total_requests"] == 2
    assert data["accepted"] == 1
    assert data["rejections_by_reason"] == {"DUPLICATE_BOOKING": 1}
    assert data["environment"] == "test"


def test_unexpected_error_returns_503(client, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr("src.schedule.validate_booking", broken)
    response = client.post("/bookings", json=booking())
    assert response.status_code == 503
    assert response.get_json()["accepted"] is False
