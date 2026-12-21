# Defect log

Every bug I hit while building and delivering this, written up the way we did
the week 1 practical: what I expected, what actually happened, the evidence,
and only then the fix. After each fix I re-ran everything.

| ID | How I found it | Status | What stops it coming back |
|----|----------------|--------|---------------------------|
| DEF-001 | Running the CLI by hand | Fixed | `test_def001_messages_show_readable_durations` |
| DEF-002 | Running the tests inside the Docker image | Fixed | Container Smoke Test stage runs pytest in the image every build |
| DEF-003 | First ever Jenkins build (main #1) | Fixed | Jenkins compiles the Jenkinsfile on every build |
| DEF-004 | Reading through cli.py, then proved with a test in Jenkins | Fixed | `test_crafted_booking_id_cannot_add_fake_lines_to_output` |
| DEF-005 | Spotted in the Jenkins build descriptions, checked with docker inspect | Fixed | Image tag includes the commit, `latest` only moves on main |
| DEF-006 | Jenkins build causes on main #4 and #5 | Fixed | One build per push now |
| DEF-007 | Jenkins fingerprints page for main #9 | Fixed | Packaging clears old ZIPs first |
| DEF-008 | Build stuck "waiting for executor", Jenkins node page | Fixed (environment) | Jenkins disk space monitor + regular clean-up |
| DEF-009 | Practising a rollback in staging | Fixed (rollback steps changed) | Roll back to a compatible version, then check `/health` |
| DEF-010 | Checking the whole project before submitting | Fixed | Smoke test works out its own date |

---

## DEF-001 - Messages showed times like "2:00:00"

**How I found it:** after adding the booking schedule I ran the sample
requests through the CLI:

```
python -m src.cli --input data/sample_requests.json --now 2027-01-11T08:00
```

**What I expected:** something a patient would understand, like
"Appointments must be booked at least 2 hours in advance".

**What I got:**

```
B-1006  REJECTED  INSUFFICIENT_NOTICE  Appointments must be booked at least 2:00:00 in advance
B-1009  REJECTED  TOO_LONG             Appointments can be at most 1:00:00 long
```

**Why:** I'd put the `timedelta` values from the rules straight into an
f-string, so Python printed them as H:MM:SS. The rule logic was fine, it was
just the wording. None of my unit tests checked the message text so nothing
failed - they only checked the reason code.

**Fix:** added a small `describe()` function in `src/validator.py` that turns
a duration into "2 hours" / "60 minutes" / "10 minutes", and used it in the
three messages.

**Stopping it coming back:** added a regression test that checks all three
messages and makes sure `:00:00` never shows up. Main thing I learnt: passing
tests only prove what the asserts actually check.

---

## DEF-002 - Tests passed on my laptop but 4 failed in the container

**How I found it:** once the Dockerfile was done I built the image and ran the
tests inside it:

```
docker build -t clinicslot:1.0.0-blocal .
docker run --rm clinicslot:1.0.0-blocal python -m pytest -q
...
FAILED tests/integration/test_release_scripts.py::test_verify_main_exit_codes
4 failed, 122 passed
```

Same tests on my laptop: 126 passed.

**Evidence:**

```
E   FileNotFoundError: [Errno 2] No such file or directory: '/app/README.md'
```

`docker run --rm clinicslot:1.0.0-blocal ls` showed the image only had
`data pyproject.toml requirements.txt scripts src tests` - no README.md or
Dockerfile in there.

**Why:** the release packaging tests build a release ZIP, and that needs the
whole repo (README, Dockerfile). I'd copied `scripts/` and all of `tests/` into
the image but not those files. Basically the "works on my machine" thing from
week 3 - same code, different environment.

**Options I thought about:**
1. Copy README.md and the Dockerfile into the image as well. Tests would pass,
   but the running service would be carrying build files it never uses.
2. Keep the release tooling out of the image. The packaging scripts only run on
   the Jenkins agent (Package Release / Verify Release stages) so their tests
   should run there too.

**Fix:** went with option 2. Took `COPY scripts` out of the Dockerfile and
added `scripts` and `tests/integration/test_release_scripts.py` to
`.dockerignore`. Now the image has the component and the tests for the
component, nothing else.

**Stopping it coming back:** the Container Smoke Test stage runs
`python -m pytest` inside the new image on every build, so if the image and the
repo ever get out of step the build fails before anything is archived.

---

## DEF-003 - First Jenkins build failed before any stage even ran

**How I found it:** the very first build on my Jenkins (`main #1`) went
straight to FAILURE and the stage view was empty.

**Console output:**

```
Obtained Jenkinsfile from a095b23cc04a04b103e9705662448dd78b692e45
org.codehaus.groovy.control.MultipleCompilationErrorsException: startup failed:
WorkflowScript: 79: Step does not take a single required parameter - use named parameters instead @ line 79, column 17.
                   run "${env.PYTHON} -m venv .venv"
```

**Why:** this was my pipeline's fault, not the app's. I'd written a helper
function called `run` (to pick `bat` on Windows or `sh` on Linux), but `run` is
already the name of a Jenkins step on my server. Jenkins used its own `run`
step instead of mine, so the Jenkinsfile didn't compile and nothing ran. I
couldn't have caught this locally because nothing apart from Jenkins compiles
a Jenkinsfile.

**Fix:** renamed my helper to `runCmd` and changed every call. No app code
touched.

**What I took from it:** like lecture 4 says, start at the first error and work
out which layer it's in (source, agent, application or pipeline). Here the app
and tests were fine, it was the delivery setup that was wrong.

---

## DEF-004 - A booking ID could add fake lines to the CLI output

**How I found it:** reading back through `src/cli.py`. The results table
printed the raw `booking_id` straight from the request, even though the logs
were already using a checked version. So a booking ID with a newline in it
could print an extra line that looks like a real result:

```
B-1        REJECTED  INVALID_INPUT  ...
B-9999     ACCEPTED  ...            <- never actually accepted
```

Reception staff would read this output, and it could get saved or read by
another script, so a fake "ACCEPTED" line is a real problem.

**Proved it with a test first** (branch `fix/cli-output-booking-id`): commit
`2e5e548` only added
`test_crafted_booking_id_cannot_add_fake_lines_to_output`, no code changes.
Jenkins build 1 on that branch failed:

```
FAILED tests/integration/test_cli_system.py::test_crafted_booking_id_cannot_add_fake_lines_to_output - assert not True
======================== 1 failed, 33 passed =========================
Stage "Coverage Gate" skipped due to earlier failure(s)
Stage "Package Release" skipped due to earlier failure(s)
...
Stage "Archive Release" skipped due to earlier failure(s)
```

Good to see the pipeline do its job here - the failing test stopped the build
at Integration & Regression Tests so no ZIP or Docker image got made.

**Fix:** renamed the ID helper in the schedule to `safe_request_id()` (it only
gives back IDs in the right format, otherwise "unknown") and used it in the CLI
table too. So there's one function for anywhere an ID gets printed. Build 2 on
the branch went green, 127/127.

**Stopping it coming back:** the test stays in the suite.

---

## DEF-005 - Docker image tags got overwritten by other branches

**How I found it:** after the lunch-break branch built, its build 2
description said `clinicslot:1.0.0-b2`. But main's build 2 had already made an
image called `clinicslot:1.0.0-b2`. Each branch in the multibranch job counts
its builds from 1, so two branches can easily end up with the same number.

**Checked it with docker:**

```
> docker image inspect clinicslot:1.0.0-b2   (revision label)
a0f6fb6...   <- lunch-break branch, not main's c94996a
> docker image inspect clinicslot:1.0.0-b3
ece5eb2...   <- lunch-break branch, not main's d41c3a0
```

Full output is in the evidence folder (24-DEF-005-image-tags-overwritten.txt).
`latest` had moved to the feature branch image as well.

**Why it matters:** the whole point of the tag is knowing exactly what code is
running so you can roll back to it (lectures 6 and 8). If I'd rolled back to
"1.0.0-b2" thinking it was the tested main build, I'd actually have got
unreviewed feature branch code. Nothing failed and every build was green - I
only noticed by actually reading the build descriptions.

**Fix (branch `fix/image-tag-per-commit`):**
- image tag is now `<version>-<short commit>`, e.g. `clinicslot:1.0.0-c69eb0a`.
  A commit hash can't clash between branches, and building the same commit
  again just gives the same tag
- `latest` only moves when the branch is `main`
- README updated to match

The release ZIP names still use the build number but that's fine, Jenkins
keeps artifacts per build so they can't overwrite each other.

---

## DEF-006 - Every push to main was getting built twice

**How I found it:** after merging PR 2, main got two builds (#4 and #5) about
a minute apart for the same commit `c69eb0a`. Checked why in Jenkins:

```
main #4  c69eb0a  "Started by an SCM change"   (pollSCM in the Jenkinsfile)
main #5  c69eb0a  "Branch indexing"            (the multibranch scan)
```

`main #3` even listed both causes.

**Why:** I'd kept the `pollSCM('H/2 * * * *')` trigger from practical 4, but
that was for a normal pipeline job. The multibranch job already scans GitHub
every minute and starts builds itself, so two things were reacting to the same
push. Nothing broke, but it wasted a couple of minutes of executor time each
push and made the build history confusing. With the old build-number tags it
would've made two different tags for the same code too.

**Fix (branch `fix/duplicate-builds`):** took the `triggers { pollSCM }` block
out of the Jenkinsfile and left a comment saying why. The multibranch scan is
the only trigger now. README updated. After merging, main build 8 was the only
build for its commit, so it worked.

---

## DEF-007 - Every build was archiving all the old release ZIPs

**How I found it:** looking at the fingerprints page for `main #9` while
taking screenshots. It listed `clinicslot-1.0.0-build2.zip` all the way up to
`build9.zip` - so build 9 had archived every release ZIP since build 2, not
just its own. Looking back, the artifacts for `main #3` already had both
`build2.zip` and `build3.zip` in them.

**Why:** Jenkins keeps the workspace between builds on the same branch, and
nothing ever cleared out `dist/`. So the old ZIPs just piled up, and the
Archive Release stage (`dist/*.zip`) picked all of them up every time.

**Why it matters:** if someone opened a build's artifacts to grab "the
release", there'd be a whole list of ZIPs and they could easily take the
wrong version. It also means the archive keeps growing for no reason.

**Fix (branch `fix/stale-release-zips`):** `scripts/build_release.py` now
deletes any old `clinicslot-*.zip` in the output folder before it builds the
new one. Checked it locally by putting two fake old ZIPs in `dist/` first -
after running the script only the new ZIP was left, and the release check
still passed.

---

## DEF-008 - Jenkins stopped building because the disk was nearly full

**How I found it:** after pushing the API branch, build 1 on
`feature/booking-api` started but never got past this:

```
[Pipeline] node
Still waiting to schedule task
Waiting for next available executor
```

Both executors showed as idle, so it wasn't another build hogging them. The
Built-In Node page explained it:

```
Disk space is below threshold of 1.00 GiB. Only 830.55 MiB out of 237.14 GiB
left on C:\Users\ahmed\jenkins-csy3056.
```

Jenkins had taken its own node offline to protect itself, so nothing could run.

**Why:** nothing in the code - this was the build environment (the "agent /
tooling" type of failure from lecture 4). My laptop's C: drive was almost full,
and the delivery setup was making it worse over time:

| What | Size |
|------|------|
| Docker's virtual disk (images + build cache from every build) | 7.4 GB |
| pip download cache | 917 MB |
| Jenkins workspaces (a fresh `.venv` for every branch) | 527 MB |

Every branch gets its own workspace and virtual environment, and every build
adds another Docker image, so the more branches I made the faster it filled up.

**Fix:**
- deleted the Jenkins workspaces for this project (Jenkins rebuilds them on the
  next build, so nothing is lost)
- cleared the pip cache
- removed the old `clinicslot` images and the Docker build cache (kept
  `latest` and `staging`)
- freed up some space on the laptop myself as well

That took free space from 0.61 GB to 1.80 GB. I used "Refresh status" on the
Nodes page so Jenkins re-checked the disk, the node came back online and the
waiting build carried on by itself and passed. Evidence is in the evidence
folder (65-67).

**What I took from it:** the Jenkins disk monitor did exactly what it should -
it's better for builds to wait than to fail half way through a Docker build
with a full disk. I didn't lower the threshold to get round it, because that
would just hide the problem. In a real setup builds would run on separate
agents (or containers) that get cleaned up after each build, rather than on the
controller itself, and old images/workspaces would be cleared on a schedule.
Jenkins actually shows a warning about building on the built-in node for this
reason.

---

## DEF-009 - Rolling back to the previous version took the API away

**How I found it:** I'd written a rollback plan but never tried it, so I
promoted main build 15 to staging and then rolled it back, following my own
README:

```
docker tag clinicslot:staging-previous clinicslot:staging
docker run -d --name slot --env-file envs/staging.env -p 127.0.0.1:8001:8000 clinicslot:staging
```

**What I expected:** the older version running and answering `/health`.

**What I got:** no answer after 10 seconds, and the container had already
stopped:

```
slot  Exited (0)  "python -m src.cli ..."
```

**Why:** the last time I'd promoted anything was main build 9, which was before
I added the API. So `staging-previous` was a version that only runs the command
line demo and then exits. The rollback itself worked, it just went back to
something the booking website couldn't have used. It exited with code 0 as
well, so nothing looked like an error unless you checked `/health`.

**Fix (branch `fix/rollback-target`):** changed the rollback steps in the
README. You now pick the last version that has what the callers need, using its
commit tag, and it only counts as recovered once `/health` answers. Tried it
with `clinicslot:1.0.0-30c4253` (the last main build before this one with the
API) and it was healthy again in 1.6 seconds. That's one container on my
laptop, so a real service would take longer.

**Stopping it coming back:** it's a manual step for now, so it depends on
someone following the README. A better version would be for the pipeline to
check `/health` after a promotion and roll back by itself if it fails. Evidence
is in the evidence folder (83-85).

---

## DEF-010 - The API smoke test was going to stop working on 12 January

**How I found it:** going through the whole project before submitting, I
noticed `scripts/smoke_test_api.py` always booked 12 January 2027 at 09:00. The
rules need 2 hours' notice, so that date would stop being valid.

**Checked it by moving the clock forward** (the API takes the clock as a
parameter, so I didn't have to wait):

```
2027-01-12T06:59   201 ACCEPTED
2027-01-12T07:01   422 INSUFFICIENT_NOTICE
2027-01-14T09:00   422 INSUFFICIENT_NOTICE
```

**Why it matters:** the smoke test expects a 201, so from 07:00 on 12 January
every Jenkins build would have failed at Container Smoke Test, even though
nothing was wrong with the code. Every build so far was green, so nothing
pointed to it.

**Why:** I was careful to pass a fixed time into the pytest tests, but this
script talks to a real container using the real clock, so a fixed date doesn't
work there.

**Fix (branch `fix/smoke-test-date`):** the script now books the first weekday
that's at least a week away. I checked that date against the API for every day
of the next year at three times of day and it was accepted every time. The
example in the README had the same problem, so I moved its date and added a
note to change it.

**What I took from it:** a green build only tells you it works today. Anything
with a date in it needs checking against a later clock as well.

---

## Not a bug - CR-201 red build (TDD)

For the lunch-break change (CR-201) I wrote the tests first on purpose, like
the week 5 practical, so the first build was meant to fail:

- `e16f70b` tests only: build 1 on `feature/lunch-break-closure` failed at Unit
  Tests, 9 failed / 96 passed, everything after it skipped
- `a0f6fb6` the rule itself: build 2 green, 139/139

That's an unmet requirement showing up in CI before the code exists, rather
than a defect, so it isn't numbered above.

---

## Pipeline negative tests (checking each gate actually blocks)

The real bugs above only made a few stages go red (compile, tests). To be sure
every gate actually does its job, I ran negative tests on a separate branch
(`test/pipeline-negative-tests`) - same idea as the broken Dockerfile in
practical 3, the broken Jenkinsfile in practical 4, the syntax error test in
the week 8 lab and the Bandit gate in practical 11. Each commit put in one
known problem, I checked the build failed at the right stage with everything
after it skipped, then moved on to the next one.

| Build | What I put in | Stage that failed | What it shows |
|-------|---------------|-------------------|---------------|
| 1 | unused `import os` in cli.py | Lint | ruff catches it in seconds (F401) before any tests run |
| 2 | `eval()` debug helper in monitoring.py | Security Scan | lint and all 139 tests pass, but Bandit flags B307 (medium) and blocks it |
| 3 | coverage minimum raised to 100% | Coverage Gate | all 139 tests pass but 99% < 100%, so the release is still blocked |
| 4 | Dockerfile copies `config/prod.yaml` which doesn't exist | Docker Build | build-time failure, `"/config/prod.yaml": not found`, no image made |
| 5 | CMD runs `src.app` which doesn't exist | Container Smoke Test | image builds and 128 tests pass inside it, but the real start command fails with `No module named src.app` |
| 6 | everything put back | none - green | |

In every one of builds 1-5 nothing got archived and no image was tagged for
release. Build 5 is the one I like most - it's exactly the lecture 3 point that
a successful docker build doesn't mean the container actually works.
