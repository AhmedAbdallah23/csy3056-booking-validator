"""System tests - run the whole component through its command line entry point.

This is the same thing the Docker container runs, so if these pass the
container's default command should behave the same way.
"""

import json
from pathlib import Path

import pytest

from src.cli import main

SAMPLE = Path(__file__).resolve().parents[2] / "data" / "sample_requests.json"
NOW = "2027-01-11T08:00"


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for name in ("CLINIC_ENV", "LOG_LEVEL", "ALERT_REJECTION_RATE", "FEATURE_SATURDAY_CLINIC"):
        monkeypatch.delenv(name, raising=False)


def run(tmp_path, *extra):
    metrics_file = tmp_path / "metrics.json"
    code = main(["--input", str(SAMPLE), "--now", NOW, "--metrics-out", str(metrics_file), *extra])
    return code, json.loads(metrics_file.read_text(encoding="utf-8"))


def test_sample_run_gives_expected_summary(tmp_path, capsys):
    code, metrics = run(tmp_path)
    assert code == 0
    assert metrics["total_requests"] == 16
    assert metrics["accepted"] == 6
    assert metrics["rejections_by_reason"]["INSUFFICIENT_NOTICE"] == 3
    assert metrics["alerts"] == ["HIGH_REJECTION_RATE"]
    assert metrics["version"] == "1.0.0"
    assert "Accepted 6 of 16" in capsys.readouterr().out


def test_saturday_flag_changes_behaviour_without_code_change(tmp_path, monkeypatch):
    monkeypatch.setenv("FEATURE_SATURDAY_CLINIC", "true")
    monkeypatch.setenv("CLINIC_ENV", "staging")
    code, metrics = run(tmp_path)
    assert code == 0
    assert metrics["accepted"] == 7  # B-1008 (Saturday) is now accepted
    assert "CLINIC_CLOSED" not in metrics["rejections_by_reason"]
    assert metrics["environment"] == "staging"


def test_log_file_is_written_without_patient_refs(tmp_path):
    log_file = tmp_path / "run.log"
    run(tmp_path, "--log-file", str(log_file))
    text = log_file.read_text(encoding="utf-8")
    assert "event=startup" in text
    assert "event=run_summary total=16" in text
    assert "P-2001" not in text
    assert "Jane Doe" not in text


def test_missing_input_file_returns_error_code(tmp_path, capsys):
    code = main(["--input", str(tmp_path / "nope.json"), "--now", NOW])
    assert code == 2
    assert "Error" in capsys.readouterr().err


def test_input_that_is_not_a_list_returns_error_code(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text('{"booking_id": "B-1"}', encoding="utf-8")
    assert main(["--input", str(bad), "--now", NOW]) == 2


def test_crafted_booking_id_cannot_add_fake_lines_to_output(tmp_path, capsys):
    # The output table is read by reception staff and could be saved/parsed.
    # A booking_id containing a newline must not be able to print a fake
    # "ACCEPTED" row for a booking that was never accepted.
    crafted = tmp_path / "crafted.json"
    crafted.write_text(
        '[{"booking_id": "B-1\\nB-9999     ACCEPTED", "patient_ref": "P-2001",'
        ' "clinician_id": "C-01", "start": "2027-01-12T09:00", "end": "2027-01-12T09:15"}]',
        encoding="utf-8",
    )
    assert main(["--input", str(crafted), "--now", NOW]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert not any(line.startswith("B-9999") for line in lines)
    rows = [line for line in lines if "REJECTED" in line or "ACCEPTED " in line]
    assert len(rows) == 1
    assert "INVALID_INPUT" in rows[0]


def test_broken_json_returns_error_code(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("[{", encoding="utf-8")
    assert main(["--input", str(bad), "--now", NOW]) == 2
