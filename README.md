# ClinicSlot - GP appointment booking validator

CSY3056 Development Operations & Software Testing, AS1

ClinicSlot is a booking system I designed for a small GP surgery. This repo is
one part of it: the **booking validator**. It gets a booking request, checks it
against the surgery's rules, and either accepts it or refuses it with a reason.

You can use it through a small web API or from the command line. I haven't
built the website or database, because the coursework is about testing and
delivering the software properly.

## The rules

- Open Monday to Friday 08:00-18:00, closed for lunch 13:00-14:00
- Appointments are 10 to 60 minutes and start and end on a 5 minute mark
- At least 2 hours' notice, and no more than 90 days ahead
- A clinician or patient can't be in two appointments at once
- The same booking ID can't be used twice
- Saturday mornings (09:00-12:00) are built but switched off unless
  `FEATURE_SATURDAY_CLINIC=true`

If something unexpected goes wrong, the booking is refused.

## Setup

You need Python 3.11 or newer (I used 3.12).

```bat
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements-dev.txt
```

## Run it

Check a file of sample bookings:

```bat
python -m src.cli --input data/sample_requests.json --now 2027-01-11T08:00
```

`--now` sets the current time so you get the same results every time.

Or start the API on http://127.0.0.1:8000:

```bat
python -m src.api
```

| Request | What it does |
|---------|--------------|
| `POST /bookings` | Check a booking, and save it if it's allowed |
| `GET /bookings?clinician=C-01` | List a clinician's bookings (no patient details) |
| `GET /health` | Check the service is running |
| `GET /metrics` | Accepted and refused counts, plus any alerts |

Example booking (change the date to a weekday in the next 90 days):

```bat
curl -X POST http://127.0.0.1:8000/bookings -H "Content-Type: application/json" -d "{\"booking_id\": \"B-1\", \"patient_ref\": \"P-2001\", \"clinician_id\": \"C-01\", \"start\": \"2027-03-09T09:00\", \"end\": \"2027-03-09T09:15\"}"
```

You get `201` if it's accepted, `409` for a clash or duplicate, `422` if it
breaks a rule and `400` if the request isn't valid.

## Test it

```bat
python -m pytest
python -m coverage run -m pytest
python -m coverage report
```

## Docker

```bat
docker build -t clinicslot:1.0.0 .
docker run --rm -p 8000:8000 clinicslot:1.0.0
docker run --rm clinicslot:1.0.0 python -m pytest
```

The first `run` starts the API and the second runs the tests inside the
container.

## Jenkins pipeline

The `Jenkinsfile` is set up for a Multibranch Pipeline job pointed at this
repo, so every branch gets built. Jenkins needs Python, Git and Docker
installed.

Each build checks the code (lint and security scan), runs the tests, makes sure
coverage is at least 90%, packages a ZIP, builds the Docker image and tries it
out. If a step fails, everything after it is skipped, so a failed test means no
release.

Images are tagged with the version and commit, like `clinicslot:1.0.0-c69eb0a`.
To put one in staging, run the build with `PROMOTE_TO_STAGING` ticked and
approve it when Jenkins asks.

## Rolling back

1. Pick the last version that still has what you need, such as the API. The
   previous one isn't always right (see DEF-009 in the defect log).
2. Run `docker tag clinicslot:<version>-<commit> clinicslot:staging` and restart
   the container.
3. Check `/health` answers before calling it fixed.

## Environment settings (Terraform)

Terraform creates a settings file for dev, test, staging and prod. It only
makes local files, so it's free and nothing goes in the cloud.

```bat
cd infra\terraform
terraform init
terraform apply
cd ..\..
docker run --rm -p 8000:8000 --env-file envs/staging.env clinicslot:1.0.0
```

## What's where

| Folder | What's in it |
|--------|--------------|
| `src/` | The validator, API and command line version |
| `tests/` | Unit, integration and regression tests |
| `scripts/` | Packaging and the API smoke test, used by Jenkins |
| `infra/terraform/` | Environment settings |
| `data/` | Made up sample bookings, no real patient data |
| `docs/DEFECT_LOG.md` | Every bug I found and how I fixed it |
