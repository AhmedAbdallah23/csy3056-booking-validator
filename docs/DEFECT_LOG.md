# Defect and investigation log

Same approach as the Week 1 practical: write down what was expected, what
actually happened and the evidence *before* changing anything, then make the
smallest justified fix and re-run everything.

| ID | Found by | Status | Regression test |
|----|----------|--------|-----------------|
| DEF-001 | Manual run of the CLI | Fixed | `test_def001_messages_show_readable_durations` |
| DEF-002 | Running the test suite inside the Docker image | Fixed | Container Smoke Test stage (runs pytest in the image every build) |
| DEF-003 | First Jenkins build (main #1) | Fixed | Every Jenkins build compiles the Jenkinsfile first |
| DEF-004 | Code review, confirmed by Jenkins (fix/cli-output-booking-id #1) | Fixed | `test_crafted_booking_id_cannot_add_fake_lines_to_output` |
| DEF-005 | Noticed in Jenkins build descriptions, checked with docker inspect | Fixed | Image tag now includes the commit, `latest` only moves on main |
| DEF-006 | Jenkins build causes on main #4 and #5 | Fixed | Each push should now give exactly one build per branch |

---

## DEF-001 - Rejection messages showed raw time values

**Found:** running the sample requests through the CLI after adding the
booking schedule (`python -m src.cli --input data/sample_requests.json --now 2027-01-11T08:00`).

**Expected:** a patient-facing message such as
"Appointments must be booked at least 2 hours in advance".

**Actual:**

```
B-1006  REJECTED  INSUFFICIENT_NOTICE  Appointments must be booked at least 2:00:00 in advance
B-1009  REJECTED  TOO_LONG             Appointments can be at most 1:00:00 long
```

**Cause:** the messages put the `timedelta` rule values straight into an
f-string, so Python printed them as `H:MM:SS`. The logic was right; the
wording that a receptionist or patient would see was not. None of the unit
tests checked the message text, so nothing failed.

**Fix:** added `describe()` in `src/validator.py` to turn a duration into
"2 hours" / "60 minutes" / "10 minutes" and used it in the three messages.

**Prevention:** added a regression test that checks the wording of all three
messages and that `:00:00` never appears. Lesson: a passing suite only proves
what the assertions check - the unit tests checked the reason code but not
the message.

---

## DEF-002 - Tests passed locally but 4 failed inside the container

**Found:** after adding the Dockerfile, building the image and running the
suite inside it:

```
docker build -t clinicslot:1.0.0-blocal .
docker run --rm clinicslot:1.0.0-blocal python -m pytest -q
...
FAILED tests/integration/test_release_scripts.py::test_verify_main_exit_codes
4 failed, 122 passed
```

On the laptop the same command gave 126 passed.

**Evidence:**

```
E   FileNotFoundError: [Errno 2] No such file or directory: '/app/README.md'
```

`docker run --rm clinicslot:1.0.0-blocal ls` showed the image only contains
`data pyproject.toml requirements.txt scripts src tests` - no README.md or
Dockerfile.

**Cause:** the release-packaging tests build a release ZIP, which needs the
whole repository (README, Dockerfile). The Dockerfile copied `scripts/` and all
of `tests/` into the image, but not those files. Classic "works on my
machine": same code, different environment.

**Options considered:**
1. Copy README.md and Dockerfile into the image too - makes the tests pass,
   but ships build files the running service never uses.
2. Keep release tooling out of the runtime image - the packaging scripts run on
   the Jenkins agent (Package Release / Verify Release stages), so their tests
   belong there as well.

**Fix:** option 2. Removed `COPY scripts` from the Dockerfile and added
`scripts` and `tests/integration/test_release_scripts.py` to `.dockerignore`.
The image now contains the component and the tests for the component.

**Prevention:** the Container Smoke Test stage runs `python -m pytest` inside
the freshly built image on every build, so a mismatch between the image and
the repo fails the pipeline before anything is archived.

---

## DEF-003 - First Jenkins build failed before any stage ran

**Found:** Jenkins build `main #1`, the first run of the pipeline on the local
Jenkins server. The build went straight to FAILURE with no stages in the
Stage View.

**Evidence (console output):**

```
Obtained Jenkinsfile from a095b23cc04a04b103e9705662448dd78b692e45
org.codehaus.groovy.control.MultipleCompilationErrorsException: startup failed:
WorkflowScript: 79: Step does not take a single required parameter - use named parameters instead @ line 79, column 17.
                   run "${env.PYTHON} -m venv .venv"
```

**Cause:** a pipeline fault, not an application fault. The Jenkinsfile defined
a helper function called `run` (to switch between `bat` and `sh`), but `run`
is already the name of a Jenkins pipeline step on this server. Declarative
Pipeline resolved `run "..."` to that step instead of the helper, so the
script failed to compile and no stage executed. It could not be caught
locally because nothing outside Jenkins compiles a Jenkinsfile.

**Fix:** renamed the helper to `runCmd` and updated every call. No
application code changed.

**Lesson:** start diagnosis at the first error and identify which layer it is
in (Lecture 4: source, agent, application or pipeline). Here the app and tests
were fine - the delivery definition was wrong.

---

## DEF-004 - Crafted booking ID could add fake rows to the CLI output

**Found:** reviewing `src/cli.py`. The decision table printed the raw
`booking_id` from the request, while the logs already used a checked ID. A
booking ID containing a newline could therefore print an extra line that looks
like a real result:

```
B-1        REJECTED  INVALID_INPUT  ...
B-9999     ACCEPTED  ...            <- never actually accepted
```

Reception staff read this output and it could be saved or parsed by another
script, so a fake "ACCEPTED" row is misleading.

**Reproduced with a test first (branch `fix/cli-output-booking-id`):**
commit `2e5e548` added
`test_crafted_booking_id_cannot_add_fake_lines_to_output` without changing
the code. Jenkins build **fix/cli-output-booking-id #1** failed:

```
FAILED tests/integration/test_cli_system.py::test_crafted_booking_id_cannot_add_fake_lines_to_output - assert not True
======================== 1 failed, 33 passed =========================
Stage "Coverage Gate" skipped due to earlier failure(s)
Stage "Package Release" skipped due to earlier failure(s)
...
Stage "Archive Release" skipped due to earlier failure(s)
```

The quality gate worked as intended: the failing test stopped the build at
"Integration & Regression Tests", so no release ZIP or Docker image was made.

**Fix:** renamed the schedule's ID helper to `safe_request_id()` (only returns
IDs matching the expected format, otherwise `unknown`) and used it for the CLI
table as well as the logs. One function now covers every place an ID is
printed.

**Prevention:** the new test stays in the suite as a regression test.

---

## DEF-005 - Docker image tags got overwritten by other branches

**Found:** after the lunch-break branch built, its Jenkins build #2 description
said `clinicslot:1.0.0-b2`. But `main` build #2 had already made an image called
`clinicslot:1.0.0-b2`. Each branch in the multibranch job counts its builds from
1, so two branches can end up with the same build number.

**Checked it with Docker:**

```
> docker image inspect clinicslot:1.0.0-b2   (revision label)
a0f6fb6...   <- lunch-break branch, not main's c94996a
> docker image inspect clinicslot:1.0.0-b3
ece5eb2...   <- lunch-break branch, not main's d41c3a0
```

Full output saved in the evidence folder (24-DEF-005-image-tags-overwritten.txt).
`latest` had moved to the feature branch image as well.

**Why it matters:** the whole point of the tag is to know exactly what code is
running and to be able to roll back to it (lecture 6 and 8). If I'd rolled back
to "1.0.0-b2" thinking it was the tested main build, I'd actually have got
unreviewed feature branch code. Nothing failed, every build was green - it only
showed up by reading the build descriptions properly.

**Fix (branch `fix/image-tag-per-commit`):**
- image tag is now `<version>-<short commit>`, e.g. `clinicslot:1.0.0-c69eb0a`.
  A commit hash can't clash between branches, and building the same commit
  again just gives the same tag
- `latest` is only moved when the branch is `main`
- README updated to match

The release ZIP names still use the build number but that's fine, Jenkins keeps
artifacts per build so they can't overwrite each other.

---

## DEF-006 - Every push to main was being built twice

**Found:** after merging PR #2, `main` got two builds (#4 and #5) about a
minute apart for the same commit `c69eb0a`. Checked the build causes in Jenkins:

```
main #4  c69eb0a  "Started by an SCM change"   (pollSCM in the Jenkinsfile)
main #5  c69eb0a  "Branch indexing"            (the multibranch scan)
```

`main #3` even listed both causes.

**Cause:** I'd kept the `pollSCM('H/2 * * * *')` trigger from practical 4 (that
was for a normal pipeline job). The multibranch job already scans GitHub every
minute and starts builds by itself, so two different things were both reacting
to the same push. Nothing broke, but it wasted a couple of minutes of executor
time per push and made the build history confusing. With the old build-number
image tags it would also have made two different tags for the same code.

**Fix (branch `fix/duplicate-builds`):** took the `triggers { pollSCM }` block
out of the Jenkinsfile and left a comment saying why. The multibranch scan is
now the only trigger. README updated.
