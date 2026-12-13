"""Integration tests for the release packaging scripts used by Jenkins.

The pipeline relies on these scripts to decide whether a release is safe to
archive, so they need testing like any other code.
"""

import importlib.util
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def build():
    return load_script("build_release")


@pytest.fixture(scope="module")
def verify():
    return load_script("verify_release")


def test_built_release_passes_verification(build, verify, tmp_path):
    zip_path = build.build_release(out_dir=tmp_path, build_number="42", commit="abc1234")
    assert zip_path.name == "clinicslot-1.0.0-build42.zip"
    assert verify.verify(zip_path) == []


def test_build_info_records_traceability_details(build, tmp_path):
    zip_path = build.build_release(out_dir=tmp_path, build_number="42", commit="abc1234")
    info = (tmp_path / "build-info.txt").read_text(encoding="utf-8")
    assert "version=1.0.0" in info
    assert "build_number=42" in info
    assert "git_commit=abc1234" in info
    with zipfile.ZipFile(zip_path) as archive:
        assert archive.read("build-info.txt").decode("utf-8") == info


def test_release_does_not_contain_tests_or_caches(build, tmp_path):
    zip_path = build.build_release(out_dir=tmp_path)
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
    assert not any(name.startswith("tests/") for name in names)
    assert not any("__pycache__" in name for name in names)


def make_zip(path, files):
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return path


def test_missing_required_file_is_reported(verify, tmp_path):
    files = {name: "x" for name in verify.REQUIRED if name != "src/validator.py"}
    files["build-info.txt"] = "version=1.0.0\n"
    problems = verify.verify(make_zip(tmp_path / "r.zip", files))
    assert problems == ["missing required file: src/validator.py"]


@pytest.mark.parametrize("bad_file", [".env", "prod.env", "reports/unit.xml",
                                      "infra/terraform.tfstate", "src/__pycache__/x.pyc"])
def test_forbidden_file_is_reported(verify, tmp_path, bad_file):
    files = {name: "x" for name in verify.REQUIRED}
    files["build-info.txt"] = "version=1.0.0\n"
    files[bad_file] = "secret"
    problems = verify.verify(make_zip(tmp_path / "r.zip", files))
    assert f"file must not be released: {bad_file}" in problems


def test_version_mismatch_is_reported(verify, tmp_path):
    files = {name: "x" for name in verify.REQUIRED}
    files["build-info.txt"] = "version=0.9.0\n"
    problems = verify.verify(make_zip(tmp_path / "r.zip", files))
    assert "build-info.txt version does not match src/version.py" in problems


def test_verify_main_exit_codes(build, verify, tmp_path, capsys):
    good = build.build_release(out_dir=tmp_path)
    assert verify.main([str(good)]) == 0
    assert "Release check passed" in capsys.readouterr().out

    bad = make_zip(tmp_path / "bad.zip", {"README.md": "x"})
    assert verify.main([str(bad)]) == 1
    assert verify.main([str(tmp_path / "missing.zip")]) == 1
