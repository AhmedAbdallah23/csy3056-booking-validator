"""Small web API for the booking validator.

This is how the rest of ClinicSlot (the booking website, reception screens)
would talk to the validator. It doesn't add any new booking rules - every
request goes through the same BookingSchedule the CLI uses.

    POST /bookings                     check a booking, save it if it's allowed
    GET  /bookings?clinician=C-01      a clinician's accepted bookings
    GET  /health                       is the service up (used by Docker/Jenkins)
    GET  /metrics                      counts of accepted/rejected requests

Run it locally with:  python -m src.api   (then http://127.0.0.1:8000/health)
"""

import os
from datetime import datetime

from flask import Flask, jsonify, request

from .config import load_settings
from .monitoring import check_alerts, configure_logging
from .schedule import BookingSchedule
from .validator import Reason
from .version import APP_NAME, APP_VERSION

# Rejections where the request was fine but clashes with something that already
# exists get 409 Conflict, broken requests get 400, everything else that breaks
# a booking rule gets 422.
_CONFLICT = {Reason.CLINICIAN_CONFLICT, Reason.PATIENT_CONFLICT, Reason.DUPLICATE_BOOKING}


def _status_for(result):
    if result.accepted:
        return 201
    if result.reason == Reason.INVALID_INPUT:
        return 400
    if result.reason in _CONFLICT:
        return 409
    if result.reason == Reason.INTERNAL_ERROR:
        return 503
    return 422


def create_app(settings=None, clock=datetime.now):
    settings = settings or load_settings()
    log = configure_logging(settings.log_level)
    schedule = BookingSchedule(settings.rules, clock=clock, logger=log)

    app = Flask(__name__)
    app.config["SCHEDULE"] = schedule

    @app.get("/health")
    def health():
        return jsonify(status="ok", app=APP_NAME, version=APP_VERSION,
                       environment=settings.environment)

    @app.post("/bookings")
    def create_booking():
        body = request.get_json(silent=True)
        # A body that isn't JSON at all still goes through the validator, so it
        # gets logged and counted like any other bad request
        result = schedule.submit(body)
        return jsonify(accepted=result.accepted, reason=result.reason.value,
                       message=result.message), _status_for(result)

    @app.get("/bookings")
    def list_bookings():
        clinician = request.args.get("clinician")
        if not clinician:
            return jsonify(error="add ?clinician=C-01 to the URL"), 400
        # Patient refs and notes are left out on purpose - reception only needs
        # to see which slots are taken
        bookings = [
            {"booking_id": b.booking_id,
             "clinician_id": b.clinician_id,
             "start": b.start.isoformat(timespec="minutes"),
             "end": b.end.isoformat(timespec="minutes")}
            for b in schedule.bookings_for(clinician)
        ]
        return jsonify(clinician=clinician, bookings=bookings)

    @app.get("/metrics")
    def metrics():
        summary = schedule.metrics.to_dict()
        summary["alerts"] = check_alerts(schedule.metrics, settings.alert_rejection_rate, log)
        summary["version"] = APP_VERSION
        summary["environment"] = settings.environment
        return jsonify(summary)

    log.info("event=api_started app=%s version=%s environment=%s",
             APP_NAME, APP_VERSION, settings.environment)
    return app


def main():
    from waitress import serve

    # Defaults to localhost only. The Dockerfile sets HOST=0.0.0.0 because
    # inside a container it has to listen on all interfaces to be reachable.
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    serve(create_app(), host=host, port=port)


if __name__ == "__main__":
    main()
