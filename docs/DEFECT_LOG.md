# Defect and investigation log

Same approach as the Week 1 practical: write down what was expected, what
actually happened and the evidence *before* changing anything, then make the
smallest justified fix and re-run everything.

| ID | Found by | Status | Regression test |
|----|----------|--------|-----------------|
| DEF-001 | Manual run of the CLI | Fixed | `test_def001_messages_show_readable_durations` |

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
