"""Command line entry point.

Runs a batch of booking requests (JSON file) through the booking schedule and
prints each decision, then logs a summary and any alerts. This is what the
Docker container runs by default.

    python -m src.cli --input data/sample_requests.json --now 2027-01-11T08:00

--now fixes the "current time" so the demo gives the same result every run.
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from .config import load_settings
from .monitoring import check_alerts, configure_logging
from .schedule import BookingSchedule
from .version import APP_NAME, APP_VERSION


def build_parser():
    parser = argparse.ArgumentParser(prog="clinicslot", description="Check appointment requests")
    parser.add_argument("--input", required=True, help="JSON file containing a list of requests")
    parser.add_argument("--now", help="current time as YYYY-MM-DDTHH:MM (default: real time)")
    parser.add_argument("--metrics-out", help="write a metrics summary JSON file here")
    parser.add_argument("--log-file", help="also write logs to this file")
    return parser


def load_requests(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("input file must contain a JSON list of booking requests")
    return data


def main(argv=None):
    args = build_parser().parse_args(argv)
    settings = load_settings()
    log = configure_logging(settings.log_level, args.log_file)

    log.info(
        "event=startup app=%s version=%s environment=%s saturday_clinic=%s",
        APP_NAME, APP_VERSION, settings.environment, settings.rules.saturday_clinic_enabled,
    )

    try:
        now = datetime.fromisoformat(args.now) if args.now else datetime.now()
        requests = load_requests(args.input)
    except (OSError, ValueError) as error:
        log.error("event=startup_failed reason=%s", error)
        print(f"Error: {error}", file=sys.stderr)
        return 2

    schedule = BookingSchedule(settings.rules, clock=lambda: now)

    print(f"{APP_NAME} {APP_VERSION} ({settings.environment}) - checking {len(requests)} requests")
    print(f"{'REQUEST':<10} {'RESULT':<9} {'REASON':<20} MESSAGE")
    for raw in requests:
        result = schedule.submit(raw)
        request_id = raw.get("booking_id", "?") if isinstance(raw, dict) else "?"
        outcome = "ACCEPTED" if result.accepted else "REJECTED"
        print(f"{str(request_id)[:10]:<10} {outcome:<9} {result.reason.value:<20} {result.message}")

    metrics = schedule.metrics
    summary = metrics.to_dict()
    log.info(
        "event=run_summary total=%d accepted=%d rejected=%d rejection_rate=%.1f%% top_reason=%s",
        metrics.total, metrics.accepted, metrics.rejected,
        metrics.rejection_rate * 100, metrics.top_rejection_reason,
    )
    summary["alerts"] = check_alerts(metrics, settings.alert_rejection_rate, log)
    summary["version"] = APP_VERSION
    summary["environment"] = settings.environment

    if args.metrics_out:
        out = Path(args.metrics_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print(f"Accepted {metrics.accepted} of {metrics.total} "
          f"({metrics.rejection_rate:.0%} rejected)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
