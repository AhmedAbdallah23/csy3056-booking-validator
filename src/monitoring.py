"""Logging and basic metrics.

Logs are key=value so they're easy to search with findstr/grep (or a log tool
like CloudWatch later). Patient refs and notes are never logged on purpose -
the booking ID, clinician and time are enough to look into a problem.
"""

import logging
import sys
from collections import Counter

LOGGER_NAME = "clinicslot"

# Don't raise an alert off the back of one or two requests - a single
# rejection would otherwise look like a 100% rejection rate.
MIN_REQUESTS_FOR_ALERT = 5


def configure_logging(level="INFO", log_file=None):
    logger = logging.getLogger(LOGGER_NAME)
    logger.handlers.clear()
    logger.setLevel(getattr(logging, level, logging.INFO))
    logger.propagate = False

    formatter = logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    handlers = [logging.StreamHandler(sys.stderr)]
    if log_file:
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    for handler in handlers:
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    return logger


class BookingMetrics:
    """Counts decisions so we can see how the service is behaving."""

    def __init__(self):
        self.total = 0
        self.accepted = 0
        self.rejections = Counter()
        self.total_ms = 0.0

    def record(self, result, elapsed_ms=0.0):
        self.total += 1
        self.total_ms += elapsed_ms
        if result.accepted:
            self.accepted += 1
        else:
            self.rejections[result.reason.value] += 1

    @property
    def rejected(self):
        return self.total - self.accepted

    @property
    def rejection_rate(self):
        if self.total == 0:
            return 0.0
        return self.rejected / self.total

    @property
    def top_rejection_reason(self):
        if not self.rejections:
            return None
        # most_common keeps insertion order for ties, so this is stable
        return self.rejections.most_common(1)[0][0]

    def to_dict(self):
        return {
            "total_requests": self.total,
            "accepted": self.accepted,
            "rejected": self.rejected,
            "rejection_rate": round(self.rejection_rate, 3),
            "rejections_by_reason": dict(self.rejections),
            "avg_decision_ms": round(self.total_ms / self.total, 3) if self.total else 0.0,
        }


def check_alerts(metrics, threshold, logger):
    """Log an alert if the rejection rate is above the threshold. Returns the alerts raised."""
    alerts = []
    if metrics.total >= MIN_REQUESTS_FOR_ALERT and metrics.rejection_rate > threshold:
        alerts.append("HIGH_REJECTION_RATE")
        logger.warning(
            "event=alert type=HIGH_REJECTION_RATE rejection_rate=%.1f%% threshold=%.1f%% "
            "top_reason=%s",
            metrics.rejection_rate * 100,
            threshold * 100,
            metrics.top_rejection_reason,
        )
    return alerts


def debug_metric(expression, metrics):
    """Quick way to work out a metric from a string while debugging."""
    return eval(expression, {}, {"m": metrics})
