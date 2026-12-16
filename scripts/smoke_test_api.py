"""Quick check that the API in a running container actually works.

Used by the Jenkins 'Container Smoke Test' stage after it starts the image:

    python scripts/smoke_test_api.py http://127.0.0.1:<port>

Waits for /health, sends a good booking and a clashing one, then checks the
metrics. Exits with 1 if anything isn't what it should be. Only uses the
standard library so it runs on the Jenkins agent with no extra installs.
"""

import http.client
import json
import sys
import time
from urllib.parse import urlsplit

# Plain http.client on purpose - it can only talk HTTP to the host and port we
# give it (urlopen would also accept file:// etc., which Bandit flags as B310)


def call(method, url, body=None):
    parts = urlsplit(url)
    conn = http.client.HTTPConnection(parts.hostname, parts.port or 80, timeout=5)
    try:
        data = json.dumps(body) if body is not None else None
        conn.request(method, parts.path or "/", body=data,
                     headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        return resp.status, json.loads(resp.read())
    finally:
        conn.close()


def wait_for_health(base, seconds=30):
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            status, body = call("GET", f"{base}/health")
            if status == 200:
                return body
        except OSError:
            pass
        time.sleep(1)
    raise SystemExit(f"API never came up at {base}/health")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    base = argv[0].rstrip("/")
    problems = []

    health = wait_for_health(base)
    print(f"health: {health}")

    good = {"booking_id": "B-9001", "patient_ref": "P-9001", "clinician_id": "C-01",
            "start": "2027-01-12T09:00", "end": "2027-01-12T09:15"}
    clash = dict(good, booking_id="B-9002", patient_ref="P-9002",
                 start="2027-01-12T09:10", end="2027-01-12T09:25")

    for name, body, expected in (("good booking", good, 201), ("clashing booking", clash, 409)):
        status, reply = call("POST", f"{base}/bookings", body)
        print(f"{name}: {status} {reply}")
        if status != expected:
            problems.append(f"{name} returned {status}, expected {expected}")

    status, metrics = call("GET", f"{base}/metrics")
    print(f"metrics: {metrics}")
    if metrics.get("total_requests") != 2:
        problems.append("metrics did not count both requests")

    if problems:
        print("API smoke test FAILED:")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print("API smoke test passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
