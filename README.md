# ClinicSlot - GP appointment booking validator

CSY3056 Development Operations & Software Testing - AS1

**Repository:** https://github.com/AhmedAbdallah23/csy3056-booking-validator

## What it is

ClinicSlot is an online booking system I've designed for a small GP surgery.
Patients book appointments on a website, receptionists manage the diary and
the clinicians see their list for the day.

This repo is one part of that system - the **booking validator**. Every
booking request goes through it before it gets saved, and it decides whether
the appointment is allowed or not. If this part gets it wrong, you get things
like a double-booked doctor, a patient turning up when the surgery's closed,
or the same booking going in twice and taking someone else's slot.

It's used through a small **web API** (Flask), which is how the booking
website and reception screens would talk to it. There's also a command line
version that runs a batch of requests, which is handy for demos and testing.

I haven't built the website, database or notifications - the brief is about
testing, automation and delivering the software properly, so I've focused on
that.

### Booking rules

| Rule | Detail | Reason code |
|------|--------|-------------|
| Valid request | IDs like `B-123`, `P-1234`, `C-01`; date-times with no timezone; notes up to 200 normal characters | `INVALID_INPUT` |
| No duplicates | The same `booking_id` can't go in twice (double click / retry) | `DUPLICATE_BOOKING` |
| Order | End has to be after start | `END_BEFORE_START` |
| Length | 10 to 60 minutes | `TOO_SHORT` / `TOO_LONG` |
| Slots | Start and end on a 5 minute boundary | `MISALIGNED_SLOT` |
| Opening days | Mon-Fri; Saturday only if the feature flag is on; Sunday closed | `CLINIC_CLOSED` |
| Opening hours | Mon-Fri 08:00-18:00, Saturday 09:00-12:00 | `OUTSIDE_HOURS` |
| Lunch closure (CR-201) | Nothing can overlap 13:00-14:00 on weekdays; ending at 13:00 or starting at 14:00 is fine | `LUNCH_BREAK` |
| Notice | At least 2 hours ahead, at most 90 days ahead | `INSUFFICIENT_NOTICE` / `TOO_FAR_AHEAD` |
| Clinician clash | A clinician can't have overlapping appointments (back to back is fine) | `CLINICIAN_CONFLICT` |
| Patient clash | A patient can't be in two appointments at once | `PATIENT_CONFLICT` |
| Something unexpected breaks | The booking gets refused rather than risk a bad one going through (fail closed) | `INTERNAL_ERROR` |

## Project structure

```
src/
  validator.py      the booking rules - reads a request and accepts/rejects it
  schedule.py       keeps the accepted bookings, logs every decision, counts metrics
  monitoring.py     logging setup, metrics and the rejection rate alert
  config.py         rule values + settings from environment variables
  api.py            the web API (what the container runs)
  cli.py            command line version - runs a batch of requests from a file
  version.py        release version
tests/
  unit/             one rule at a time - normal, boundary, invalid and edge cases
  integration/      schedule + validator + logs together, CLI system tests, release scripts
  regression/       tests for bugs I've fixed (see docs/DEFECT_LOG.md)
scripts/
  build_release.py  builds dist/clinicslot-<version>-build<N>.zip + build-info.txt
  verify_release.py fails if the ZIP is missing files or has stuff in it that shouldn't be there
  smoke_test_api.py calls the API in a running container (used by Jenkins)
infra/terraform/    makes the dev/test/staging/prod settings files (Infrastructure as Code)
data/               made up sample booking requests (no real patient data)
docs/               defect log
Jenkinsfile         CI/CD pipeline
Dockerfile          container image for the component and its tests
```

## Running it locally

You need Python 3.11 or newer (I used 3.12).

```bat
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements-dev.txt
```

Run the tests:

```bat
python -m pytest -v
python -m pytest tests/unit -v                 :: just the unit tests
python -m coverage run -m pytest
python -m coverage report                      :: line + branch coverage
```

Run it on the sample requests:

```bat
python -m src.cli --input data/sample_requests.json --now 2027-01-11T08:00 --metrics-out reports/metrics.json
```

`--now` fixes the current time so you get the same output every time. Leave it
off to use the real clock.

Run the API:

```bat
python -m src.api                              :: http://127.0.0.1:8000
```

| Method | URL | What it does |
|--------|-----|--------------|
| POST | `/bookings` | Checks a booking (JSON body) and saves it if it's allowed |
| GET | `/bookings?clinician=C-01` | That clinician's accepted bookings (no patient details) |
| GET | `/health` | Is the service up - used by the Docker healthcheck and Jenkins |
| GET | `/metrics` | Accepted/rejected counts, rejection rate and any alerts |

Status codes: `201` accepted, `400` bad request, `409` clash or duplicate,
`422` breaks a booking rule, `503` something unexpected went wrong.

Change the date in this example to a weekday in the next 90 days, otherwise the
booking window rule will refuse it:

```bat
curl -X POST http://127.0.0.1:8000/bookings -H "Content-Type: application/json" -d "{\"booking_id\": \"B-1\", \"patient_ref\": \"P-2001\", \"clinician_id\": \"C-01\", \"start\": \"2027-03-09T09:00\", \"end\": \"2027-03-09T09:15\"}"
```

The other checks Jenkins runs, if you want to run them yourself:

```bat
python -m ruff check src tests scripts
python -m bandit -r src scripts -ll
python scripts/build_release.py
python scripts/verify_release.py
```

## Docker

```bat
docker build -t clinicslot:1.0.0 .
docker run --rm -p 8000:8000 clinicslot:1.0.0             :: runs the API on http://127.0.0.1:8000
docker run --rm clinicslot:1.0.0 python -m pytest -v      :: runs the tests inside the container
docker run --rm clinicslot:1.0.0 python -m src.cli --input data/sample_requests.json --now 2027-01-11T08:00
```

The image uses a pinned `python:3.12-slim` base, installs the dependencies
before copying the code (so that layer gets cached), and doesn't run as root.
It has a `HEALTHCHECK` that calls `/health`, so `docker ps` shows whether the
API is actually answering, not just whether the container is running.

You can start the same image with each environment's settings:

```bat
docker run --rm -p 8000:8000 --env-file envs/staging.env clinicslot:1.0.0
```

The `envs/*.env` files come from Terraform (next section).

## Environments (Terraform)

`infra/terraform` has the settings for dev, test, staging and prod in one
place and writes out an env file for each one. It only uses Terraform's
`local` provider so nothing gets created in the cloud (and it doesn't cost
anything).

```bat
cd infra\terraform
terraform init
terraform validate
terraform plan
terraform apply
```

| Setting | dev | test | staging | prod |
|---------|-----|------|---------|------|
| LOG_LEVEL | DEBUG | INFO | INFO | INFO |
| FEATURE_SATURDAY_CLINIC | true | true | true | **false** |
| ALERT_REJECTION_RATE | 0.5 | 0.5 | 0.3 | 0.3 |

The Saturday clinic code is deployed everywhere but only gets switched on in
prod when the surgery's ready, so deploying it and releasing it are two
separate decisions. `examples/aws_ec2.tf.example` is a rough idea of how a
hosted version could be set up on AWS - I haven't applied it.

## Jenkins pipeline

I run this as a **Multibranch Pipeline** in Jenkins (Git source -> this repo's
HTTPS URL, script path `Jenkinsfile`, scan every minute), so `main` and every
feature/fix branch get built on their own. A normal Pipeline job pointed at
`*/main` like in practical 4 works too. Jenkins needs Python, Git and Docker
on its PATH.

| # | Stage | What it does | Evidence |
|---|-------|--------------|----------|
| 1 | Checkout | Gets the Jenkinsfile and code from GitHub, records the branch + commit | commit hash in console |
| 2 | Setup Environment | Fresh virtual environment, pinned dependencies, reads the app version | Python version, image tag |
| 3 | Lint | `ruff` - catches obvious mistakes in a few seconds | ruff output |
| 4 | Security Scan | `bandit` SAST, any medium/high finding fails the build | `reports/bandit.json` |
| 5 | Unit Tests | Quick tests for each rule, with coverage | JUnit results `unit-tests.xml` |
| 6 | Integration & Regression Tests | Parts working together, CLI system tests, fixed bugs | JUnit results `integration-tests.xml` |
| 7 | Coverage Gate | Fails if line+branch coverage is under 90% | `coverage.xml`, HTML report |
| 8 | Package Release | Versioned ZIP + `build-info.txt` (version, build, commit, time) | `dist/` |
| 9 | Verify Release | Checks the ZIP has what it needs and nothing it shouldn't | console |
| 10 | Docker Build | Builds `clinicslot:<version>-<commit>` (and moves `:latest` on main only) | `docker image ls` |
| 11 | Container Smoke Test | Runs the tests inside the image, the CLI demo, then starts the API and calls it (health, a booking, a clash, metrics) | `reports/container-run.log`, `reports/api-container.log` |
| 12 | Archive Release | Keeps the ZIP and build-info against the build | Build artifacts |
| 13 | Promote to Staging | Only if `PROMOTE_TO_STAGING` is ticked: waits for someone to approve, then tags the same image `:staging` | input step, tags |

If any stage fails the pipeline stops there, so a failing test means no ZIP
and no image. The multibranch job scans GitHub every minute, so pushing to any
branch starts a build of that branch by itself.

## Release and rollback

- Every image is tagged `<version>-<short commit>`, e.g. `clinicslot:1.0.0-c69eb0a`,
  so a tag always means one exact version of the code. (It used to be the build
  number, but each branch has its own build #1, #2... so the tags got
  overwritten - see DEF-005.) `build-info.txt` records the commit and build
  number as well.
- **Build once, promote the same image** - staging and prod run the exact image
  that passed the pipeline, only the env file changes.
- Before promoting, whatever was in staging gets tagged `:staging-previous`.
- **Rollback:**
  1. Pick the last version that still has what the callers need, e.g. the API.
     That's often `:staging-previous`, but not always (see DEF-009).
  2. Tag it and restart the container:
     `docker tag clinicslot:<version>-<commit> clinicslot:staging`
  3. Call `/health`. It's only recovered once that answers.
- New stuff like the Saturday clinic goes out behind a feature flag, so it can
  be switched off without redeploying.

## Monitoring and security

- Every decision gets logged as `key=value` (request ID, clinician, time,
  outcome, reason, how long it took). Patient refs and notes are never logged.
- At the end of a run it logs a summary and raises a `HIGH_REJECTION_RATE`
  alert if too many requests are getting rejected (it needs at least 5
  requests first, so one rejection can't set it off).
- Input is checked properly (ID formats, no control characters), which keeps
  bad data and fake log lines out.
- Bandit security gate, pinned dependency versions, container doesn't run as
  root, the release check blocks `.env`/state/log files, and there are no
  secrets in the repo.

## Bugs I found along the way

See [docs/DEFECT_LOG.md](docs/DEFECT_LOG.md).
