"""Check a release ZIP before it is archived (Jenkins 'Verify Release' stage).

Fails (exit code 1) if the package is missing files it needs to run, or
contains anything that should never be shipped - secrets, local environments,
logs, Terraform state or the test suite.

    python scripts/verify_release.py              # checks the newest dist/*.zip
    python scripts/verify_release.py path/to.zip
"""

import fnmatch
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.version import APP_VERSION  # noqa: E402

REQUIRED = [
    "README.md",
    "requirements.txt",
    "Dockerfile",
    "build-info.txt",
    "data/sample_requests.json",
    "src/cli.py",
    "src/config.py",
    "src/validator.py",
    "src/schedule.py",
    "src/version.py",
    "src/api.py",
]

FORBIDDEN = [
    "*.env",
    ".env",
    "*.pem",
    "*.log",
    "*.tfstate",
    "*.pyc",
    ".venv/*",
    ".git/*",
    "*__pycache__*",
    "tests/*",
    "reports/*",
    "dist/*",
]


def verify(zip_path):
    """Return a list of problems with the release ZIP (empty list = OK)."""
    problems = []
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
        for required in REQUIRED:
            if required not in names:
                problems.append(f"missing required file: {required}")
        for name in names:
            if any(fnmatch.fnmatch(name, pattern) for pattern in FORBIDDEN):
                problems.append(f"file must not be released: {name}")
        if "build-info.txt" in names:
            info = archive.read("build-info.txt").decode("utf-8")
            if f"version={APP_VERSION}" not in info:
                problems.append("build-info.txt version does not match src/version.py")
    return problems


def newest_zip(dist):
    zips = sorted(Path(dist).glob("*.zip"), key=lambda p: p.stat().st_mtime)
    return zips[-1] if zips else None


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    zip_path = Path(argv[0]) if argv else newest_zip(ROOT / "dist")
    if zip_path is None or not zip_path.exists():
        print("Release check FAILED: no release ZIP found")
        return 1

    problems = verify(zip_path)
    if problems:
        print(f"Release check FAILED for {zip_path.name}:")
        for problem in problems:
            print(f"  - {problem}")
        return 1

    with zipfile.ZipFile(zip_path) as archive:
        count = len(archive.namelist())
    print(f"Release check passed: {zip_path.name} ({count} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
