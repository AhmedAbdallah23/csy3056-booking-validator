"""Package a versioned release ZIP (used by the Jenkins 'Package Release' stage).

Creates:
    dist/clinicslot-<version>-build<N>.zip
    dist/build-info.txt

build-info.txt records the version, Jenkins build number, Git commit and
build time so any release ZIP can be traced back to the exact source and
pipeline run that produced it. Jenkins sets BUILD_NUMBER and GIT_COMMIT;
running locally falls back to "local" / "unknown".
"""

import os
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.version import APP_NAME, APP_VERSION  # noqa: E402

# What goes into the release - the runnable component, not tests or build tooling
INCLUDE_FILES = ["README.md", "requirements.txt", "Dockerfile", "data/sample_requests.json"]
INCLUDE_DIRS = ["src"]


def build_info(build_number, commit):
    built_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return (
        f"app={APP_NAME}\n"
        f"version={APP_VERSION}\n"
        f"build_number={build_number}\n"
        f"git_commit={commit}\n"
        f"built_at_utc={built_at}\n"
        f"python={sys.version.split()[0]}\n"
    )


def release_files(root):
    files = [root / name for name in INCLUDE_FILES]
    for folder in INCLUDE_DIRS:
        for path in sorted((root / folder).rglob("*.py")):
            if "__pycache__" not in path.parts:
                files.append(path)
    return files


def build_release(root=ROOT, out_dir=None, build_number="local", commit="unknown"):
    out_dir = Path(out_dir) if out_dir else root / "dist"
    out_dir.mkdir(parents=True, exist_ok=True)
    # Jenkins reuses the workspace, so clear out ZIPs from older builds first -
    # otherwise every build archives all the old ones too (DEF-007)
    for old_zip in out_dir.glob(f"{APP_NAME}-*.zip"):
        old_zip.unlink()

    info = build_info(build_number, commit)
    (out_dir / "build-info.txt").write_text(info, encoding="utf-8")

    zip_path = out_dir / f"{APP_NAME}-{APP_VERSION}-build{build_number}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in release_files(root):
            archive.write(path, path.relative_to(root).as_posix())
        archive.writestr("build-info.txt", info)
    return zip_path


def main():
    zip_path = build_release(
        build_number=os.environ.get("BUILD_NUMBER", "local"),
        commit=os.environ.get("GIT_COMMIT", "unknown"),
    )
    print(f"Release package created: {zip_path.relative_to(ROOT)}")
    print((zip_path.parent / "build-info.txt").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
